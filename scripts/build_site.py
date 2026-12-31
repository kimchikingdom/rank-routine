#!/usr/bin/env python3
"""data/snapshot.json → docs/ 정적 사이트 (HTML·OG 이미지·sitemap).

정적 생성이므로 모든 순위·이름·근거가 첫 HTML 안에 들어간다.
브라우저에서는 assets/app.js 가 오늘 날짜·슬롯·바꾸기·도장만 덧붙인다.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, select_autoescape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import derive  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
TEMPLATES = SCRIPTS / "templates"
ASSET_SRC = SCRIPTS / "assets"

FONT_SERIF = "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf"
FONT_SANS = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"


def qslug(s: str) -> str:
    return quote(str(s), safe="")


class Site:
    def __init__(self, snapshot: dict[str, Any], docs: Path) -> None:
        self.snapshot = snapshot
        self.docs = docs
        self.week_start: str = snapshot["week_start"]
        self.dates = derive.week_dates(self.week_start)
        self.edition = derive.edition_number(self.week_start)
        self.methodology = snapshot.get("methodology_version")
        self.prev_start = (date.fromisoformat(self.week_start) - timedelta(days=7)).isoformat()
        fetched = snapshot.get("fetched_at", "")
        if fetched:
            try:
                utc = datetime.strptime(fetched[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                kst = utc + timedelta(hours=9)
                self.fetched_label = kst.strftime("%Y-%m-%d %H:%M") + " KST"
            except ValueError:
                self.fetched_label = fetched[:16].replace("T", " ") + " UTC"
        else:
            self.fetched_label = ""
        self.today_kst = derive.kst_today()
        self.today_index = (self.today_kst.weekday() + 1) % 7  # 0 = 일요일
        self.today_in_week = self.week_start <= self.today_kst.isoformat() <= self.dates[-1]["iso"]

        self.slots = [dict(s) for s in config.SLOTS]
        self.slot_by_id = {s["id"]: s for s in self.slots}
        self.categories = snapshot["categories"]
        self.cat_by_slot = {c["slot"]: c for c in self.categories.values()}

        # 브랜드 페이지: 상위 10위에 오른 이름들
        self.entities: dict[str, dict[str, Any]] = {}
        for slot in self.slots:
            cat = self.cat_by_slot[slot["id"]]
            for row in cat["rankings"]:
                e = self.entities.setdefault(
                    row["slug"], {"slug": row["slug"], "name": row["name"], "appearances": []}
                )
                e["appearances"].append({"slot": slot, "cat": cat, "row": row})

        self.env = Environment(
            loader=FileSystemLoader(str(TEMPLATES)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.globals["root_of"] = lambda path: self.root_for(path)

    # ── 경로·공통 컨텍스트 ──────────────────────────────────────────────
    @staticmethod
    def root_for(page_path: str) -> str:
        depth = page_path.strip("/").count("/") if page_path.strip("/") else 0
        # "c/coffee/" 은 2단계 → "../../"
        if not page_path or page_path.endswith(".html"):
            return ""
        return "../" * (depth + 1 if page_path.endswith("/") else depth)

    def base_ctx(self, page_path: str, *, title: str, description: str, og: str,
                 page_kind: str, canonical_path: str | None = None,
                 root_override: str | None = None) -> dict[str, Any]:
        # page_path 예: "", "categories/", "c/products-food-coffee/", "b/{slug}/", "about/", "404.html"
        depth = len([p for p in page_path.strip("/").split("/") if p]) if page_path.strip("/") else 0
        if page_path.endswith(".html"):
            depth = max(depth - 1, 0)
        root = "../" * depth if root_override is None else root_override
        canonical = config.SITE_BASE + "/" + (canonical_path if canonical_path is not None else page_path)
        if canonical.endswith("/index.html"):
            canonical = canonical[: -len("index.html")]
        return {
            "root": root,
            "page_kind": page_kind,
            "page_title": title,
            "page_description": description,
            "canonical": canonical,
            "og_image": config.SITE_BASE + "/" + og,
            "repo": config.REPO_URL,
            "site": config,
            "week": {
                "start": self.week_start,
                "end": self.dates[-1]["iso"],
                "edition": self.edition,
                "methodology": self.methodology,
                "fetched_label": self.fetched_label,
                "dates": self.dates,
                "md_range": f"{self.dates[0]['md']} {self.dates[0]['label']} – {self.dates[-1]['md']} {self.dates[-1]['label']}",
                "prev_start": self.prev_start,
            },
            "build_today_long": f"{self.today_kst.month}월 {self.today_kst.day}일 {derive.WEEKDAY_KO[self.today_index]}요일",
            "today_index": self.today_index if self.today_in_week else -1,
        }

    # ── 항목 변환 ──────────────────────────────────────────────────────
    def item(self, cat: dict[str, Any], row: dict[str, Any], root: str) -> dict[str, Any]:
        cons = derive.consensus_for(cat, row["id"]) or {}
        mv = derive.move(row["rank"], row["previous_rank"])
        if derive.is_first_edition(cat):
            mv = {"kind": "none", "delta": 0, "text": "첫 측정"}
        surfaces = cons.get("surfaces") or 0
        total_surfaces = cons.get("total_surfaces") or 0
        if total_surfaces and surfaces == total_surfaces:
            cons_tag = "만장일치"
        elif total_surfaces and surfaces <= total_surfaces / 2:
            cons_tag = "의견 갈림"
        else:
            cons_tag = ""
        return {
            "rank": row["rank"],
            "id": row["id"],
            "slug": row["slug"],
            "name": row["name"],
            "prev": row["previous_rank"],
            "score": row["score"],
            "move": mv,
            "consFull": cons.get("text", ""),
            "consShort": cons.get("short", ""),
            "consSurfaces": surfaces,
            "consTotal": total_surfaces,
            "consTag": cons_tag,
            "consPct": round(100 * surfaces / total_surfaces) if total_surfaces else None,
            "path": f"{root}b/{qslug(row['slug'])}/",
            "genrank_url": derive.genrank_entity_url(row["slug"]),
            "category_url": derive.genrank_category_url(cat["key"]),
        }

    def slot_card(self, slot: dict[str, Any], root: str = "") -> dict[str, Any]:
        cat = self.cat_by_slot[slot["id"]]
        rankings = [self.item(cat, r, root) for r in cat["rankings"]]
        by_rank = {r["rank"]: r for r in rankings}
        rot = []
        for d in self.dates:
            r = by_rank.get(d["index"] + 1) or rankings[-1]
            rot.append({**r, "day_label": d["label"], "md": d["md"], "is_today": d["iso"] == self.today_kst.isoformat()})
        top = rankings[0]
        streak = derive.top1_streak(cat["history"], top["id"])
        if derive.is_first_edition(cat):
            note = "이 카테고리는 이번 주가 첫 측정입니다"
        elif a := derive.new_leader(cat):
            note = (
                "이 카테고리가 새로 측정되며 처음 1위에 올랐습니다"
                if a.get("previous_rank") is None
                else f"지난주 {a.get('previous_rank')}위에서 1위로 올라섰습니다"
            )
        elif streak > 1:
            note = f"최근 {streak}주 연속 1위"
        else:
            note = "지난주에 이어 1위를 지켰습니다"
        return {
            **slot,
            "cat_name": cat["name_ko"],
            "week_start": self.week_start,
            "previous_week": self.prev_start,
            "methodology": self.methodology,
            "brands": cat.get("brands"),
            "questions_count": cat.get("questions_count"),
            "genrank_url": derive.genrank_category_url(cat["key"]),
            "edition_url": derive.genrank_category_url(cat["key"], self.edition),
            "top1": top["name"],
            "top1_path": top["path"],
            "top1_move": top["move"],
            "top1_note": note,
            "rankings": rankings,
            "rotation": rot,
            "is_default": bool(slot.get("default")),
        }

    # ── 렌더 도우미 ────────────────────────────────────────────────────
    def write(self, rel: str, text: str) -> None:
        p = self.docs / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def render(self, template: str, rel: str, ctx: dict[str, Any]) -> None:
        self.write(rel, self.env.get_template(template).render(**ctx))

    # ── 데이터 발견 (인사이트) ─────────────────────────────────────────
    def insight_context(self, root: str = "") -> dict[str, Any]:
        """스냅샷에서만 계산한 사실 + 각 사실이 나온 GenRank.com 원문 링크."""
        cats = self.categories
        cons = derive.consensus_overview(cats)
        for c in cons["by_category"]:
            c["path"] = f"{root}c/{c['key']}/"
            c["genrank_url"] = derive.genrank_category_url(c["key"])
            c["edition_url"] = derive.genrank_category_url(c["key"], self.edition)
            c["top1_genrank_url"] = derive.genrank_entity_url(c["top1_slug"]) if c["top1_slug"] else None
        for e in cons["divided_entries"]:
            e["path"] = f"{root}b/{qslug(e['slug'])}/"
            e["genrank_url"] = derive.genrank_entity_url(e["slug"])
            e["category_path"] = f"{root}c/{e['category']}/"
        mdt = cons.get("most_divided_top1")
        if mdt:
            mdt["path"] = f"{root}c/{mdt['key']}/"
        mu = cons.get("most_unanimous")
        if mu:
            mu["path"] = f"{root}c/{mu['key']}/"

        streaks = derive.streak_board(cats)
        for r in streaks["rows"]:
            r["path"] = f"{root}c/{r['key']}/"
            r["genrank_url"] = derive.genrank_category_url(r["key"])
            r["entity_genrank_url"] = derive.genrank_entity_url(r["slug"]) if r.get("slug") else None

        gaps = derive.top2_gaps(cats)
        for r in gaps["rows"]:
            r["path"] = f"{root}c/{r['key']}/"
            r["genrank_url"] = derive.genrank_category_url(r["key"])
            r["edition_url"] = derive.genrank_category_url(r["key"], self.edition)
            r["first"]["genrank_url"] = derive.genrank_entity_url(r["first"]["slug"])
            r["second"]["genrank_url"] = derive.genrank_entity_url(r["second"]["slug"])

        qa = derive.question_agreement(cats)
        for r in qa["unanimous"] + qa["all_different"]:
            r["path"] = f"{root}q/{qslug(r['slug'])}/"
            r["genrank_url"] = derive.genrank_question_url(r["slug"])
            r["category_path"] = f"{root}c/{r['key']}/"
            r["category_genrank_url"] = derive.genrank_category_url(r["key"])

        climbs = derive.all_climbs(cats, 8)
        for x in climbs:
            row = x["entity"]
            x["path"] = f"{root}b/{qslug(row['slug'])}/"
            x["genrank_url"] = derive.genrank_entity_url(row["slug"])
            x["category_path"] = f"{root}c/{x['category']}/"
            x["category_genrank_url"] = derive.genrank_category_url(x["category"])
            x["category_url"] = derive.genrank_category_url(x["category"], self.edition)

        highlights = derive.week_highlights(cats)
        for group in ("new_leaders", "top_climbs"):
            for x in highlights[group]:
                row = x["entity"]
                x["path"] = f"{root}b/{qslug(row['slug'])}/"
                x["genrank_url"] = derive.genrank_entity_url(row["slug"])
                x["category_path"] = f"{root}c/{x['category']}/"
                x["category_genrank_url"] = derive.genrank_category_url(x["category"])

        return {
            "consensus": cons,
            "streak": streaks,
            "gaps": gaps,
            "questions": qa,
            "climbs": climbs,
            "highlights": highlights,
        }

    # ── 페이지 ─────────────────────────────────────────────────────────
    def build_home(self) -> None:
        root = ""
        cards = [self.slot_card(s, root) for s in self.slots]
        default_cards = [c for c in cards if c["is_default"]]
        today_index = self.today_index if self.today_in_week else 0

        default_slot_cards = []
        for c in default_cards:
            it = c["rotation"][today_index]
            default_slot_cards.append({**c, "today": it})

        insights = self.insight_context(root)
        highlights = insights["highlights"]

        # 브라우저에서 다시 그릴 데이터 (16개 슬롯 × 10위) — 각 항목에 GenRank.com 원문 링크 포함
        embed_slots = {}
        for c in cards:
            embed_slots[c["id"]] = {
                "title": c["title"],
                "short": c["short"],
                "category": c["category"],
                "catName": c["cat_name"],
                "catPath": f"c/{c['category']}/",
                "categoryUrl": c["genrank_url"],
                "editionUrl": c["edition_url"],
                "items": [
                    {
                        "rank": r["rank"],
                        "id": r["id"],
                        "slug": r["slug"],
                        "name": r["name"],
                        "prev": r["prev"],
                        "move": r["move"],
                        "consShort": r["consShort"],
                        "consFull": r["consFull"],
                        "path": r["path"],
                        "genrankUrl": r["genrank_url"],
                        "categoryUrl": r["category_url"],
                    }
                    for r in c["rankings"]
                ],
            }
        rr_data = {
            "week": {
                "start": self.week_start,
                "end": self.dates[-1]["iso"],
                "dates": [d["iso"] for d in self.dates],
            },
            "todayIso": self.today_kst.isoformat(),
            "edition": self.edition,
            "defaultSlots": [c["id"] for c in default_cards],
            "slotOrder": [s["id"] for s in self.slots],
            "slots": embed_slots,
            "labels": derive.WEEKDAY_KO,
            "siteUrl": config.SITE_BASE + "/",
        }
        stats = {
            "categories": len(cards),
            "entries": insights["consensus"]["entries"],
            "questions": insights["questions"]["total"],
            "unanimous": insights["consensus"]["unanimous"],
        }
        ctx = self.base_ctx(
            "",
            title="랭크 루틴 — AI 6곳이 뽑은 순위로 만드는 주간 루틴",
            description="이번 주 작은 선택 일곱 개를 AI 6곳이 뽑은 GenRank.com 순위 1~7위로 미리 정해 두세요. 일요일부터 토요일까지 하나씩, 해냈으면 도장을 찍는 주간 루틴 플래너.",
            og="og/home.png",
            page_kind="home",
        )
        ctx.update(
            card_list=cards,
            slot_cards=cards,
            default_slots=[c["id"] for c in default_cards],
            default_slot_cards=default_slot_cards,
            highlights=highlights,
            insights=insights,
            stats=stats,
            today_iso=self.today_kst.isoformat(),
            rr_data=json.dumps(rr_data, ensure_ascii=False, separators=(",", ":")),
            today_long=f"{self.today_kst.month}월 {self.today_kst.day}일 {derive.WEEKDAY_KO[self.today_index]}요일"
            if self.today_in_week
            else self.week_start,
        )
        self.render("index.html", "index.html", ctx)
        # OG
        self.og_home()

    def build_insights_page(self) -> str:
        """이번 주 데이터 발견 페이지 (/insights/)."""
        root = "../"
        insights = self.insight_context(root)
        ctx = self.base_ctx(
            "insights/",
            title="이번 주 데이터 발견 — AI 6곳 만장일치·급상승·장기 집권 | 랭크 루틴",
            description="GenRank.com API v2 응답에서만 계산한 이번 주 발견. AI 6곳 만장일치 vs 의견 갈림, 이번 주 급상승, 연속 1위 장기 집권, 1·2위 초박빙과 독주, 질문별 AI 첫 추천 일치. 모든 수치에 원문 링크.",
            og="og/insights.png",
            page_kind="insights",
        )
        ctx.update(insights=insights)
        self.render("insights.html", "insights/index.html", ctx)
        self.og_simple(
            "og/insights.png",
            "순위표 뒤에 숨은 다섯 가지 발견",
            "만장일치 vs 의견 갈림 · 급상승 · 장기 집권 · 초박빙 · 질문 일치",
            "데이터 발견",
        )
        return "insights/"

    def build_routine_ics(self) -> str:
        """기본 루틴(커피·점심·K-드라마)의 이번 주 7일 종일 일정을 docs/routine.ics 로 저장."""
        events = []
        for d in self.dates:
            for slot in self.slots:
                if not slot.get("default"):
                    continue
                cat = self.cat_by_slot[slot["id"]]
                rot = derive.rotation(cat)
                row = rot[d["index"]] if d["index"] < len(rot) else None
                if not row:
                    continue
                cons = derive.consensus_for(cat, row["id"]) or {}
                mv = derive.move(row["rank"], row["previous_rank"])
                desc = (
                    f"{slot['title']} {row['rank']}위 · {mv['text']}"
                    + (f" · {cons['text']}" if cons.get("text") else "")
                    + f" · GenRank.com {self.week_start} 주차 · 출처: GenRank.com"
                )
                events.append(
                    {
                        "date": d["iso"],
                        "summary": f"{slot['short']}: {row['name']} ({row['rank']}위)",
                        "description": desc,
                        "url": derive.genrank_entity_url(row["slug"]),
                        "category": slot["title"],
                        "uid": f"{d['iso']}-{slot['id']}@rank-routine",
                    }
                )
        ics = derive.build_ics(events, f"랭크 루틴 {self.edition} 주차 (기본 루틴)")
        self.write("routine.ics", ics)
        return "routine.ics"

    def build_categories(self) -> None:
        cards = [self.slot_card(s, "../") for s in self.slots]
        for c in cards:
            c["path"] = f"../c/{c['category']}/"
        ctx = self.base_ctx(
            "categories/",
            title="루틴 종류 — 16가지 슬롯 | 랭크 루틴",
            description="커피, 점심, 빵, 맥주, K-드라마, 애니, 클래식, 식물까지 16가지 루틴 슬롯. 이번 주 GenRank.com 1위 미리 보기와 카테고리별 순위 페이지.",
            og="og/categories.png",
            page_kind="categories",
        )
        ctx.update(slot_cards=cards)
        self.render("categories.html", "categories/index.html", ctx)
        self.og_simple("og/categories.png", "루틴 종류 16가지", "이번 주 GenRank.com 1위 미리 보기", "16가지 슬롯")

    def build_category_pages(self) -> list[str]:
        paths = []
        cards = [self.slot_card(s, "../../") for s in self.slots]
        for slot in self.slots:
            card = next(c for c in cards if c["id"] == slot["id"])
            cat = self.cat_by_slot[slot["id"]]
            key = cat["key"]

            # 순위에 연속 1위·이동 정보 덧붙이기
            rankings = []
            for r in card["rankings"]:
                streak = derive.top1_streak(cat["history"], r["id"]) if r["rank"] == 1 else 0
                rankings.append({**r, "streak": streak if streak > 1 else 0})
            card = {**card, "rankings": rankings}
            card["risers"] = derive.risers(cat, 3)
            riser_items = [self.item(cat, x, "../../") for x in card["risers"]]
            card["risers"] = [
                {"name": i["name"], "path": i["path"], "move": i["move"], "genrank_url": i["genrank_url"]}
                for i in riser_items
            ]
            # 이 카테고리만의 데이터 발견 (합의도·초박빙/독주)
            cat_overview = derive.consensus_overview({key: cat})
            cat_cons = cat_overview["by_category"][0] if cat_overview["by_category"] else None
            cat_gap_info = derive.top2_gaps({key: cat})
            cat_insight = {
                "consensus": cat_cons,
                "divided_entries": cat_overview["divided_entries"],
                "gap": cat_gap_info["tightest_one"],
            }

            # 최근 N주 1위
            hist = cat["history"]
            weeks = [w["week_start"] for w in hist["weeks"]]
            top1_by_week = []
            for i, w in enumerate(weeks):
                row = None
                for e in hist["entities"]:
                    if i < len(e["ranks"]) and e["ranks"][i] == 1:
                        row = e
                        break
                top1_by_week.append((w, row))
            history_top1 = []
            for w, e in top1_by_week:
                in_pages = bool(e and e["slug"] in self.entities)
                history_top1.append(
                    {
                        "week_start": w,
                        "name": e["name"] if e else "–",
                        "path": f"../../b/{qslug(e['slug'])}/" if in_pages else None,
                        "genrank_url": derive.genrank_entity_url(e["slug"]) if e and e.get("slug") else None,
                        "is_latest": w == weeks[-1] if weeks else False,
                    }
                )

            # 질문
            questions = []
            for q in cat["questions"]:
                has_page = q["slug"] in cat.get("question_results", {})
                questions.append(
                    {
                        **q,
                        "path": f"../../q/{qslug(q['slug'])}/" if has_page else None,
                        "genrank_url": derive.genrank_question_url(q["slug"]),
                    }
                )

            siblings = [
                {"title": c["title"], "path": f"../../c/{c['category']}/", "top1": c["top1"]}
                for c in cards
                if c["id"] != slot["id"]
            ]

            ctx = self.base_ctx(
                f"c/{key}/",
                title=f"{card['title']} — {cat['name_ko']} 순위와 7일 로테이션 | 랭크 루틴",
                description=f"GenRank.com {cat['name_ko']} {self.week_start} 주차 순위 1~10위와 요일별 배치. 이번 주 1위 {card['top1']}. {card['tagline']}",
                og=f"og/c/{key}.png",
                page_kind="category",
            )
            ctx.update(card={**card, "week_start": self.week_start, "previous_week": self.prev_start,
                             "methodology": self.methodology, "history_weeks": len(weeks),
                             "history_top1": history_top1, "questions": questions,
                             "id_json": json.dumps(card["id"])},
                       siblings=siblings, cat_insight=cat_insight)
            self.render("category.html", f"c/{key}/index.html", ctx)
            self.og_category(key, card["title"], cat["name_ko"], card["top1"], card["top1_move"], card["top1_note"])
            paths.append(f"c/{key}/")

            # 질문 페이지
            for slug, qres in cat.get("question_results", {}).items():
                paths.append(self.build_question_page(slot, cat, card, slug, qres))
        return paths

    def build_question_page(self, slot: dict[str, Any], cat: dict[str, Any], card: dict[str, Any],
                            slug: str, qres: dict[str, Any]) -> str:
        root = "../../"
        top_entities = []
        for e in qres["top_entities"]:
            has_page = e.get("slug") in self.entities
            top_entities.append(
                {
                    **e,
                    "path": f"{root}b/{qslug(e['slug'])}/" if has_page else None,
                    "genrank_url": derive.genrank_entity_url(e["slug"]) if e.get("slug") else None,
                }
            )
        model_picks = []
        for m in qres.get("model_picks", []):
            picks = []
            for p in m.get("picks", []):
                has = p.get("slug") in self.entities
                picks.append(
                    {
                        **p,
                        "path": f"{root}b/{qslug(p['slug'])}/" if has else None,
                        "genrank_url": derive.genrank_entity_url(p["slug"]) if p.get("slug") else None,
                    }
                )
            model_picks.append({**m, "picks": picks})
        week_start = qres.get("week_start") or self.week_start
        from_week = (date.fromisoformat(week_start) - timedelta(days=21)).isoformat()
        other = [
            {"path": f"{root}q/{qslug(s)}/", "text": r["text"], "genrank_url": derive.genrank_question_url(s)}
            for s, r in cat.get("question_results", {}).items()
            if s != slug
        ]
        text = qres["text"]
        ctx = self.base_ctx(
            f"q/{slug}/",
            title=f"“{text}” — AI 6곳 답변에 많이 나온 이름 | 랭크 루틴",
            description=f"GenRank.com이 AI 6곳에 묻는 질문 “{text}”. 최근 4주 답변에서 가장 많이 나온 이름과 등장 횟수, 모델별 첫 추천.",
            og=f"og/q/{slug}.png",
            page_kind="question",
        )
        ctx.update(
            q={
                "text": text,
                "slug": slug,
                "week_start": week_start,
                "from_week": from_week,
                "to_week": week_start,
                "methodology": self.methodology,
                "cat_name": cat["name_ko"],
                "cat_path": f"{root}c/{cat['key']}/",
                "slot_title": slot["title"],
                "top_entities": top_entities,
                "model_picks": model_picks,
                "genrank_url": derive.genrank_question_url(slug),
                "cat_genrank_url": derive.genrank_category_url(cat["key"]),
                "cat_edition_url": derive.genrank_category_url(cat["key"], self.edition),
                "other_questions": other,
            }
        )
        self.render("question.html", f"q/{slug}/index.html", ctx)
        self.og_question(slug, text, top_entities[0]["name"] if top_entities else "", cat["name_ko"])
        return f"q/{slug}/"

    def build_brand_pages(self) -> list[str]:
        paths = []
        for slug, ent in self.entities.items():
            root = "../../"
            appearances = []
            for ap in ent["appearances"]:
                slot, cat, row = ap["slot"], ap["cat"], ap["row"]
                it = self.item(cat, row, root)
                hist = derive.history_series(cat["history"], row["id"])
                weeks = cat["history"]["weeks"]
                history = []
                for i, h in enumerate(hist):
                    w = h["week_start"]
                    history.append({"week_start": w, "short": f"{int(w[5:7])}/{int(w[8:10])}", "rank": h["rank"],
                                    "is_latest": w == weeks[-1]["week_start"] if weeks else False})
                appearances.append(
                    {
                        "slot_title": slot["title"],
                        "cat_name": cat["name_ko"],
                        "cat_path": f"{root}c/{cat['key']}/",
                        "cat_genrank_url": derive.genrank_category_url(cat["key"]),
                        "cat_edition_url": derive.genrank_category_url(cat["key"], self.edition),
                        "rank": row["rank"],
                        "previous_rank": row["previous_rank"],
                        "move": it["move"],
                        "consFull": it["consFull"] or "아직 답변 언급 집계가 없습니다",
                        "streak": derive.top1_streak(cat["history"], row["id"]),
                        "weeks_at_top": derive.top1_weeks(cat["history"], row["id"]),
                        "history_weeks": len(weeks),
                        "oldest_week": weeks[0]["week_start"] if weeks else self.week_start,
                        "history": history,
                        "day_label": derive.WEEKDAY_KO[row["rank"] - 1] if row["rank"] <= 7 else "",
                    }
                )
            first = ent["appearances"][0]
            related = [
                {**self.item(first["cat"], r, root), "rank": r["rank"]}
                for r in first["cat"]["rankings"]
                if r["slug"] != slug
            ]
            ctx = self.base_ctx(
                f"b/{slug}/",
                title=f"{ent['name']} — {appearances[0]['slot_title']} 이번 주 {appearances[0]['rank']}위 | 랭크 루틴",
                description=f"GenRank.com {self.week_start} 주차에서 {ent['name']}의 순위와 최근 8주 기록, AI 6곳 답변 언급 수. {appearances[0]['cat_name']} {appearances[0]['rank']}위.",
                og=f"og/b/{slug}.png",
                page_kind="brand",
            )
            ctx.update(
                brand={
                    "name": ent["name"],
                    "slug": slug,
                    "week_start": self.week_start,
                    "methodology": self.methodology,
                    "appearances": appearances,
                    "genrank_url": derive.genrank_entity_url(slug),
                    "related": related,
                    "related_title": first["slot"]["short"],
                }
            )
            self.render("brand.html", f"b/{slug}/index.html", ctx)
            self.og_brand(slug, ent["name"], appearances[0]["slot_title"], appearances[0]["rank"], appearances[0]["move"])
            paths.append(f"b/{slug}/")
        return paths

    def build_static_pages(self) -> None:
        insights = self.insight_context("../")
        ctx = self.base_ctx(
            "about/",
            title="소개와 API — 랭크 루틴",
            description="랭크 루틴이 무엇을, 언제, 왜 하는지. GenRank.com API v2 경로, 주간 갱신 방식, 사실 계산 방법, 출처와 라이선스.",
            og="og/about.png",
            page_kind="about",
        )
        ctx.update(
            insights_note_entries=insights["consensus"]["entries"],
            insights_note_questions=insights["questions"]["total"],
        )
        self.render("about.html", "about/index.html", ctx)
        self.og_simple("og/about.png", "랭크 루틴", "GenRank.com API v2로 만드는 주간 루틴", "소개")

        ctx404 = self.base_ctx(
            "404.html",
            title="404 — 페이지를 찾을 수 없습니다 | 랭크 루틴",
            description="찾으시는 페이지가 없습니다. 오늘의 루틴에서 이번 주 7일을 시작해 보세요.",
            og="og/home.png",
            page_kind="404",
            root_override="/rank-routine/",
        )
        self.render("404.html", "404.html", ctx404)

    def build_sitemap(self, paths: list[str]) -> None:
        urls = [""] + paths + ["categories/", "about/"]
        today = self.today_kst.isoformat()
        lines = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u in urls:
            lines.append("  <url>")
            lines.append(f"    <loc>{config.SITE_BASE}/{u}</loc>")
            lines.append(f"    <lastmod>{today}</lastmod>")
            lines.append("  </url>")
        lines.append("</urlset>")
        self.write("sitemap.xml", "\n".join(lines) + "\n")
        self.write("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: " + config.SITE_BASE + "/sitemap.xml\n")
        self.write(".nojekyll", "")

    # ── OG 이미지 ──────────────────────────────────────────────────────
    def _fonts(self) -> tuple[Any, Any, Any]:
        from PIL import ImageFont

        return (
            lambda size: ImageFont.truetype(FONT_SERIF, size),
            lambda size: ImageFont.truetype(FONT_SANS, size),
            FONT_SANS,
        )

    @staticmethod
    def _wrap(draw: Any, text: str, font: Any, max_width: int) -> list[str]:
        lines, cur = [], ""
        for ch in text:
            if ch == "\n":
                lines.append(cur)
                cur = ""
                continue
            trial = cur + ch
            if draw.textlength(trial, font=font) > max_width and cur:
                lines.append(cur)
                cur = ch
            else:
                cur = trial
        lines.append(cur)
        # 단어 중간에서 끊긴 줄은 공백 기준으로 다듬는다
        return [ln.strip() for ln in lines if ln.strip()]

    def og_base(
        self,
        rel_path: str,
        *,
        eyebrow: str,
        title: str,
        subtitle: str = "",
        footer: str = "출처: GenRank.com",
        accent: bool = True,
    ) -> None:
        from PIL import Image, ImageDraw

        W, H = 1200, 630
        paper, ink, muted, line, acc = (244, 239, 228), (27, 24, 20), (122, 113, 99), (214, 203, 183), (196, 68, 43)
        img = Image.new("RGB", (W, H), paper)
        d = ImageDraw.Draw(img)
        serif, sans, _ = self._fonts()

        # 테두리 규칙선
        d.rectangle([40, 40, W - 40, H - 40], outline=line, width=2)

        # 상단: 워드마크 + 주차
        f_word = serif(30)
        d.text((76, 72), "랭크 루틴", font=f_word, fill=ink)
        f_small = sans(20)
        badge = f"GenRank.com · {self.edition} 주차"
        bw = d.textlength(badge, font=f_small)
        d.text((W - 76 - bw, 80), badge, font=f_small, fill=muted)

        # 왼쪽 세로 악센트 눈금 7개 (7일)
        for i in range(7):
            hgt = 18 + (i % 3) * 10
            y = 190 + i * 26
            fill = acc if i == 3 else ink
            if accent:
                d.rectangle([76, y, 76 + 10, y + hgt], fill=fill)

        x0 = 120
        # eyebrow
        if eyebrow:
            f_eye = sans(24)
            d.text((x0, 150), eyebrow, font=f_eye, fill=acc)

        # 제목: 크기 자동 조정 + 줄바꿈
        max_w = W - x0 - 80
        size = 88 if len(title) <= 16 else 68 if len(title) <= 30 else 54 if len(title) <= 60 else 42
        while True:
            f_title = serif(size)
            lines = self._wrap(d, title, f_title, max_w)
            total_h = len(lines) * int(size * 1.28)
            if total_h <= 270 or size <= 30:
                break
            size -= 4
        y = 220 if not subtitle else 208
        for ln in lines[:4]:
            d.text((x0, y), ln, font=f_title, fill=ink)
            y += int(size * 1.28)

        # 밑줄
        d.rectangle([x0, y + 12, x0 + 96, y + 18], fill=acc)
        y += 44

        if subtitle:
            f_sub = sans(28)
            for ln in self._wrap(d, subtitle, f_sub, max_w)[:2]:
                d.text((x0, y), ln, font=f_sub, fill=muted)
                y += 38

        # 하단
        f_foot = sans(22)
        d.text((76, H - 86), footer, font=f_foot, fill=ink)
        site = "kimchikingdom.github.io/rank-routine"
        sw = d.textlength(site, font=f_foot)
        d.text((W - 76 - sw, H - 86), site, font=f_foot, fill=muted)

        p = self.docs / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        img.save(p, "PNG", optimize=True)

    def og_home(self) -> None:
        self.og_base("og/home.png", eyebrow="이번 주 작은 선택 일곱 개",
                     title="AI 6곳이 뽑은 순위로\n미리 정해 두세요", subtitle="커피·점심·볼거리, 일요일부터 토요일까지 하나씩 · 랭크 루틴")

    def og_simple(self, rel: str, title: str, subtitle: str, eyebrow: str) -> None:
        self.og_base(rel, eyebrow=eyebrow, title=title, subtitle=subtitle)

    def og_category(self, key: str, slot_title: str, cat_name: str, top1: str, mv: dict[str, Any], note: str) -> None:
        sub = f"이번 주 1위 {top1} ({mv['text']}) · {note}"
        self.og_base(f"og/c/{key}.png", eyebrow=slot_title, title=cat_name,
                     subtitle=sub[:76], footer="출처: GenRank.com · 순위 1~10 · 8주 기록")

    def og_brand(self, slug: str, name: str, slot_title: str, rank: int, mv: dict[str, Any]) -> None:
        self.og_base(f"og/b/{slug}.png", eyebrow=slot_title, title=name,
                     subtitle=f"이번 주 {rank}위 ({mv['text']}) · 최근 8주 순위와 AI 6곳 답변 언급",
                     footer="출처: GenRank.com · 브랜드 페이지")

    def og_question(self, slug: str, text: str, top_name: str, cat_name: str) -> None:
        sub = f"최근 4주 답변에서 가장 많이 나온 이름: {top_name}" if top_name else cat_name
        self.og_base(f"og/q/{slug}.png", eyebrow=f"GenRank.com 질문 · {cat_name}", title=f"“{text}”",
                     subtitle=sub, footer="출처: GenRank.com · 질문 페이지")

    # ── 실행 ───────────────────────────────────────────────────────────
    def build(self) -> dict[str, Any]:
        if self.docs.exists():
            # 생성물만 지운다 (docs 는 빌드 산출물 전용 디렉터리)
            for child in self.docs.iterdir():
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        self.docs.mkdir(parents=True, exist_ok=True)

        # assets 복사
        (self.docs / "assets").mkdir(parents=True, exist_ok=True)
        for name in ("style.css", "app.js", "favicon.svg"):
            src = ASSET_SRC / name
            if src.exists():
                shutil.copy2(src, self.docs / "assets" / name)

        self.build_home()
        self.build_categories()
        paths = ["categories/"]
        paths += self.build_category_pages()
        paths += self.build_brand_pages()
        paths.append(self.build_insights_page())
        self.build_static_pages()
        paths.append("about/")
        self.build_routine_ics()
        self.build_sitemap(paths)

        html_count = sum(1 for _ in self.docs.rglob("*.html"))
        png_count = sum(1 for _ in self.docs.rglob("*.png"))
        return {"html": html_count, "png": png_count, "paths": len(paths)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(config.SNAPSHOT_PATH))
    ap.add_argument("--docs", default=str(config.DOCS_DIR))
    args = ap.parse_args()
    snapshot = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    site = Site(snapshot, Path(args.docs))
    stats = site.build()
    print(f"빌드 완료 — HTML {stats['html']}개, OG 이미지 {stats['png']}개, URL {stats['paths']}개 → {args.docs}")


if __name__ == "__main__":
    main()
