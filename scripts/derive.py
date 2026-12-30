"""스냅샷에서 화면에 쓸 사실을 계산하는 순수 함수들.

여기의 계산은 모두 GenRank.com API 응답(스냅샷)에서 나온다. 지어낸 값은 없다.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

WEEKDAY_KO = ["일", "월", "화", "수", "목", "금", "토"]


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def week_dates(week_start: str) -> list[dict[str, Any]]:
    """GenRank 주간 에디션의 7일 (일요일 시작)."""
    start = parse_date(week_start)
    if start is None:
        return []
    out = []
    for i in range(7):
        d = start + timedelta(days=i)
        out.append(
            {
                "index": i,
                "iso": d.isoformat(),
                "weekday": i,  # 0 = 일요일
                "label": WEEKDAY_KO[i],
                "md": f"{d.month}/{d.day}",
                "long": f"{d.month}월 {d.day}일 {WEEKDAY_KO[i]}요일",
            }
        )
    return out


def edition_number(week_start: str | None) -> str:
    """GenRank.com 이 페이지에 쓰는 주차 표기 (예: 2026-53). 월요일의 ISO 주차."""
    d = parse_date(week_start)
    if d is None:
        return ""
    monday = d + timedelta(days=1)
    iso = monday.isocalendar()
    return f"{iso.year}-{iso.week:02d}"


def move(rank: int | None, previous_rank: int | None) -> dict[str, Any]:
    """전주 대비 순위 이동."""
    if rank is None:
        return {"kind": "none", "delta": 0, "text": ""}
    if previous_rank is None:
        return {"kind": "new", "delta": 0, "text": "신규"}
    delta = previous_rank - rank
    if delta > 0:
        return {"kind": "up", "delta": delta, "text": f"▲{delta}"}
    if delta < 0:
        return {"kind": "down", "delta": -delta, "text": f"▼{-delta}"}
    return {"kind": "same", "delta": 0, "text": "–"}


def consensus_for(category: dict[str, Any], entity_id: str) -> dict[str, Any] | None:
    c = (category.get("consensus") or {}).get(entity_id)
    if not c:
        return None
    surfaces = c.get("total_surfaces") or 0
    got = c.get("surfaces") or 0
    return {
        **c,
        "text": f"AI {surfaces}곳 중 {got}곳이 답변에 언급" if surfaces else "",
        "short": f"{surfaces}곳 중 {got}곳",
    }


def rotation(category: dict[str, Any]) -> list[dict[str, Any] | None]:
    """일(1위)~토(7위) 매핑. 7위 밖이면 None."""
    by_rank = {r.get("rank"): r for r in category.get("rankings", [])}
    return [by_rank.get(i + 1) for i in range(7)]


def top1_streak(history: dict[str, Any], entity_id: str) -> int:
    """최신 주부터 연속으로 1위인 주 수."""
    ents = {e["id"]: e for e in history.get("entities", [])}
    e = ents.get(entity_id)
    if not e:
        return 0
    weeks = history.get("weeks", [])
    # weeks 는 오래된 주 → 최신 주 순; entities[].ranks 도 같은 순서
    ranks = e.get("ranks", [])
    # 서로 다른 주차(메소돌로지 major 변경)가 섞이면 비교를 끊는다는 안내가 있지만
    # 여기서는 단순 연속 횟수만 센다 (마지막 주부터).
    streak = 0
    for r in reversed(ranks):
        if r == 1:
            streak += 1
        else:
            break
    return streak


def top1_weeks(history: dict[str, Any], entity_id: str) -> int:
    ents = {e["id"]: e for e in history.get("entities", [])}
    e = ents.get(entity_id)
    if not e:
        return 0
    return sum(1 for r in e.get("ranks", []) if r == 1)


def weeks_measured(history: dict[str, Any]) -> int:
    return len(history.get("weeks", []))


def history_series(history: dict[str, Any], entity_id: str) -> list[dict[str, Any]]:
    """엔티티의 주별 순위 (오래된 주 → 최신 주). 순위권 밖은 rank None."""
    weeks = [w.get("week_start") for w in history.get("weeks", [])]
    ents = {e["id"]: e for e in history.get("entities", [])}
    e = ents.get(entity_id)
    if not e:
        return [{"week_start": w, "rank": None} for w in weeks]
    return [{"week_start": w, "rank": r} for w, r in zip(weeks, e.get("ranks", []))]


def risers(category: dict[str, Any], limit: int = 3) -> list[dict[str, Any]]:
    """이번 주 순위권(10위) 안에서 가장 많이 오른 브랜드."""
    out = []
    for r in category.get("rankings", []):
        m = move(r.get("rank"), r.get("previous_rank"))
        if m["kind"] == "up":
            out.append({**r, "move": m})
    out.sort(key=lambda x: (-x["move"]["delta"], x["rank"]))
    return out[:limit]


def is_first_edition(category: dict[str, Any]) -> bool:
    """이 카테고리가 이번 주에 처음 측정됐나 (히스토리가 1주 이하)."""
    return len((category.get("history") or {}).get("weeks", [])) <= 1


def new_leader(category: dict[str, Any]) -> dict[str, Any] | None:
    if is_first_edition(category):
        return None
    rankings = category.get("rankings", [])
    if not rankings:
        return None
    top = rankings[0]
    if top.get("previous_rank") != 1:
        return top
    return None


def week_highlights(categories: dict[str, Any]) -> dict[str, Any]:
    """이번 주 모든 슬롯을 통틀어 눈에 띄는 변화."""
    leaders = []
    climbs = []
    for key, c in categories.items():
        nl = new_leader(c)
        if nl:
            leaders.append(
                {
                    "category": key,
                    "name": c.get("name_ko"),
                    "entity": nl,
                    "move": move(1, nl.get("previous_rank")),
                }
            )
        for r in risers(c, 1):
            climbs.append(
                {
                    "category": key,
                    "name": c.get("name_ko"),
                    "entity": r,
                    "move": r["move"],
                }
            )
    climbs.sort(key=lambda x: (-x["move"]["delta"], x["entity"]["rank"]))
    return {"new_leaders": leaders, "top_climbs": climbs[:5]}


def genrank_category_url(key: str, edition: str | None = None) -> str:
    if edition:
        return f"https://www.genrank.com/ko-kr/w/{edition}/c/{key}"
    return f"https://www.genrank.com/ko-kr/c/{key}"


def genrank_entity_url(slug: str) -> str:
    from urllib.parse import quote

    return "https://www.genrank.com/ko-kr/e/" + quote(str(slug), safe="")


def genrank_question_url(slug: str) -> str:
    from urllib.parse import quote

    return "https://www.genrank.com/ko-kr/q/" + quote(str(slug), safe="")


def kst_today(now_utc: Any = None) -> date:
    """KST 기준 오늘 날짜."""
    from datetime import datetime, timezone

    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    return (now_utc + timedelta(hours=9)).date()


def current_week_start(today: date) -> str:
    """KST 날짜가 속한 GenRank 주간 (일요일 시작) 의 week_start."""
    # date.weekday(): 월=0 … 일=6 → 일요일까지의 일수
    days_since_sunday = (today.weekday() + 1) % 7
    return (today - timedelta(days=days_since_sunday)).isoformat()
