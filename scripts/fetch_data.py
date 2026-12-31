#!/usr/bin/env python3
"""GenRank.com API v2 에서 랭크 루틴이 쓰는 만큼만 읽어 data/snapshot.json 에 저장한다.

API 호출(인증·캐시·분당 제한·지수 백오프 재시도·타임아웃·빈 응답·HTTP 오류)은
저장소 최상위 `genrank_api.py` 의 `GenRankClient` 한 곳에서만 하고, 이 파일은
16개 슬롯 카테고리의 응답을 골라 이 앱의 스냅샷 모양으로 정리한다.

- 키는 환경변수 GENRANK_API_KEY 로만 받는다 (저장소·스냅샷·로그에 남기지 않는다).
- 전체 지수를 받아 두지 않는다: config.SLOTS 에 묶인 카테고리와 그 상위권·질문만 읽는다.
- 응답은 한 주 동안 고정이므로 한 번 읽어 저장해 두고, 새 주 에디션이 나오면 다시 읽는다.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(REPO_ROOT))

import config  # noqa: E402
from genrank_api import (  # noqa: E402
    GenRankAPIError,
    GenRankAuthError,
    GenRankClient,
    GenRankEmptyResultError,
    read_snapshot,
    write_snapshot,
)

RAW_DIR = config.DATA_DIR / "raw"


def make_client(refresh: bool = False) -> GenRankClient:
    """항상 최상위 genrank_api.GenRankClient 를 쓴다 (키는 환경변수에서만)."""
    return GenRankClient(
        base_url=config.API_BASE,
        cache_dir=RAW_DIR,
        refresh=refresh,
    )


def _num(v: Any) -> float | int | None:
    return v if isinstance(v, (int, float)) else None


def build_category(api: GenRankClient, slot: dict[str, Any]) -> tuple[str, dict[str, Any]]:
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
        except GenRankAPIError as exc:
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


def fetch_all(api: GenRankClient) -> dict[str, Any]:
    models = api.get("/models", {"language": config.LANGUAGE})
    runs = api.get("/runs", {"language": config.LANGUAGE, "weeks": 1})

    categories: dict[str, Any] = {}
    for slot in config.SLOTS:
        key, entry = build_category(api, slot)
        categories[key] = entry

    if not categories:
        raise GenRankEmptyResultError("어떤 카테고리도 읽지 못했습니다.")
    week_starts = [c["week_start"] for c in categories.values() if c.get("week_start")]
    if not week_starts:
        raise GenRankEmptyResultError("어떤 카테고리에서도 week_start 를 받지 못했습니다.")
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(config.SNAPSHOT_PATH))
    ap.add_argument("--dry-run", action="store_true", help="읽기만 하고 파일을 쓰지 않는다")
    ap.add_argument("--refresh", action="store_true", help="data/raw 캐시를 무시하고 새로 읽는다")
    args = ap.parse_args()

    try:
        api = make_client(refresh=args.refresh)
    except GenRankAuthError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2

    started = time.time()
    print("GenRank API v2 에서 랭크 루틴 데이터를 읽습니다…", flush=True)
    try:
        snapshot = fetch_all(api)
    except GenRankAuthError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    except GenRankAPIError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        if Path(args.out).exists():
            try:
                old = read_snapshot(args.out)
                print(
                    f"저장해 둔 스냅샷({old.get('week_start')} 주차)을 그대로 둡니다.",
                    file=sys.stderr,
                )
            except GenRankEmptyResultError:
                pass
        return 1

    out = Path(args.out)
    if not args.dry_run:
        try:
            write_snapshot(snapshot, out)
        except GenRankEmptyResultError as exc:
            print(f"오류: {exc}", file=sys.stderr)
            return 1
        print(f"저장: {out} ({out.stat().st_size:,} bytes)", flush=True)
    print(
        f"완료 — 새 호출 {api.calls}회, 캐시 {api.cached}회, {time.time() - started:.1f}s, "
        f"주차 {snapshot['week_start']}, 방법론 v{snapshot['methodology_version']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
