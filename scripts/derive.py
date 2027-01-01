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


# ── 데이터 발견 (스냅샷에서만 계산하는 인사이트) ─────────────────────────
# 여기의 숫자는 모두 GenRank.com API 응답(스냅샷)에서 계산한다. 지어낸 값은 없다.
def format_gap(gap: float) -> str:
    """1·2위 점수 차이 표기 — 1점 미만은 소수 둘째 자리까지."""
    if gap < 1:
        return f"{gap:.2f}점"
    return f"{gap:,.1f}점"


def consensus_overview(categories: dict[str, Any]) -> dict[str, Any]:
    """AI 6곳 만장일치 vs 의견 갈림 — matrix 의 surfaces/total_surfaces 로 계산.

    - 만장일치: 6곳 모두 답변에 언급 (surfaces == total_surfaces)
    - 의견 갈림: 6곳 중 절반 이하(3곳 이하)만 답변에 언급 (surfaces <= total/2)
    """
    by_category: list[dict[str, Any]] = []
    entries: list[dict[str, Any]] = []
    distribution: dict[int, int] = {}
    for key, cat in categories.items():
        rankings = cat.get("rankings") or []
        cons = cat.get("consensus") or {}
        unanimous = divided = total = 0
        surf_sum = 0
        ratio_sum = 0.0
        top1 = rankings[0] if rankings else None
        top1_surfaces = top1_total = None
        for r in rankings:
            c = cons.get(r.get("id")) or {}
            t = c.get("total_surfaces") or 0
            s = c.get("surfaces")
            if not t or s is None:
                continue
            total += 1
            surf_sum += s
            ratio_sum += s / t
            distribution[s] = distribution.get(s, 0) + 1
            if s == t:
                unanimous += 1
            if s <= t / 2:
                divided += 1
            entries.append(
                {
                    "category": key,
                    "category_name": cat.get("name_ko"),
                    "rank": r.get("rank"),
                    "id": r.get("id"),
                    "slug": r.get("slug"),
                    "name": r.get("name"),
                    "surfaces": s,
                    "total": t,
                    "mentions": c.get("mentions"),
                    "trials": c.get("trials"),
                    "unanimous": s == t,
                    "divided": s <= t / 2,
                }
            )
            if top1 is not None and r.get("id") == top1.get("id"):
                top1_surfaces, top1_total = s, t
        by_category.append(
            {
                "key": key,
                "slot": cat.get("slot"),
                "name": cat.get("name_ko"),
                "entries": total,
                "unanimous": unanimous,
                "divided": divided,
                "unanimous_pct": round(100 * unanimous / total) if total else 0,
                "avg_surfaces": round(surf_sum / total, 1) if total else None,
                "avg_pct": round(100 * ratio_sum / total, 1) if total else None,
                "top1_name": top1.get("name") if top1 else None,
                "top1_slug": top1.get("slug") if top1 else None,
                "top1_surfaces": top1_surfaces,
                "top1_total": top1_total,
            }
        )

    n = sum(c["entries"] for c in by_category)
    unan_total = sum(c["unanimous"] for c in by_category)
    div_total = sum(c["divided"] for c in by_category)
    avg_surf_total = round(sum(c["avg_surfaces"] * c["entries"] for c in by_category if c["avg_surfaces"] is not None) / n, 1) if n else None
    avg_pct_total = round(100 * sum((c["avg_pct"] or 0) / 100 * c["entries"] for c in by_category) / n, 1) if n else None

    with_top1 = [c for c in by_category if c["top1_total"]]
    most_divided_top1 = min(with_top1, key=lambda c: (c["top1_surfaces"] / c["top1_total"], -(c["top1_total"] - c["top1_surfaces"]), c["name"] or "")) if with_top1 else None
    most_unanimous = max(by_category, key=lambda c: (c["unanimous_pct"], c["unanimous"], c["name"] or "")) if by_category else None
    divided_entries = sorted([e for e in entries if e["divided"]], key=lambda e: (e["surfaces"], e["rank"] or 0, e["name"] or ""))

    return {
        "entries": n,
        "unanimous": unan_total,
        "unanimous_pct": round(100 * unan_total / n, 1) if n else 0.0,
        "divided": div_total,
        "divided_pct": round(100 * div_total / n, 1) if n else 0.0,
        "avg_surfaces": avg_surf_total,
        "avg_pct": avg_pct_total,
        "distribution": [
            {"surfaces": s, "count": distribution[s], "pct": round(100 * distribution[s] / n, 1) if n else 0.0}
            for s in sorted(distribution, reverse=True)
        ],
        "by_category": by_category,
        "by_unanimous": sorted(by_category, key=lambda c: (-c["unanimous_pct"], -c["unanimous"], c["name"] or "")),
        "most_divided_top1": most_divided_top1,
        "most_unanimous": most_unanimous,
        "divided_entries": divided_entries,
    }


