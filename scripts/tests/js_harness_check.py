"""미니 V8(py_mini_racer)로 app.js 동작을 실제로 돌려 보는 로컬 점검 (pytest 아님).

DOM·fetch·localStorage를 최소한으로 흉내 내어 5라운드 게임(선택→공개→결과),
도전장 링크·.ics·위키 요약·오류 상태를 확인한다.
    python scripts/tests/js_harness_check.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from py_mini_racer import MiniRacer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import derive  # noqa: E402

APP_JS = (ROOT / "scripts" / "assets" / "app.js").read_text(encoding="utf-8")
HOME = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
WEEK_JSON = (ROOT / "docs" / "data" / "week.json").read_text(encoding="utf-8")
RR = re.search(r'<script type="application/json" id="rr-data">(.*?)</script>', HOME, re.S).group(1)
RR_DATA = json.loads(RR)
WEEK = json.loads(WEEK_JSON)

HARNESS = r"""
function makeEl(id) {
  var el = { id: id, innerHTML: "", textContent: "", className: "", hidden: false, style: {}, attrs: {}, _children: [], parentNode: null };
  el.classList = {
    _s: {},
    add: function (c) { this._s[c] = 1; },
    remove: function (c) { delete this._s[c]; },
    toggle: function (c, on) { if (on === undefined) on = !this._s[c]; if (on) this._s[c] = 1; else delete this._s[c]; },
    contains: function (c) { return !!this._s[c]; }
  };
  el.setAttribute = function (k, v) { this.attrs[k] = String(v); };
  el.getAttribute = function (k) { return (k in this.attrs) ? this.attrs[k] : null; };
  el.hasAttribute = function (k) { return k in this.attrs; };
  el.appendChild = function (c) { c.parentNode = this; this._children.push(c); return c; };
  el.removeChild = function (c) { this._children = this._children.filter(function (x) { return x !== c; }); return c; };
  el.querySelectorAll = function () { return []; };
  return el;
}
var __elements = {};
var __listeners = {};
var document = {
  body: { getAttribute: function (k) { return k === "data-page" ? "home" : null; } },
  getElementById: function (id) { return (id in __elements) ? __elements[id] : null; },
  createElement: function (tag) { return makeEl(tag); },
  addEventListener: function (type, fn) { (__listeners[type] = __listeners[type] || []).push(fn); }
};
var window = { addEventListener: function () {}, matchMedia: function () { return { matches: false }; } };
var navigator = { onLine: __online, clipboard: { writeText: function (t) { __clip = t; return new SyncPromise(t); } } };
var localStorage = { _d: {}, getItem: function (k) { return (k in this._d) ? this._d[k] : null; }, setItem: function (k, v) { this._d[k] = String(v); } };
var location = { origin: "https://kimchikingdom.github.io", pathname: "/rank-routine/", search: __search };
var __clip = null;
function URLSearchParams(str) { this.str = str || ""; }
URLSearchParams.prototype.get = function (k) { var m = new RegExp("[?&]" + k + "=([^&#]*)").exec(this.str); return m ? decodeURIComponent(m[1].replace(/\+/g, " ")) : null; };
URLSearchParams.prototype.has = function (k) { return new RegExp("[?&]" + k + "=").test(this.str); };
function SyncPromise(value, error) { this.value = value; this.error = error; }
SyncPromise.prototype.then = function (onFul, onRej) {
  try {
    if (this.error) { return onRej ? new SyncPromise(onRej(this.error)) : this; }
    var r = onFul ? onFul(this.value) : this.value;
    if (r instanceof SyncPromise) return r;
    return new SyncPromise(r);
  } catch (e) { return new SyncPromise(undefined, e); }
};
SyncPromise.prototype.catch = function (onRej) { return this.then(null, onRej); };
function AbortController() { this.signal = {}; this.abort = function () {}; }
var __timers = [], __tid = 1;
function setTimeout(fn, ms) { var id = __tid++; __timers.push({ id: id, fn: fn, ms: ms || 0 }); return id; }
function clearTimeout(id) { __timers = __timers.filter(function (t) { return t.id !== id; }); }
function setInterval(fn, ms) { return 0; }
var __fetchCalls = [];
function fetch(url, opts) {
  __fetchCalls.push({ url: url, opts: opts || {} });
  if (url.indexOf("wikipedia.org") >= 0) {
    if (url.indexOf("opensearch") >= 0) {
      return new SyncPromise({ ok: true, status: 200, text: function () { return JSON.stringify(["q", ["기생충"], [""], ["u"]]); } });
    }
    return new SyncPromise({ ok: true, status: 200, text: function () { return JSON.stringify({ title: "기생충", extract: "봉준호 감독의 2019년 영화.", thumbnail: { source: "https://img.example/x.jpg" }, content_urls: { desktop: { page: "https://ko.wikipedia.org/wiki/기생충" } } }); } });
  }
  var mode = __fetchMode;
  if (mode === "network") return new SyncPromise(undefined, new Error("network down"));
  if (mode === "http500") return new SyncPromise({ ok: false, status: 500, text: function () { return ""; } });
  var text = (mode === "malformed") ? "{not json" : __fetchText2;
  return new SyncPromise({ ok: true, status: 200, text: function () { return text; } });
}
["rr-data", "notice-area", "game", "result", "live-status", "state-panel", "round-count", "progress-track", "sound-toggle", "next-edition", "wiki-box", "share-status"].forEach(function (id) { __elements[id] = makeEl(id); });
__elements["result"].hidden = true;
__elements["rr-data"].textContent = __rr2;
eval(__APP_SRC2);
__elements.__listeners = __listeners;
"""


def run(search="", mode="ok", fetch_text=WEEK_JSON, rr=RR, online=True):
    ctx = MiniRacer()
    ctx.eval(
        "var __search = %s; var __fetchMode = %s; var __fetchText2 = %s; var __rr2 = %s; var __APP_SRC2 = %s; var __online = %s;"
        % (json.dumps(search), json.dumps(mode), json.dumps(fetch_text), json.dumps(rr),
           json.dumps(APP_JS), "true" if online else "false")
    )
    ctx.eval(HARNESS)
    return ctx


def click(ctx, action, extra=None):
    attrs = {"data-action": action}
    attrs.update(extra or {})
    ctx.eval(
        "var __attrs = %s; var __btn = { getAttribute: function(k){ return (k in __attrs) ? __attrs[k] : null; }, "
        "hasAttribute: function(k){ return k in __attrs; } }; __listeners.click[0]({ target: { closest: function(){ return __btn; } } });"
        % json.dumps(attrs)
    )


def notices(ctx):
    return ctx.eval('__elements["notice-area"]._children.map(function(x){return x.innerHTML}).join(" ")') or ""


def html(ctx, el_id):
    return ctx.eval('__elements["%s"].innerHTML' % el_id)


def text(ctx, el_id):
    return ctx.eval('__elements["%s"].textContent' % el_id)


def round_plan(seed, cards, first_id=None):
    """app.js 와 같은 FNV-1a 로 5라운드 id 와 정답(option idx)을 계산한다."""
    pool = [(c["id"], c["key"]) for c in cards if c.get("topVotes", 0) >= 3]
    if len({k for _, k in pool}) < 5:
        pool = [(c["id"], c["key"]) for c in cards]
    ids = derive.game_rounds(pool, seed, first_id=first_id)
    by_id = {c["id"]: c for c in cards}
    plan = []
    for cid in ids:
        c = by_id[cid]
        opts = derive.rotate_options(c["options"], seed, cid)
        correct = next((i for i, o in enumerate(opts) if o["name"] == c["topPick"]), 0)
        official = next((i for i, o in enumerate(opts) if o["name"] == c["top1"]["name"]), None)
        plan.append({"id": cid, "opts": [o["name"] for o in opts], "correct": correct,
                     "official": official, "q": c["q"], "topPick": c["topPick"]})
    return plan


def play_rounds(c, indices):
    for idx in indices:
        click(c, "answer", {"data-idx": str(idx)})
        assert "verdict-main" in html(c, "game"), html(c, "game")[:200]
        click(c, "next")


def main():
    cards = RR_DATA["cards"]
    plan = round_plan("20270102", cards)
    challenge_picks = "".join(str(p["correct"]) for p in plan)
    print("plan:", [(p["id"], p["correct"]) for p in plan])

    # 1) 정상 부팅 — 첫 화면에 1라운드 질문과 선택지, 설명 문단 없음
    c = run()
    g = html(c, "game")
    assert "question-text" in g and g.count('data-action="answer"') >= 3, g[:200]
    assert "opt-btn" in g and "1순위" in g
    assert html(c, "round-count") == "<b>1</b> / 5", text(c, "round-count")
    assert text(c, "live-status").startswith("최신 측정 확인됨")
    assert c.eval('__elements["state-panel"].hidden') is True
    assert plan[0]["q"] in html(c, "game") or plan[0]["q"].replace("'", "&#39;") in html(c, "game")
    assert plan[0]["opts"][0] in g
    print("boot ok:", plan[0]["id"])

    # 2) 선택 → 즉시 공개: AI 1순위 분포·공식 1위·모델 이름·다음 버튼
    click(c, "answer", {"data-idx": str(plan[0]["correct"])})
    rv = html(c, "game")
    assert "verdict-main" in rv and "bar-row" in rv and "GenRank.com 1위" in rv, rv[:300]
    assert "model-chip" in rv and "다음 라운드" in rv
    assert "AI 1순위" in rv and "GenRank ↗" in rv
    assert "is-done" in html(c, "progress-track")
    print("reveal ok")

    # 3) 5라운드 완주 (4개 적중 + 마지막 일부러 오답)
    picks = [plan[0]["correct"], plan[1]["correct"], plan[2]["correct"], plan[3]["correct"]]
    wrong = (plan[4]["correct"] + 1) % len(plan[4]["opts"])
    picks.append(wrong)
    # 1라운드는 이미 답했고 next 대기 상태
    for i in range(1, 4):
        click(c, "next")
        assert html(c, "round-count").startswith("<b>%d</b>" % (i + 1)), text(c, "round-count")
        click(c, "answer", {"data-idx": str(picks[i])})
        assert "verdict-main" in html(c, "game")
    click(c, "next")  # 4 → 5
    click(c, "answer", {"data-idx": str(picks[4])})
    assert "결과 보기" in html(c, "game")
    click(c, "next")

    res = html(c, "result")
    assert c.eval('__elements["result"].hidden') is False
    assert "결과" in res and "가장 닮은 AI" in res and "가장 다른 AI" in res, res[:400]
    assert "편향 진단" in res and "5라운드 되짚기" in res
    assert "Claude Haiku 5.5" in res or "GPT-6 Luna" in res
    assert 'data-action="save-card"' in res and 'data-action="copy-result"' in res
    assert 'data-action="ics-next"' in res and 'data-action="new-game"' in res and 'data-action="restart"' in res
    assert 'class="score-num">4<' in res, res[:500]
    stored = json.loads(c.eval('localStorage.getItem("rank-routine:v3")'))
    assert stored["history"] and stored["history"][0]["score"] == 4, stored["history"][:1]
    assert stored["best"]["score"] == 4
    url_now = c.eval("location.href") if c.eval("typeof location.href") != "undefined" else ""
    # location.href 는 하네스에 없으므로 share-status/도전장 링크로 확인
    print("result ok: score 4")

    # 3b) 위키백과 요약 자동 로드 (외부 데이터)
    wb = html(c, "wiki-box")
    assert "봉준호" in wb and "위키백과 문서" in wb, wb[:200]
    assert "Google 검색" in wb and "네이버 검색" in wb
    print("wiki ok")

    # 4) 도전장 링크 복사
    click(c, "copy-result")
    ss = html(c, "share-status")
    assert "?r=20270102-" in ss, ss[:200]
    copied = c.eval("__clip")
    assert "?r=20270102-" in copied and copied.endswith("-" + "".join(str(x) for x in picks))
    print("copy challenge ok:", copied)

    # 5) .ics (다음 주 알림) 클릭이 예외 없이 지나가는지
    click(c, "ics-next")
    assert "알림" in notices(c) or "캘린더" in notices(c) or "내려받지 못해요" in notices(c), notices(c)[:300]
    print("ics click ok")

    # 6) 결과 카드 저장 클릭 — 하네스 canvas 없음 → 안내만, 예외 없음
    click(c, "save-card")
    print("save-card click ok")

    # 7) 같은 5문제 다시 → 1라운드로, 결과 숨김
    click(c, "restart")
    assert c.eval('__elements["result"].hidden') is True
    assert html(c, "round-count") == "<b>1</b> / 5"
    assert "question-text" in html(c, "game")
    print("restart ok")

    # 8) 새 5문제 → seed 가 바뀌어 다른 문제/같은 문제라도 다시 시작
    click(c, "new-game")
    assert html(c, "round-count") == "<b>1</b> / 5" and "question-text" in html(c, "game")
    print("new game ok")

    # 9) 소리 토글
    before = c.eval('__elements["sound-toggle"].getAttribute("aria-pressed")')
    click(c, "sound")
    after = c.eval('__elements["sound-toggle"].getAttribute("aria-pressed")')
    assert before == "true" and after == "false", (before, after)
    click(c, "sound")
    print("sound toggle ok")

    # 10) HTTP 500 → 오류 패널 + 다시 시도 + 저장본 유지
    c = run(mode="http500")
    panel = html(c, "state-panel")
    assert "불러오지 못했어요" in panel and "HTTP 500" in panel and "다시 시도" in panel, panel[:300]
    assert c.eval('__elements["state-panel"].hidden') is False
    assert text(c, "live-status").startswith("최신 확인 실패")
    assert "question-text" in html(c, "game") or "opt-btn" in html(c, "game")
    print("http500 ok")
    n1 = c.eval("__fetchCalls.length")
    click(c, "retry-fetch")
    assert c.eval("__fetchCalls.length") == n1 + 1
    print("retry ok")

    # 11) 네트워크 오류 · 빈 결과 · 잘못된 형식
    c = run(mode="network")
    panel = html(c, "state-panel")
    assert "네트워크 오류" in panel and "다시 시도" in panel
    print("network ok")

    empty = json.dumps({"schema": 3, "week_start": "2026-12-27", "edition": "2026-53", "cards": []})
    c = run(fetch_text=empty)
    assert "비어 있어요" in html(c, "state-panel"), html(c, "state-panel")[:300]
    print("empty ok")

    c = run(mode="malformed")
    assert "잘못된 형식" in html(c, "state-panel")
    print("malformed ok")

    # 12) 새 주차 데이터 → 갱신 배너 + 주차 변경
    week = json.loads(WEEK_JSON)
    week["week_start"] = "2027-01-03"
    week["edition"] = "2027-01"
    for card in week["cards"]:
        card["week"] = "2027-01-03"
    c = run(fetch_text=json.dumps(week))
    status = text(c, "live-status")
    assert "새 주차" in status and "갱신" in status, status
    assert "2027-01-03" in notices(c), notices(c)[:200]
    print("new week ok:", status)

    # 13) 모르는 ?q= 값 → 안내 + 오늘의 5문제
    c = run(search="?q=no-such-question")
    assert "알아볼 수 없어" in notices(c), notices(c)[:200]
    assert "opt-btn" in html(c, "game")
    print("bad deeplink ok")

    # 14) ?q= 유효 → 그 질문이 1라운드
    c = run(search="?q=film-korean-best-general")
    assert "천만 관객" in html(c, "game")
    assert html(c, "round-count") == "<b>1</b> / 5"
    print("q deeplink ok")

    # 15) ?c= 유효 → 그 주제 질문이 1라운드
    c = run(search="?c=content-music-classical")
    assert "클래식" in html(c, "game")
    print("topic deeplink ok")

    # 16) ?r= 도전장 → 같은 seed·같은 문제, 친구 점수 안내
    c = run(search="?r=20270102-" + challenge_picks)
    assert "도전장" in notices(c) and "친구" in notices(c), notices(c)[:200]
    g = html(c, "game")
    assert plan[0]["q"] in g or plan[0]["q"].replace("'", "&#39;") in g
    assert plan[0]["opts"][0] in g
    print("challenge deeplink ok")

    # 17) ?r= 잘못된 값 → 안내 + 오늘의 5문제
    c = run(search="?r=nonsense")
    assert "알아볼 수 없어" in notices(c)
    print("bad challenge ok")

    # 18) 오프라인 → 배너 + 게임은 계속 (저장본)
    c = run(online=False)
    assert "연결되어 있지 않아요" in notices(c)
    assert "opt-btn" in html(c, "game")
    print("offline ok")

    print("ALL JS HARNESS CHECKS PASSED")


if __name__ == "__main__":
    main()
