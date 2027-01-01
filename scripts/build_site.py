#!/usr/bin/env python3
"""data/snapshot.json → docs/ 정적 사이트 (HTML·OG 이미지·sitemap).

정적 생성이므로 모든 순위·이름·근거가 첫 HTML 안에 들어간다.
브라우저에서는 assets/app.js 가 오늘 날짜·슬롯·바꾸기·도장만 덧붙인다.
"""

from __future__ import annotations

import argparse
import hashlib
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

        # 질문 뒤집기 — 48개 질문 카드 (공식 1위 vs AI 6곳 1순위).
        self.flip = derive.question_flips(self.categories)
        # AI 눈치 게임 — 48개 질문의 모델별 1순위·선택지.
        self.game_q = derive.game_question_cards(self.categories)
        self.models = snapshot.get("models") or []
        self.today_flip = derive.daily_flip_card(self.flip["cards"], self.today_kst)
        self.next_edition = (date.fromisoformat(self.week_start) + timedelta(days=7)).isoformat()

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
        # CSS·JS 주소에 내용 해시를 붙여 새 빌드가 브라우저 캐시에 막히지 않게 한다
        h = hashlib.sha1()
        for name in ("style.css", "app.js"):
            fp = ASSET_SRC / name
            if fp.exists():
                h.update(fp.read_bytes())
        self.asset_v = h.hexdigest()[:10]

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
            "asset_v": self.asset_v,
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
                "next_edition": self.next_edition,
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

    # ── 질문 뒤집기 (49장 카드) ────────────────────────────────────────
    def enrich_flip(self, card: dict[str, Any], root: str = "") -> dict[str, Any]:
        """질문 카드 하나에 화면용 링크·문장을 붙인다 (모든 값은 스냅샷에서 계산)."""
        key = card["key"]
        slug = card["slug"]
        cat = self.categories[key]
        top1 = card["top1"]
        answered = card["answered"] or 0
        tally = []
        for t in card["tally"]:
            tally.append(
                {
                    "name": t["name"],
                    "slug": t.get("slug"),
                    "votes": t["votes"],
                    "pct": round(100 * t["votes"] / answered) if answered else 0,
                    "is_top1": bool(top1.get("name")) and t["name"] == top1["name"],
                    "genrank_url": derive.genrank_entity_url(t["slug"]) if t.get("slug") else None,
                    "path": f"{root}b/{qslug(t['slug'])}/" if t.get("slug") in self.entities else None,
                }
            )
        top1_mv = derive.move(top1.get("rank"), top1.get("previous_rank"))
        if derive.is_first_edition(cat):
            top1_mv = {"kind": "none", "delta": 0, "text": "첫 측정"}
        # 이번 주 내 1위로 고를 수 있는 이름 — 1순위 상위 3개 + (빠졌으면) 공식 1위
        pick_options = [
            {"name": t["name"], "votes": t["votes"], "is_top1": t["is_top1"]} for t in tally[:3]
        ]
        picked_names = {o["name"] for o in pick_options}
        if top1.get("name") and top1["name"] not in picked_names:
            pick_options.append({"name": top1["name"], "votes": card["top1_votes"], "is_top1": True})
        rest = tally[3:]
        top_pick_url = derive.genrank_entity_url(tally[0]["slug"]) if tally and tally[0].get("slug") else None
        return {
            **card,
            "id": slug,
            "top_pick_url": top_pick_url,
            "pick_options": pick_options,
            "rest_names": len(rest),
            "rest_votes": sum(t["votes"] for t in rest),
            "week": self.week_start,
            "edition": self.edition,
            "short": cat.get("slot") and self.slot_by_id[cat["slot"]]["short"] or card.get("category_name"),
            "tally": tally,
            "top1": {
                **top1,
                "path": f"{root}b/{qslug(top1['slug'])}/" if top1.get("slug") in self.entities else None,
                "genrank_url": derive.genrank_entity_url(top1["slug"]) if top1.get("slug") else None,
                "move": top1_mv,
            },
            "cat_path": f"{root}c/{key}/",
            "cat_url": derive.genrank_category_url(key),
            "edition_url": derive.genrank_category_url(key, self.edition),
            "q_path": f"{root}q/{qslug(slug)}/",
            "q_url": derive.genrank_question_url(slug),
            "flip_url": f"{root}?q={qslug(slug)}",
        }

    @staticmethod
    def card_payload(c: dict[str, Any]) -> dict[str, Any]:
        """브라우저(JS)로 넘기는 질문 카드 한 장 — 상대 경로(루트 = 홈)."""
        return {
            "id": c["slug"],
            "no": c.get("no"),
            "key": c["key"],
            "cat": c["category_name"],
            "short": c["short"],
            "q": c["text"],
            "week": c["week_start"],
            "top1": {
                "name": c["top1"]["name"],
                "slug": c["top1"]["slug"],
                "rank": c["top1"]["rank"],
                "score": c["top1"]["score"],
                "move": c["top1"]["move"]["text"],
                "moveKind": c["top1"]["move"]["kind"],
                "path": c["top1"]["path"],
                "url": c["top1"]["genrank_url"],
            },
            "tally": [
                {
                    "name": t["name"],
                    "votes": t["votes"],
                    "pct": t["pct"],
                    "slug": t["slug"],
                    "url": t["genrank_url"],
                    "path": t["path"],
                    "isTop1": t["is_top1"],
                }
                for t in c["tally"]
            ],
            "answered": c["answered"],
            "missing": c["missing"],
            "distinct": c["distinct"],
            "topPick": c["top_pick"],
            "topPickUrl": c.get("top_pick_url"),
            "topVotes": c["top_votes"],
            "top1Votes": c["top1_votes"],
            "flags": {
                "absent": c["top1_absent"],
                "majorityOther": c["majority_other"],
                "unanimous": c["unanimous"],
                "allDiff": c["all_different"],
            },
            "qPath": c["q_path"],
            "qUrl": c["q_url"],
            "catPath": c["cat_path"],
            "catUrl": c["cat_url"],
            "editionUrl": c["edition_url"],
        }

    # ── AI 눈치 게임 (5라운드 블라인드 예측) ─────────────────────────
    def game_card_payload(self, c: dict[str, Any], no: int, root: str = "") -> dict[str, Any]:
        """게임 카드 한 장 — 모델별 1순위(modelPicks)와 선택지(options) 포함."""
        key = c["key"]
        slug = c["slug"]
        cat = self.categories[key]
        top1 = c["top1"]
        answered = c["answered"] or 0
        tally = []
        for t in c["tally"]:
            tally.append(
                {
                    "name": t["name"],
                    "slug": t.get("slug"),
                    "votes": t["votes"],
                    "pct": round(100 * t["votes"] / answered) if answered else 0,
                    "isTop1": bool(top1.get("name")) and t["name"] == top1["name"],
                    "genrank_url": derive.genrank_entity_url(t["slug"]) if t.get("slug") else None,
                    "path": f"{root}b/{qslug(t['slug'])}/" if t.get("slug") in self.entities else None,
                }
            )
        models_by_name: dict[str, list[str]] = {}
        model_picks = []
        for p in c["model_picks"]:
            models_by_name.setdefault(p["name"], []).append(p["model"])
            model_picks.append(
                {
                    "model": p["model"],
                    "name": p["name"],
                    "slug": p.get("slug"),
                    "url": derive.genrank_entity_url(p["slug"]) if p.get("slug") else None,
                }
            )
        options = []
        for o in c["options"]:
            options.append(
                {
                    "name": o["name"],
                    "slug": o.get("slug"),
                    "votes": o["votes"],
                    "pct": o["pct"],
                    "isOfficial": o["isOfficial"],
                    "url": derive.genrank_entity_url(o["slug"]) if o.get("slug") else None,
                    "path": f"{root}b/{qslug(o['slug'])}/" if o.get("slug") in self.entities else None,
                    "models": models_by_name.get(o["name"], []),
                }
            )
        top1_mv = derive.move(top1.get("rank"), top1.get("previous_rank"))
        if derive.is_first_edition(cat):
            top1_mv = {"kind": "none", "delta": 0, "text": "첫 측정"}
        return {
            "id": slug,
            "no": no,
            "key": key,
            "cat": c["category_name"],
            "short": (self.slot_by_id.get(cat.get("slot"), {}) or {}).get("short") or c["category_name"],
            "q": c["text"],
            "week": c["week_start"],
            "top1": {
                "name": top1["name"],
                "slug": top1["slug"],
                "rank": top1["rank"],
                "score": top1["score"],
                "move": top1_mv["text"],
                "moveKind": top1_mv["kind"],
                "path": f"{root}b/{qslug(top1['slug'])}/" if top1.get("slug") in self.entities else None,
                "url": derive.genrank_entity_url(top1["slug"]) if top1.get("slug") else None,
            },
            "tally": tally,
            "options": options,
            "modelPicks": model_picks,
            "answered": answered,
            "missing": c["missing"],
            "distinct": c["distinct"],
            "topPick": c["top_pick"],
            "topPickUrl": derive.genrank_entity_url(c["tally"][0]["slug"]) if c["tally"] and c["tally"][0].get("slug") else None,
            "topVotes": c["top_votes"],
            "top1Votes": c["top1_votes"],
            "flags": {
                "absent": c["top1_absent"],
                "majorityOther": c["majority_other"],
                "unanimous": c["unanimous"],
                "allDiff": c["all_different"],
            },
            "qPath": f"{root}q/{qslug(slug)}/",
            "qUrl": derive.genrank_question_url(slug),
            "catPath": f"{root}c/{key}/",
            "catUrl": derive.genrank_category_url(key),
            "editionUrl": derive.genrank_category_url(key, self.edition),
        }

    def game_payload_cards(self, root: str = "") -> list[dict[str, Any]]:
        return [self.game_card_payload(c, i + 1, root) for i, c in enumerate(self.game_q)]

    def flip_context(self, root: str = "") -> dict[str, Any]:
        """질문 뒤집기 카드·통계·대표 예시 (홈·인사이트·소개에서 함께 쓴다)."""
        cards = [self.enrich_flip(c, root) for c in self.flip["cards"]]
        for i, c in enumerate(cards):
            c["no"] = i + 1
        by_key: dict[str, list[dict[str, Any]]] = {}
        for c in cards:
            by_key.setdefault(c["key"], []).append(c)

        def pick(key: str, slug: str) -> dict[str, Any] | None:
            for c in by_key.get(key, []):
                if c["slug"] == slug:
                    return c
            return None

        # 대표 대비 예시 — 같은 카테고리에서 질문만 바꿨을 때 1순위가 뒤집힌 실제 질문들
        examples = []
        for key, label in (
            ("content-film-korean", "한국 영화"),
            ("content-music-classical", "클래식"),
            ("content-music-pop", "팝"),
        ):
            qs = sorted(by_key.get(key, []), key=lambda c: c["slug"])
            if qs:
                examples.append({"key": key, "name": label, "category_name": qs[0]["category_name"], "cards": qs})
        today_card = self.enrich_flip(self.today_flip, root) if self.today_flip else (cards[0] if cards else None)
        return {
            "cards": cards,
            "by_key": by_key,
            "today": today_card,
            "examples": examples,
            "total": self.flip["total"],
            "top1_absent": self.flip["top1_absent"],
            "top1_absent_pct": self.flip["top1_absent_pct"],
            "top1_present": self.flip["top1_present"],
            "top1_plurality": self.flip["top1_plurality"],
            "majority_other": self.flip["majority_other"],
            "unanimous_other": self.flip["unanimous_other"],
            "unanimous_top1": self.flip["unanimous_top1"],
            "all_different": self.flip["all_different"],
            "swing_categories": self.flip["swing_categories"],
            "answered_models": self.flip["answered_models"],
        }

    # ── 페이지 ─────────────────────────────────────────────────────────
    def build_home(self) -> None:
        root = ""
        flip = self.flip_context(root)
        cards = [self.slot_card(s, root) for s in self.slots]
        insights = self.insight_context(root)
        highlights = insights["highlights"]

        # 이번 주 16가지 주제와 1위 (첫 HTML에 16개 1위 이름이 모두 들어간다)
        top1_list = []
        for c in cards:
            top1_list.append(
                {
                    "id": c["id"],
                    "key": c["category"],
                    "short": c["short"],
                    "cat_name": c["cat_name"],
                    "cat_path": f"c/{c['category']}/",
                    "top1": c["top1"],
                    "top1_path": c["top1_path"],
                    "top1_move": c["top1_move"],
                    "top1_note": c["top1_note"],
                    "score": c["rankings"][0]["score"] if c["rankings"] else None,
                    "genrank_url": c["genrank_url"],
                    "edition_url": c["edition_url"],
                    "flip_cards": flip["by_key"].get(c["category"], []),
                }
            )

        game_cards = self.game_payload_cards(root)
        seed = derive.daily_seed(self.today_kst)
        # 게임 문제 pool: AI 1순위가 3곳 이상으로 뚜렷한 질문(공개가 강렬한 문제) —
        # 주제가 5개 미만이면 전체 48개로 넓힌다.
        pool = [(c["id"], c["key"]) for c in game_cards if c["topVotes"] >= 3]
        if len({k for _, k in pool}) < 5:
            pool = [(c["id"], c["key"]) for c in game_cards]
        round_ids = derive.game_rounds(pool, seed)
        by_id = {c["id"]: c for c in game_cards}
        initial_card = by_id.get(round_ids[0]) if round_ids else None
        initial_options = derive.rotate_options(initial_card["options"], seed, initial_card["id"]) if initial_card else []
        initial = {
            "seed": seed,
            "index": 0,
            "total": len(round_ids) if round_ids else 5,
            "card": initial_card,
            "options": initial_options,
            "roundIds": round_ids,
        }
        models_meta = [{"name": m.get("name")} for m in self.models]

        payload = {
            "schema": 3,
            "week": {
                "start": self.week_start,
                "end": self.dates[-1]["iso"],
                "dates": [d["iso"] for d in self.dates],
                "edition": self.edition,
                "methodology": self.methodology,
                "nextEdition": self.next_edition,
            },
            "todayIso": self.today_kst.isoformat(),
            "siteUrl": config.SITE_BASE + "/",
            "dataUrl": "data/week.json",
            "labels": derive.WEEKDAY_KO,
            "models": models_meta,
            "roundsTotal": len(round_ids) if round_ids else 5,
            "daily": {"date": self.today_kst.isoformat(), "seed": seed, "roundIds": round_ids},
            "cards": game_cards,
            "topics": [
                {
                    "key": c["category"],
                    "id": c["id"],
                    "short": c["short"],
                    "name": c["cat_name"],
                    "path": f"c/{c['category']}/",
                    "top1": c["top1"],
                }
                for c in cards
            ],
        }
        week_json = {
            "schema": 3,
            "week_start": self.week_start,
            "edition": self.edition,
            "methodology": self.methodology,
            "generated_at": self.snapshot.get("fetched_at"),
            "source": "GenRank.com API v2",
            "stats": {
                "total": flip["total"],
                "top1_absent": flip["top1_absent"],
                "top1_absent_pct": flip["top1_absent_pct"],
                "majority_other": len(flip["majority_other"]),
                "unanimous_other": len(flip["unanimous_other"]),
                "all_different": len(flip["all_different"]),
            },
            "models": models_meta,
            "roundsTotal": payload["roundsTotal"],
            "daily": payload["daily"],
            "topics": payload["topics"],
            "cards": payload["cards"],
        }

        stats = {
            "categories": len(cards),
            "entries": insights["consensus"]["entries"],
            "questions": flip["total"],
            "absent": flip["top1_absent"],
        }
        inline_css = (ASSET_SRC / "home.css").read_text(encoding="utf-8") if (ASSET_SRC / "home.css").exists() else ""
        ctx = self.base_ctx(
            "",
            title="랭크 루틴 — AI 6곳 눈치 게임 (5라운드 블라인드 예측)",
            description="GenRank.com이 AI 6곳에 실제로 묻는 질문 48개로 만든 5라운드 블라인드 예측 게임. 내가 먼저 1순위를 찍으면 AI 6곳의 실제 1순위 분포와 공식 1위가 공개됩니다. 나와 가장 닮은 AI 모델 진단, 결과 카드 PNG, 친구 도전장 링크.",
            og="og/home.png",
            page_kind="home",
        )
        ctx.update(
            flip=flip,
            today_card=flip["today"],
            top1_list=top1_list,
            highlights=highlights,
            insights=insights,
            stats=stats,
            today_iso=self.today_kst.isoformat(),
            initial=initial,
            inline_css=inline_css,
            game_cards=game_cards,
            models=models_meta,
            rr_data=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            week_json=json.dumps(week_json, ensure_ascii=False, separators=(",", ":")),
            today_long=f"{self.today_kst.month}월 {self.today_kst.day}일 {derive.WEEKDAY_KO[self.today_index]}요일"
            if self.today_in_week
            else self.week_start,
        )
        self.render("index.html", "index.html", ctx)
        self.write("data/week.json", ctx["week_json"] + "\n")
        self.og_home()

    def build_insights_page(self) -> str:
        """이번 주 데이터 발견 페이지 (/insights/)."""
        root = "../"
        insights = self.insight_context(root)
        ctx = self.base_ctx(
            "insights/",
            title="이번 주 데이터 발견 — 질문이 1위를 뒤집는다 | 랭크 루틴",
            description=f"GenRank.com API v2 응답에서만 계산한 이번 주 발견. 질문 {self.flip['total']}개 중 {self.flip['top1_absent']}개에서 공식 1위가 AI 6곳 1순위 0표, 같은 카테고리에서 질문만 바꿔도 1순위가 뒤집힘. 만장일치 vs 의견 갈림, 급상승, 장기 집권, 초박빙까지. 모든 수치에 원문 링크.",
            og="og/insights.png",
            page_kind="insights",
        )
        ctx.update(insights=insights, flip=self.flip_context(root))
        self.render("insights.html", "insights/index.html", ctx)
        self.og_simple(
            "og/insights.png",
            "질문이 1위를 뒤집는다",
            f"질문 {self.flip['total']}개 중 {self.flip['top1_absent']}개에서 공식 1위는 1순위 0표",
            "데이터 발견",
        )
        return "insights/"

    def build_flip_week_ics(self) -> str:
        """이번 주 7일 → 매일 한 장씩 '오늘의 질문 카드'를 종일 일정(.ics)으로 저장."""
        events = []
        for d in self.dates:
            day = date.fromisoformat(d["iso"])
            card = derive.daily_flip_card(self.flip["cards"], day)
            if not card:
                continue
            answered = card["answered"]
            top1 = card["top1"]
            desc = (
                f"오늘의 질문: {card['text']}\n"
                f"AI {answered}곳 중 {card['top_votes']}곳이 1순위로 꼽은 이름: {card['top_pick']}\n"
                f"GenRank.com 이번 주 1위: {top1['name']} ({card['top1_votes']}곳이 1순위로 꼽음)\n"
                f"GenRank.com {self.week_start} 주차 · 출처: GenRank.com\n"
                f"{derive.genrank_question_url(card['slug'])}"
            )
            events.append(
                {
                    "date": d["iso"],
                    "summary": f"질문 뒤집기: {card['text']}",
                    "description": desc,
                    "url": derive.genrank_question_url(card["slug"]),
                    "category": "랭크 루틴 · 질문 뒤집기",
                    "uid": f"flip-{d['iso']}@rank-routine",
                }
            )
        ics = derive.build_ics(events, f"랭크 루틴 {self.edition} 주차 · 매일 질문 한 장")
        self.write("flip-week.ics", ics)
        return "flip-week.ics"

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
                {"title": c["short"], "path": f"../../c/{c['category']}/", "top1": c["top1"]}
                for c in cards
                if c["id"] != slot["id"]
            ]

            cat_flip_cards = [self.enrich_flip(c, "../../") for c in self.flip["cards"] if c["key"] == key]
            cat_flip_absent = sum(1 for c in cat_flip_cards if c["top1_absent"])
            ctx = self.base_ctx(
                f"c/{key}/",
                title=f"{cat['name_ko']} 순위 1~10과 질문 뒤집기 — 이번 주 1위 {card['top1']} | 랭크 루틴",
                description=f"GenRank.com {cat['name_ko']} {self.week_start} 주차 순위 1~10위, 최근 8주 기록, 이 카테고리의 실제 질문 {len(cat_flip_cards)}개에서 AI 6곳이 1순위로 꼽은 이름. 질문 중 {cat_flip_absent}개에서 공식 1위 {card['top1']}는 1순위 0표.",
                og=f"og/c/{key}.png",
                page_kind="category",
            )
            ctx.update(card={**card, "week_start": self.week_start, "previous_week": self.prev_start,
                             "methodology": self.methodology, "history_weeks": len(weeks),
                             "history_top1": history_top1, "questions": questions,
                             "id_json": json.dumps(card["id"])},
                       siblings=siblings, cat_insight=cat_insight,
                       flip_cards=cat_flip_cards, flip_absent=cat_flip_absent,
                       flip_total=self.flip["total"])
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
                "flip_url": f"{root}?q={qslug(slug)}",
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
            flip=self.flip_context("../"),
        )
        self.render("about.html", "about/index.html", ctx)
        self.og_simple("og/about.png", "랭크 루틴", "GenRank.com API v2로 만드는 주간 루틴", "소개")

        ctx404 = self.base_ctx(
            "404.html",
            title="404 — 페이지를 찾을 수 없습니다 | 랭크 루틴",
            description="찾으시는 페이지가 없습니다. 오늘의 질문 카드에서 이번 주 1위가 뒤집히는 걸 보세요.",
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
        self.og_base("og/home.png", eyebrow="5라운드 블라인드 예측",
                     title="AI 6곳은\n누구 편일까?",
                     subtitle=f"질문 {self.flip['total']}개 중 {self.flip['top1_absent']}개에서 공식 1위는 AI 1순위 0표 · 랭크 루틴")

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
        self.build_flip_week_ics()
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