def streak_board(categories: dict[str, Any]) -> dict[str, Any]:
    """장기 집권 — 카테고리별 1위의 연속 1위 주 수 (history 응답 기준)."""
    rows: list[dict[str, Any]] = []
    for key, cat in categories.items():
        rankings = cat.get("rankings") or []
        if not rankings:
            continue
        top = rankings[0]
        hist = cat.get("history") or {}
        rows.append(
            {
                "key": key,
                "name": cat.get("name_ko"),
                "slug": top.get("slug"),
                "entity": top.get("name"),
                "streak": top1_streak(hist, top.get("id")),
                "weeks_measured": len(hist.get("weeks") or []),
            }
        )
    rows.sort(key=lambda r: (-r["streak"], r["name"] or ""))
    max_streak = rows[0]["streak"] if rows else 0
    return {
        "rows": rows,
        "max_streak": max_streak,
        "at_max": sum(1 for r in rows if max_streak and r["streak"] == max_streak),
        "longest": rows[0] if rows else None,
    }


def top2_gaps(categories: dict[str, Any]) -> dict[str, Any]:
    """1·2위 초박빙 vs 독주 — 이번 주 1위와 2위 점수 차이."""
    rows: list[dict[str, Any]] = []
    for key, cat in categories.items():
        rankings = cat.get("rankings") or []
        if len(rankings) < 2:
            continue
        a, b = rankings[0], rankings[1]
        if a.get("score") is None or b.get("score") is None:
            continue
        gap = float(a["score"]) - float(b["score"])
        rows.append(
            {
                "key": key,
                "name": cat.get("name_ko"),
                "first": {"name": a.get("name"), "slug": a.get("slug"), "score": a.get("score")},
                "second": {"name": b.get("name"), "slug": b.get("slug"), "score": b.get("score")},
                "gap": round(gap, 4),
                "gap_text": format_gap(gap),
                "ratio": round(float(a["score"]) / float(b["score"]), 2) if b.get("score") else None,
                "first_edition": is_first_edition(cat),
            }
        )
    tight = sorted(rows, key=lambda r: (r["gap"], r["name"] or ""))
    wide = sorted(rows, key=lambda r: (-r["gap"], r["name"] or ""))
    return {
        "rows": rows,
        "rows_by_gap": tight,
        "tightest": tight[:3],
        "widest": wide[:3],
        "tightest_one": tight[0] if tight else None,
        "widest_one": wide[0] if wide else None,
    }


