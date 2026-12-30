#!/usr/bin/env python3
"""GenRank.com API v2 에서 랭크 루틴이 쓰는 만큼만 읽어 data/snapshot.json 에 저장한다.

- 키는 환경변수 GENRANK_API_KEY 로만 받는다 (저장소·스냅샷·로그에 남기지 않는다).
- 전체 지수를 받아 두지 않는다: config.SLOTS 에 묶인 카테고리와 그 상위권·질문만 읽는다.
- 응답은 한 주 동안 고정이므로 한 번 읽어 저장해 두고, 새 주 에디션이 나오면 다시 읽는다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

USER_AGENT = "rank-routine-builder/1.0 (https://github.com/kimchikingdom/rank-routine)"
TIMEOUT = 30
MAX_PER_MINUTE = 29  # 한도 30/분 — 여유를 두고 지킨다
RAW_DIR = config.DATA_DIR / "raw"


class Api:
    def __init__(self, key: str, refresh: bool = False) -> None:
        if not key:
            raise SystemExit("GENRANK_API_KEY 가 비어 있습니다.")
        self.session = requests.Session()
        self.session.headers.update(
            {"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        self.calls = 0
        self.cached = 0
        self.refresh = refresh
        self.recent: list[float] = []
        RAW_DIR.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, path: str, params: dict[str, Any] | None) -> Path:
        sig = path + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
        return RAW_DIR / (hashlib.sha256(sig.encode()).hexdigest()[:16] + ".json")

    def _throttle(self) -> None:
        now = time.time()
        self.recent = [t for t in self.recent if now - t < 60.0]
        if len(self.recent) >= MAX_PER_MINUTE:
            wait = 60.0 - (now - self.recent[0]) + 0.5
            print(f"  · 분당 한도 여유를 위해 {wait:.1f}s 쉽니다", flush=True)
            time.sleep(max(wait, 0.1))
            self.recent = [t for t in self.recent if time.time() - t < 60.0]

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        cache = self._cache_path(path, params)
        if cache.exists() and not self.refresh:
            self.cached += 1
            return json.loads(cache.read_text(encoding="utf-8"))
        url = f"{config.API_BASE}{path}"
        for attempt in range(4):
            self._throttle()
            try:
                r = self.session.get(url, params=params, timeout=TIMEOUT)
            except requests.RequestException as exc:  # 느린 응답·끊김
                if attempt == 3:
                    raise
                wait = 2.0 * (attempt + 1)
                print(f"  · 네트워크 오류({exc.__class__.__name__}) — {wait:.0f}s 뒤 재시도", flush=True)
                time.sleep(wait)
                continue
            self.calls += 1
            self.recent.append(time.time())
            if r.status_code == 200:
                data = r.json()
                cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                return data
            if r.status_code == 304:
                return {}
            if r.status_code in (429, 503):
                retry = r.headers.get("Retry-After")
                try:
                    wait = float(retry) if retry else 5.0 * (attempt + 1)
                except ValueError:
                    wait = 5.0 * (attempt + 1)
                wait = min(max(wait, 1.0), 90.0)
                if attempt < 3:
                    print(f"  · {r.status_code} — {wait:.0f}s 뒤 재시도 ({path})", flush=True)
                    time.sleep(wait)
                    continue
            raise RuntimeError(f"GenRank API {r.status_code} {path} {params}: {r.text[:300]}")
        raise RuntimeError(f"GenRank API 요청 실패: {path}")


def _num(v: Any) -> float | int | None:
    return v if isinstance(v, (int, float)) else None


def build_category(api: Api, slot: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    key = slot["category"]
    print(f"  · {slot['id']} ({key})", flush=True)

    rankings_resp = api.get(
        f"/categories/{key}/rankings", {"language": config.LANGUAGE, "limit": 10}
    )
    cat = rankings_resp.get("category") or {}
    rankings = [
        {
            "id": r.get("id"),
            "slug": r.get("slug"),
            "name": r.get("name"),
            "rank": r.get("rank"),
            "score": _num(r.get("score")),
            "previous_rank": r.get("previous_rank"),
        }
        for r in rankings_resp.get("rankings", [])
    ]

    history_resp = api.get(
        f"/categories/{key}/history",
        {"language": config.LANGUAGE, "weeks": 8, "top": 10},
    )
    weeks = [
        {"week_start": w.get("week_start"), "methodology_version": w.get("methodology_version")}
        for w in history_resp.get("weeks", [])
    ]
    week_starts = [w["week_start"] for w in weeks]
    entity_list = history_resp.get("entities", [])
    by_entity: dict[str, dict[str, Any]] = {
        e["id"]: {ws: None for ws in week_starts} for e in entity_list
    }
    for p in history_resp.get("points", []):
        eid = p.get("entity_id")
        ws = p.get("week_start")
        if eid in by_entity and ws in by_entity[eid]:
            by_entity[eid][ws] = p.get("rank")
    history = {
        "weeks": weeks,
        "entities": [
            {
                "id": e["id"],
                "slug": e.get("slug"),
                "name": e.get("name"),
                "current_rank": e.get("current_rank"),
                "ranks": [by_entity[e["id"]].get(ws) for ws in week_starts],
            }
            for e in entity_list
        ],
    }

    matrix_resp = api.get(
        f"/categories/{key}/matrix", {"language": config.LANGUAGE, "limit": 10}
    )
    surfaces = matrix_resp.get("surfaces", [])
    total_surfaces = len(surfaces)
    consensus: dict[str, dict[str, Any]] = {}
    for row in matrix_resp.get("rows", []):
        cells = row.get("cells", [])
        total = row.get("total") or {}
        mentions = total.get("mentions")
        trials = total.get("trials")
        if mentions is None:
            mentions = sum(c.get("mentions") or 0 for c in cells)
        if trials is None:
            trials = sum(c.get("trials") or 0 for c in cells)
        consensus[row.get("id", "")] = {
            "surfaces": sum(1 for c in cells if (c.get("mentions") or 0) > 0),
            "total_surfaces": total_surfaces,
            "mentions": mentions,
            "trials": trials,
        }

    q_resp = api.get(
        f"/categories/{key}/questions",
        {"language": config.LANGUAGE, "limit": config.QUESTIONS_PER_CATEGORY},
    )
    questions = [
        {
            "slug": q.get("slug"),
            "text": q.get("text"),
            "intent": q.get("intent"),
            "weeks_measured": q.get("weeks_measured"),
            "first_measured_week": q.get("first_measured_week"),
            "status": q.get("status"),
        }
        for q in q_resp.get("questions", [])
    ]

    question_results: dict[str, Any] = {}
    active = [q for q in questions if q.get("status") == "active"][: config.QUESTION_RESULTS_PER_CATEGORY]
    model_names = {}
    for q in active:
        try:
            res = api.get(f"/questions/{q['slug']}/results", {"language": config.LANGUAGE})
        except RuntimeError as exc:
            print(f"    ! 질문 결과를 건너뜁니다 ({q['slug']}): {exc}", flush=True)
            continue
        for m in res.get("models", []):
            model_names[m.get("model_id")] = m.get("name")
        names = {
            e["id"]: {"slug": e.get("slug"), "name": e.get("name")}
            for e in res.get("entities", [])
            if e.get("id")
        }
        agg: dict[str, dict[str, Any]] = {}
        for cell in (res.get("cells_4w") or {}).get("cells", []):
            eid = cell.get("entity_id")
            if not eid:
                continue
            a = agg.setdefault(eid, {"mentions": 0, "trials": 0, "models": 0})
            a["mentions"] += cell.get("mentions") or 0
            a["trials"] = max(a["trials"], cell.get("trials") or 0)
            if (cell.get("mentions") or 0) > 0:
                a["models"] += 1
        top_entities = []
        for eid, a in agg.items():
            if a["mentions"] <= 0:
                continue
            info = names.get(eid, {})
            top_entities.append(
                {
                    "id": eid,
                    "slug": info.get("slug"),
                    "name": info.get("name"),
                    "mentions": a["mentions"],
                    "trials": a["trials"],
                    "models": a["models"],
                }
            )
        top_entities.sort(key=lambda x: (-x["mentions"], -(x["models"] or 0), x["name"] or ""))
        top_entities = top_entities[: config.QUESTION_TOP_ENTITIES]

        model_picks = []
        for resp in res.get("responses", []):
            ents = sorted(resp.get("entities", []), key=lambda e: (e.get("rank") or 99))
            picks = [
                {"id": e.get("id"), "slug": e.get("slug"), "name": e.get("name"), "rank": e.get("rank")}
                for e in ents[:3]
            ]
            model_picks.append(
                {
                    "model_id": resp.get("model_id"),
                    "name": model_names.get(resp.get("model_id")),
                    "status": resp.get("status"),
                    "picks": picks,
                }
            )
        order = {m.get("model_id"): i for i, m in enumerate(res.get("models", []))}
        model_picks.sort(key=lambda m: order.get(m["model_id"], 99))
        question_results[q["slug"]] = {
            "text": (res.get("question") or {}).get("text") or q["text"],
            "week_start": res.get("week_start"),
            "top_entities": top_entities,
            "model_picks": model_picks,
        }

    meta = rankings_resp.get("meta", {})
    entry = {
        "slot": slot["id"],
        "key": key,
        "name_ko": cat.get("name_ko"),
        "name_en": cat.get("name_en"),
        "brands": rankings_resp.get("total"),
        "questions_count": q_resp.get("total"),
        "level": cat.get("level"),
        "week_start": meta.get("week_start"),
        "previous_week": cat.get("previous_week") or _previous_week(meta.get("week_start")),
        "methodology_version": meta.get("methodology_version"),
        "rankings": rankings,
        "consensus": consensus,
        "history": history,
        "questions": questions,
        "question_results": question_results,
    }
    return key, entry


def _previous_week(week_start: str | None) -> str | None:
    if not week_start:
        return None
    from datetime import date, timedelta

    try:
        d = date.fromisoformat(week_start)
    except ValueError:
        return None
    return (d - timedelta(days=7)).isoformat()


def fetch_all(api: Api) -> dict[str, Any]:
    models = api.get("/models", {"language": config.LANGUAGE})
    runs = api.get("/runs", {"language": config.LANGUAGE, "weeks": 1})

    categories: dict[str, Any] = {}
    for slot in config.SLOTS:
        key, entry = build_category(api, slot)
        categories[key] = entry

    week_starts = [c["week_start"] for c in categories.values() if c.get("week_start")]
    if not week_starts:
        raise SystemExit("어떤 카테고리에서도 week_start 를 받지 못했습니다.")
    week_start = max(week_starts, key=lambda w: w)
    varying = sorted({w for w in week_starts if w != week_start})
    if varying:
        print(f"  ! 주차가 다른 카테고리: {varying} (가장 최근 주차 {week_start} 기준으로 표시)", flush=True)

    versions = [c["methodology_version"] for c in categories.values() if c.get("methodology_version")]
    snapshot = {
        "schema": 1,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "week_start": week_start,
        "methodology_version": max(versions) if versions else None,
        "models": [
            {
                "model_id": m.get("model_id"),
                "name": m.get("name"),
                "provider": m.get("provider"),
                "weight": m.get("weight"),
            }
            for m in models.get("models", [])
        ],
        "runs": [
            {
                "week_start": r.get("week_start"),
                "status": r.get("status"),
                "questions_total": r.get("questions_total"),
                "questions_completed": r.get("questions_completed"),
                "completed_at": r.get("completed_at"),
            }
            for r in runs.get("runs", [])
            if r.get("scope") == "national" and r.get("language") in (None, config.LANGUAGE)
        ][:4],
        "categories": categories,
    }
    return snapshot


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(config.SNAPSHOT_PATH))
    ap.add_argument("--dry-run", action="store_true", help="읽기만 하고 파일을 쓰지 않는다")
    ap.add_argument("--refresh", action="store_true", help="data/raw 캐시를 무시하고 새로 읽는다")
    args = ap.parse_args()

    key = os.environ.get("GENRANK_API_KEY", "").strip()
    api = Api(key, refresh=args.refresh)
    started = time.time()
    print("GenRank API v2 에서 랭크 루틴 데이터를 읽습니다…", flush=True)
    snapshot = fetch_all(api)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"저장: {out} ({out.stat().st_size:,} bytes)", flush=True)
    print(
        f"완료 — 새 호출 {api.calls}회, 캐시 {api.cached}회, {time.time() - started:.1f}s, "
        f"주차 {snapshot['week_start']}, 방법론 v{snapshot['methodology_version']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
