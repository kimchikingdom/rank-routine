#!/usr/bin/env python3
"""GenRank.com `/entities/{id}/overview` 에서 이번 주 상위 브랜드의 공식 홈페이지가
AI 크롤러에게 열려 있는지(`entity.site.reading`)를 읽어 `data/site_audit.json` 에 저장한다.

- 호출은 저장소 최상위 `genrank_api.GenRankClient` 한 곳에서만 한다 (캐시·분당 제한·재시도·오류).
- 키는 환경변수 GENRANK_API_KEY 로만 받는다.
- 응답의 `entity.site` 중 이 서비스가 쓰는 필드만 추린다 (지어낸 값 없음).
- ranking 순위별 상위 N곳(기본 1위 = 카테고리마다 1곳, 16곳)만 읽는다 (하루 할당량을 아낀다).

  python scripts/fetch_site_audit.py            # 이번 주 스냅샷 기준 1위 16곳
  python scripts/fetch_site_audit.py --top 2    # 1~2위
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(REPO_ROOT))

import config  # noqa: E402
import fetch_data  # noqa: E402
from genrank_api import GenRankAPIError, GenRankEmptyResultError, read_snapshot  # noqa: E402

AUDIT_PATH = config.DATA_DIR / "site_audit.json"
# GenRank.com API 한도는 분당 10회 — 여유를 두고 8회/분으로 부른다.
AUDIT_PER_MINUTE = 8


def compact_site(entity: dict[str, Any]) -> dict[str, Any] | None:
    """`entity.site` 에서 화면에 쓸 값만 추린다."""
    site = entity.get("site")
    if not isinstance(site, dict):
        return None
    reading = site.get("reading") or {}
    crawlers = reading.get("crawlers") or {}
    links = site.get("links") or {}
    closed = sorted(k for k, v in crawlers.items() if v == "closed")
    partial = sorted(k for k, v in crawlers.items() if v == "partial")
    open_ = sorted(k for k, v in crawlers.items() if v == "open")
    return {
        "host": site.get("host"),
        "website": entity.get("website"),
        "cited_answers": site.get("cited_answers"),
        "read_at": reading.get("read_at"),
        "http_status": reading.get("status"),
        "https": reading.get("https"),
        "robots": reading.get("robots"),
        "sitemap": reading.get("sitemap"),
        "llms_txt": reading.get("llms_txt"),
        "crawlers": crawlers,
        "open": open_,
        "partial": partial,
        "closed": closed,
        "linking_domains": links.get("linking_domains") if links else None,
    }


def audit(top: int = 1, refresh: bool = False, out: Path = AUDIT_PATH) -> dict[str, Any]:
    snapshot = read_snapshot(config.SNAPSHOT_PATH)
    client = fetch_data.make_client(refresh=refresh)
    client.max_per_minute = AUDIT_PER_MINUTE
    entities: dict[str, dict[str, Any]] = {}
    if out.exists() and not refresh:
        try:
            old = json.loads(out.read_text(encoding="utf-8"))
            if old.get("week_start") == snapshot.get("week_start"):
                entities = old.get("entities") or {}
        except (OSError, ValueError):
            entities = {}

    for key, cat in snapshot["categories"].items():
        for row in (cat.get("rankings") or [])[:top]:
            eid = row.get("id")
            if not eid:
                continue
            if eid in entities and entities[eid].get("checked"):
                continue
            print(f"  · {cat.get('name_ko')} {row.get('rank')}위 {row.get('name')}", flush=True)
            try:
                data = client.get(f"/entities/{eid}/overview", {"language": config.LANGUAGE})
            except GenRankAPIError as exc:
                print(f"    ! 건너뜀: {exc}", flush=True)
                continue
            ent = data.get("entity") or {}
            entities[eid] = {
                "checked": True,
                "id": eid,
                "slug": row.get("slug"),
                "name": row.get("name"),
                "category": key,
                "category_name": cat.get("name_ko"),
                "rank": row.get("rank"),
                "week_start": snapshot.get("week_start"),
                "site": compact_site(ent),
            }

    result = {
        "schema": 1,
        "week_start": snapshot.get("week_start"),
        "source": "GenRank.com API v2 /entities/{id}/overview · entity.site (robot.txt 크롤러 규칙 GenRankBot 읽기)",
        "top": top,
        "entities": entities,
    }
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="상위 브랜드 공식 사이트 AI 크롤러 개방 현황 읽기")
    ap.add_argument("--top", type=int, default=1, help="카테고리별 몇 위까지 읽을지 (기본 1위)")
    ap.add_argument("--refresh", action="store_true", help="캐시를 무시하고 새로 읽는다")
    args = ap.parse_args(argv)
    try:
        res = audit(top=args.top, refresh=args.refresh)
    except GenRankEmptyResultError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    n = len(res["entities"])
    with_site = sum(1 for e in res["entities"].values() if e.get("site"))
    closed = sum(1 for e in res["entities"].values() if e.get("site") and e["site"].get("closed"))
    print(f"사이트 감사 완료 — {n}곳 중 공식 홈페이지 {with_site}곳, AI 크롤러를 일부라도 막은 곳 {closed}곳 → {AUDIT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