def question_agreement(categories: dict[str, Any]) -> dict[str, Any]:
    """질문 하나에 AI 6곳이 각각 먼저 꼽은 이름이 같은지 — question_results 의 model_picks."""
    unanimous: list[dict[str, Any]] = []
    all_different: list[dict[str, Any]] = []
    total = evaluated = split = missing = 0
    for key, cat in categories.items():
        for slug, q in (cat.get("question_results") or {}).items():
            total += 1
            picks: list[str] = []
            for m in q.get("model_picks") or []:
                p = (m.get("picks") or [None])[0]
                name = p.get("name") if isinstance(p, dict) else None
                if name:
                    picks.append(name)
            if len(picks) < 6:
                missing += 1
                continue
            evaluated += 1
            distinct = len(set(picks))
            row = {
                "key": key,
                "category": cat.get("name_ko"),
                "slug": slug,
                "text": q.get("text"),
                "distinct": distinct,
                "first_pick": picks[0],
                "picks": picks,
            }
            if distinct == 1:
                unanimous.append(row)
            elif distinct >= 6:
                all_different.append(row)
            else:
                split += 1
    unanimous.sort(key=lambda r: (r["category"] or "", r["text"] or ""))
    all_different.sort(key=lambda r: (r["category"] or "", r["text"] or ""))
    return {
        "total": total,
        "evaluated": evaluated,
        "missing": missing,
        "unanimous": unanimous,
        "all_different": all_different,
        "split": split,
    }


def all_climbs(categories: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    """이번 주 상위 10위 안에서 가장 많이 오른 이름들 (모든 카테고리)."""
    out: list[dict[str, Any]] = []
    for key, cat in categories.items():
        for r in risers(cat, 3):
            out.append(
                {
                    "category": key,
                    "category_name": cat.get("name_ko"),
                    "entity": r,
                    "move": r["move"],
                }
            )
    out.sort(key=lambda x: (-x["move"]["delta"], x["entity"].get("rank") or 0, x["entity"].get("name") or ""))
    return out[:limit]


# ── iCalendar (.ics) 내보내기 ─────────────────────────────────────────
def ics_escape(text: Any) -> str:
    """RFC 5545 TEXT 이스케이프 (\\ ; , 줄바꿈)."""
    s = str(text if text is not None else "")
    s = s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
    return s


def ics_fold(line: str, limit: int = 75) -> str:
    """RFC 5545 줄 접기 — UTF-8 바이트 75개를 넘지 않게, 이어지는 줄은 공백으로 시작."""
    parts: list[str] = []
    cur = ""
    cur_bytes = 0
    for ch in line:
        b = len(ch.encode("utf-8"))
        max_bytes = limit if not parts else limit - 1
        if cur and cur_bytes + b > max_bytes:
            parts.append(cur)
            cur = ch
            cur_bytes = b
        else:
            cur += ch
            cur_bytes += b
    parts.append(cur)
    return "\r\n ".join(parts)


def build_ics(
    events: list[dict[str, Any]],
    calendar_name: str = "랭크 루틴",
    prodid: str = "-//Rank Routine//Rank Routine 2.0//KO",
    dtstamp: str | None = None,
) -> str:
    """일정 목록 → RFC 5545 VCALENDAR 문자열 (CRLF).

    events 각 항목: {"date": "YYYY-MM-DD", "summary", "description", "url",
                    "category", "uid"(선택), "location"(선택)}
    종일 일정(VALUE=DATE)으로, DTEND 는 다음 날이다.
    """
    from datetime import datetime, timezone
    import hashlib

    stamp = dtstamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{prodid}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{ics_escape(calendar_name)}",
        "X-WR-TIMEZONE:Asia/Seoul",
    ]
    for ev in events:
        d = parse_date(ev.get("date"))
        if d is None:
            continue
        date_str = d.strftime("%Y%m%d")
        end_str = (d + timedelta(days=1)).strftime("%Y%m%d")
        summary = ev.get("summary") or "오늘의 루틴"
        uid_seed = f"{ev.get('date')}|{summary}|{ev.get('category') or ''}"
        uid = ev.get("uid") or hashlib.sha1(uid_seed.encode("utf-8")).hexdigest()[:16] + "@rank-routine"
        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:{uid}")
        lines.append(f"DTSTAMP:{stamp}")
        lines.append(f"DTSTART;VALUE=DATE:{date_str}")
        lines.append(f"DTEND;VALUE=DATE:{end_str}")
        lines.append(f"SUMMARY:{ics_escape(summary)}")
        if ev.get("description"):
            lines.append(f"DESCRIPTION:{ics_escape(ev['description'])}")
        if ev.get("location"):
            lines.append(f"LOCATION:{ics_escape(ev['location'])}")
        if ev.get("url"):
            lines.append(f"URL:{ev['url']}")
        lines.append(f"CATEGORIES:{ics_escape(ev.get('category') or '루틴')}")
        lines.append("TRANSP:TRANSPARENT")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(line) for line in lines) + "\r\n"


