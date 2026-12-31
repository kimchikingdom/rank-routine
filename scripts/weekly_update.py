#!/usr/bin/env python3
"""주간 갱신 — 새 주차가 필요할 때만 GenRank.com API v2에서 다시 읽어 스냅샷과 사이트를 다시 만든다.

  python scripts/weekly_update.py            # 이번 주 스냅샷이 이미 있으면 건너뛴다
  python scripts/weekly_update.py --force    # 주차와 상관없이 새로 읽는다
  python scripts/weekly_update.py --build-only

- 새 주간 에디션은 일요일 00:00(KST)에 시작한다 (GenRank.com 주간).
- API 호출은 최상위 genrank_api.py 한 곳에서만 한다 (fetch_data.make_client).
- API 오류·빈 응답으로 새로 읽지 못하면 저장해 둔 스냅샷을 그대로 두고 사이트를 다시 만든다.
  (사이트가 빈 데이터로 깨지지 않는다. 갱신 실패는 종료 코드 1로 알린다.)
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parent))

import config  # noqa: E402
import fetch_data  # noqa: E402
from genrank_api import (  # noqa: E402
    GenRankAPIError,
    GenRankAuthError,
    GenRankEmptyResultError,
    read_snapshot,
    write_snapshot,
)


def kst_week_start(now_utc: datetime | None = None) -> str:
    """KST 기준 오늘이 속한 GenRank 주간(일요일 시작)의 week_start."""
    now_utc = now_utc or datetime.now(timezone.utc)
    kst = now_utc + timedelta(hours=9)
    days_since_sunday = (kst.weekday() + 1) % 7  # 월=0 … 일=6
    return (kst.date() - timedelta(days=days_since_sunday)).isoformat()


def needs_update(snapshot: dict, now_utc: datetime | None = None) -> bool:
    return str(snapshot.get("week_start")) < kst_week_start(now_utc)


def refresh_snapshot(snapshot_path: Path | None = None, refresh: bool = True) -> tuple[bool, str]:
    """새 응답을 읽어 스냅샷을 저장한다. 성공 여부와 메시지를 돌려준다."""
    out = snapshot_path or config.SNAPSHOT_PATH
    try:
        client = fetch_data.make_client(refresh=refresh)
        snapshot = fetch_data.fetch_all(client)
        write_snapshot(snapshot, out)
    except (GenRankAuthError, GenRankAPIError, GenRankEmptyResultError) as exc:
        return False, f"갱신 실패 — 저장된 스냅샷을 유지합니다: {exc}"
    return True, f"스냅샷 갱신: {out} ({snapshot['week_start']} 주차, 새 호출 {client.calls}회, 캐시 {client.cached}회)"


def build() -> dict:
    import json

    import build_site

    snapshot = read_snapshot(config.SNAPSHOT_PATH)
    site = build_site.Site(snapshot, config.DOCS_DIR)
    return site.build()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="랭크 루틴 주간 갱신")
    parser.add_argument("--force", action="store_true", help="주차와 상관없이 새로 읽는다")
    parser.add_argument("--build-only", action="store_true", help="API를 부르지 않고 사이트만 다시 만든다")
    args = parser.parse_args(argv)

    status = 0
    if args.build_only:
        print("사이트만 다시 빌드합니다 (저장된 스냅샷 사용).")
    else:
        try:
            old = read_snapshot(config.SNAPSHOT_PATH)
        except GenRankEmptyResultError as exc:
            print(f"저장된 스냅샷이 없습니다: {exc}")
            old = None
        if old is None or args.force or needs_update(old):
            ok, msg = refresh_snapshot()
            print(msg)
            if not ok:
                status = 1
        else:
            print(f"{old.get('week_start')} 주차 스냅샷이 최신입니다 — API를 부르지 않습니다.")

    try:
        stats = build()
        print(f"빌드 완료 — HTML {stats['html']}개, OG 이미지 {stats['png']}개 → {config.DOCS_DIR}")
    except GenRankEmptyResultError as exc:
        print(f"빌드할 스냅샷이 없습니다: {exc}", file=sys.stderr)
        return 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