# ── 질문 뒤집기 (Rank Flip) ─────────────────────────────────────────────
# GenRank.com 질문 결과(model_picks)에서 AI 6곳이 각각 '가장 먼저 꼽은 이름'을 세어,
# 같은 카테고리의 공식 1위(rankings[0])와 나란히 견준다. 지어낸 값은 없다.
def first_pick_tally(qres: dict[str, Any]) -> dict[str, Any]:
    """질문 결과 하나에서 모델별 1순위 추천을 세어 돌려준다.

    - picks: 모델별 1순위 (model, name, slug) — 1순위를 꼽지 않은 모델은 missing.
    - tally: 이름별 득표 내림차순 (동점은 먼저 나온 순서).
    - answered: 1순위를 꼽은 모델 수, distinct: 서로 다른 이름 수.
    """
    picks: list[dict[str, Any]] = []
    missing = 0
    for m in qres.get("model_picks") or []:
        plist = m.get("picks") or []
        p = plist[0] if plist else None
        if isinstance(p, dict) and p.get("name"):
            picks.append({"model": m.get("name"), "name": p.get("name"), "slug": p.get("slug")})
        else:
            missing += 1
    order: list[str] = []
    counts: dict[str, int] = {}
    slugs: dict[str, str] = {}
    for p in picks:
        n = p["name"]
        if n not in counts:
            order.append(n)
            counts[n] = 0
            if p.get("slug"):
                slugs[n] = p["slug"]
        counts[n] += 1
    tally = [
        {"name": n, "slug": slugs.get(n), "votes": counts[n]}
        for n in sorted(order, key=lambda n: (-counts[n], order.index(n)))
    ]
    return {
        "picks": picks,
        "tally": tally,
        "answered": len(picks),
        "missing": missing,
        "distinct": len(counts),
    }


def question_flips(categories: dict[str, Any]) -> dict[str, Any]:
    """48개 질문 카드 — 공식 1위 vs 그 질문에 대한 AI 6곳의 1순위."""
    cards: list[dict[str, Any]] = []
    for key, cat in categories.items():
        rankings = cat.get("rankings") or []
        row1 = rankings[0] if rankings else None
        for slug, q in (cat.get("question_results") or {}).items():
            t = first_pick_tally(q)
            tally = t["tally"]
            top_pick = tally[0]["name"] if tally else None
            top_votes = tally[0]["votes"] if tally else 0
            top1_name = row1.get("name") if row1 else None
            top1_votes = next((x["votes"] for x in tally if top1_name and x["name"] == top1_name), 0)
            answered = t["answered"]
            cards.append(
                {
                    "key": key,
                    "category_name": cat.get("name_ko"),
                    "slot": cat.get("slot"),
                    "slug": slug,
                    "text": q.get("text") or "",
                    "week_start": q.get("week_start") or cat.get("week_start"),
                    "top1": {
                        "name": row1.get("name") if row1 else None,
                        "slug": row1.get("slug") if row1 else None,
                        "id": row1.get("id") if row1 else None,
                        "rank": row1.get("rank") if row1 else None,
                        "score": row1.get("score") if row1 else None,
                        "previous_rank": row1.get("previous_rank") if row1 else None,
                    },
                    "tally": tally,
                    "answered": answered,
                    "missing": t["missing"],
                    "distinct": t["distinct"],
                    "top_pick": top_pick,
                    "top_votes": top_votes,
                    "top1_votes": top1_votes,
                    "top1_absent": top1_votes == 0,
                    "top1_plurality": bool(top_pick) and top_pick == top1_name,
                    "majority_other": bool(top_pick) and top_pick != top1_name and top_votes * 2 >= answered > 0,
                    "unanimous": answered > 0 and t["distinct"] == 1,
                    "unanimous_other": answered > 0 and t["distinct"] == 1 and top_pick != top1_name,
                    "all_different": answered >= 5 and t["distinct"] == answered,
                }
            )
    total = len(cards)
    absent = sum(1 for c in cards if c["top1_absent"])
    present = total - absent
    majority_other = [c for c in cards if c["majority_other"]]
    unanimous_other = [c for c in cards if c["unanimous_other"]]
    unanimous_top1 = [c for c in cards if c["unanimous"] and c["top_pick"] == (c["top1"]["name"] or None)]
    all_different = [c for c in cards if c["all_different"]]
    swing_categories = []
    for key, cat in categories.items():
        cs = [c for c in cards if c["key"] == key]
        votes = [c["top1_votes"] for c in cs]
        if cs and max(votes) > 0 and min(votes) == 0:
            swing_categories.append(key)
    return {
        "cards": cards,
        "total": total,
        "top1_absent": absent,
        "top1_present": present,
        "top1_absent_pct": round(100 * absent / total, 1) if total else 0.0,
        "top1_plurality": sum(1 for c in cards if c["top1_plurality"]),
        "majority_other": majority_other,
        "unanimous_other": unanimous_other,
        "unanimous_top1": unanimous_top1,
        "all_different": all_different,
        "swing_categories": swing_categories,
        "answered_models": sorted({c["answered"] for c in cards}),
    }


def daily_flip_card(cards: list[dict[str, Any]], today: date) -> dict[str, Any] | None:
    """날짜마다 한 장씩 — 오늘의 뒤집기 카드.

    가장 눈에 띄는 카드(공식 1위가 아닌 다른 이름이 과반 이상 1순위를 받은 질문)를
    날짜 순번(ordinal)으로 하루에 한 장씩 돌린다 — 매일 00:00(KST) 새 카드.
    """
    if not cards:
        return None
    featured = [c for c in cards if c["majority_other"]]
    pool = featured if featured else cards
    return pool[today.toordinal() % len(pool)]


# ── AI 눈치 게임 (5라운드 블라인드 예측) ────────────────────────────────
# 사용자가 먼저 "AI 6곳이 1순위로 꼽은 이름"을 고르면, 실제 모델별 1순위 분포와
# GenRank.com 공식 1위를 공개한다. 여기의 선택·순서는 모두 결정적(deterministic)
# 이라 같은 seed(날짜/공유 링크)면 같은 5문제·같은 선택지 순서가 나온다.
def fnv1a(text: str) -> int:
    """FNV-1a 32비트 해시 — 브라우저(app.js fnv1a)와 같은 값."""
    h = 0x811C9DC5
    for b in str(text).encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def daily_seed(today: date) -> str:
    """오늘의 데일리 챌린지 seed (YYYYMMDD)."""
    return today.strftime("%Y%m%d")


def game_rounds(
    card_list: list[tuple[str, str]],
    seed: str,
    first_id: str | None = None,
    limit: int = 5,
    first_key: str | None = None,
) -> list[str]:
    """(id, category_key) 목록에서 같은 seed 로 5문제를 고른다.

    서로 다른 주제에서 한 문제씩 고른다(주제가 겹치지 않게). first_id 가 있으면
    그 문제를 1라운드로 맨 앞에 둔다(?q=·?c= 딥링크). first_key 는 그 문제의 주제.
    """
    order = sorted(card_list, key=lambda ck: (fnv1a(f"{seed}|{ck[0]}"), ck[0]))
    out: list[str] = []
    seen: set[str] = set()
    if first_id:
        out.append(first_id)
        if first_key:
            seen.add(first_key)
        else:
            for cid, key in card_list:
                if cid == first_id:
                    seen.add(key)
                    break
    for cid, key in order:
        if len(out) >= limit:
            break
        if cid in out or key in seen:
            continue
        out.append(cid)
        seen.add(key)
    return out[:limit]


def rotate_options(options: list[Any], seed: str, card_id: str) -> list[Any]:
    """선택지 순서를 seed+문제 id 해시만큼 왼쪽으로 돌린다 — 정답 위치 편향 방지."""
    if not options:
        return options
    r = fnv1a(f"{seed}|{card_id}") % len(options)
    return options[r:] + options[:r]


def game_question_cards(categories: dict[str, Any]) -> list[dict[str, Any]]:
    """48개 질문을 게임 카드로 바꾼다 — 모델별 1순위(modelPicks)와 선택지(options).

    선택지는 AI 1순위 득표 상위 3개 + GenRank.com 공식 1위(빠졌으면 추가),
    3개 미만이면 그 주제 공식 순위 2~4위로 채운다. 모두 스냅샷의 실제 이름이다.
    """
    out: list[dict[str, Any]] = []
    for key, cat in categories.items():
        rankings = cat.get("rankings") or []
        row1 = rankings[0] if rankings else None
        top1_name = row1.get("name") if row1 else None
        for slug, q in (cat.get("question_results") or {}).items():
            t = first_pick_tally(q)
            tally = t["tally"]
            answered = t["answered"]
            top_pick = tally[0]["name"] if tally else None
            top_votes = tally[0]["votes"] if tally else 0
            top1_votes = next((x["votes"] for x in tally if top1_name and x["name"] == top1_name), 0)
            model_picks = [
                {"model": p["model"], "name": p["name"], "slug": p.get("slug")} for p in t["picks"]
            ]
            options: list[dict[str, Any]] = []
            seen: set[str] = set()

            def add_opt(name: str | None, oslug: str | None, votes: int) -> None:
                if not name or name in seen:
                    return
                seen.add(name)
                options.append(
                    {
                        "name": name,
                        "slug": oslug,
                        "votes": votes,
                        "pct": round(100 * votes / answered) if answered else 0,
                        "isOfficial": bool(top1_name) and name == top1_name,
                    }
                )

            for x in tally[:3]:
                add_opt(x["name"], x.get("slug"), x["votes"])
            add_opt(top1_name, row1.get("slug") if row1 else None, top1_votes)
            for r in rankings[1:5]:
                if len(options) >= 3:
                    break
                add_opt(r.get("name"), r.get("slug"), 0)
            options = options[:4]
            out.append(
                {
                    "key": key,
                    "category_name": cat.get("name_ko"),
                    "slot": cat.get("slot"),
                    "slug": slug,
                    "text": q.get("text") or "",
                    "week_start": q.get("week_start") or cat.get("week_start"),
                    "top1": {
                        "name": top1_name,
                        "slug": row1.get("slug") if row1 else None,
                        "id": row1.get("id") if row1 else None,
                        "rank": row1.get("rank") if row1 else None,
                        "score": row1.get("score") if row1 else None,
                        "previous_rank": row1.get("previous_rank") if row1 else None,
                    },
                    "tally": tally,
                    "model_picks": model_picks,
                    "options": options,
                    "answered": answered,
                    "missing": t["missing"],
                    "distinct": t["distinct"],
                    "top_pick": top_pick,
                    "top_votes": top_votes,
                    "top1_votes": top1_votes,
                    "top1_absent": top1_votes == 0,
                    "top1_plurality": bool(top_pick) and top_pick == top1_name,
                    "majority_other": bool(top_pick) and top_pick != top1_name and top_votes * 2 >= answered > 0,
                    "unanimous": answered > 0 and t["distinct"] == 1,
                    "all_different": answered >= 5 and t["distinct"] == answered,
                }
            )
    return out
