"""미니 V8(py_mini_racer)로 app.js 동작을 실제로 돌려 보는 로컬 점검 (pytest 아님).

DOM·fetch·localStorage를 최소한으로 흉내 내어 카드 뒤집기·내 선택·오류 상태를 확인한다.
    python scripts/tests/js_harness_check.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from py_mini_racer import MiniRacer

ROOT = Path(__file__).resolve().parents[2]
APP_JS = (ROOT / "scripts" / "assets" / "app.js").read_text(encoding="utf-8")
HOME = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
WEEK_JSON = (ROOT / "docs" / "data" / "week.json").read_text(encoding="utf-8")
RR = re.search(r'<script type="application/json" id="rr-data">(.*?)</script>', HOME, re.S).group(1)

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
var navigator = { onLine: true, clipboard: { writeText: function (t) { __clip = t; return new SyncPromise(t); } } };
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
function __runTimers(limitMs) {
  var due = __timers.filter(function (t) { return t.ms <= (limitMs || 10000); });
  due.forEach(function (t) { __timers = __timers.filter(function (x) { return x !== t; }); t.fn(); });
}
var __fetchCalls = [];
function fetch(url, opts) {
  __fetchCalls.push({ url: url, opts: opts || {} });
  var mode = __fetchMode;
  if (mode === "network") return new SyncPromise(undefined, new Error("network down"));
  if (mode === "http500") return new SyncPromise({ ok: false, status: 500, text: function () { return ""; } });
  var text = (mode === "malformed") ? "{not json" : __fetchText2;
  return new SyncPromise({ ok: true, status: 200, text: function () { return text; } });
}
["rr-data", "notice-area", "flip-card", "topic-chips", "live-status", "state-panel", "my-card", "my-log", "my-count", "share-status", "next-edition", "card-body", "card-question", "card-winner", "card-tally", "card-clash", "card-picks", "streak-current", "heatmap"].forEach(function (id) { __elements[id] = makeEl(id); });
__elements["rr-data"].textContent = __rr2;
__elements["my-card"].innerHTML = "";
eval(__APP_SRC2);
__elements.__listeners = __listeners;
"""


def run(search="", mode="ok", fetch_text=WEEK_JSON, rr=RR):
    ctx = MiniRacer()
    ctx.eval(
        "var __search = %s; var __fetchMode = %s; var __fetchText2 = %s; var __rr2 = %s; var __APP_SRC2 = %s;"
        % (json.dumps(search), json.dumps(mode), json.dumps(fetch_text), json.dumps(rr), json.dumps(APP_JS))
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


def main():
    # 1) 정상 부팅
    c = run()
    card = c.eval('__elements["flip-card"].innerHTML')
    assert "card-question" in card and "pick-btn" in card, card[:200]
    assert "질문 카드" in card
    assert c.eval('__elements["live-status"].textContent').startswith("최신 측정 확인됨")
    assert c.eval('__elements["state-panel"].hidden') is True
    assert "아직 정한 카드가 없어요" in c.eval('__elements["my-card"].innerHTML')
    cur_id = c.eval('__elements["flip-card"].getAttribute("data-card-id")')
    print("boot ok; card:", cur_id)

    # 2) 뒤집기 → 같은 주제의 다음 질문
    click(c, "flip")
    c.eval("__runTimers(500)")
    nxt = c.eval('__elements["flip-card"].getAttribute("data-card-id")')
    assert nxt != cur_id, (cur_id, nxt)
    print("flip ok:", cur_id, "->", nxt)

    # 3) 내 1위 정하기 → 저장 + 내 카드 + 기록
    name = c.eval('(function(){ var m = __elements["flip-card"].innerHTML.match(/data-name="([^"]+)"/); '
                  'return m ? m[1].replace(/&quot;/g, String.fromCharCode(34)).replace(/&amp;/g, "&") : null; })()')
    click(c, "pick", {"data-name": name})
    mine = c.eval('__elements["my-card"].innerHTML')
    assert "my-ticket" in mine and "토요일 알림(.ics)" in mine, mine[:300]
    stored = json.loads(c.eval('localStorage.getItem("rank-routine:v2")'))
    assert stored["log"] and stored["log"][0]["name"] == name, stored["log"][:1]
    assert "이번 주 1장" in c.eval('__elements["my-count"].textContent')
    assert "log-pick" in c.eval('__elements["my-log"].innerHTML')
    print("pick ok:", name)

    # 4) .ics 내보내기 (downloadIcs는 Blob·URL을 쓰므로 여기서는 클릭이 예외 없이 지나가는지만)
    click(c, "ics-pick")
    print("ics click ok")

    # 5) HTTP 500 → 오류 패널 + 다시 시도 + 저장본 유지
    c = run(mode="http500")
    panel = c.eval('__elements["state-panel"].innerHTML')
    assert "불러오지 못했어요" in panel and "HTTP 500" in panel and "다시 시도" in panel, panel[:300]
    assert c.eval('__elements["state-panel"].hidden') is False
    assert c.eval('__elements["live-status"].textContent').startswith("최신 확인 실패")
    assert "card-question" in c.eval('__elements["flip-card"].innerHTML')
    print("http500 ok")

    # 5b) 다시 시도 버튼 → 다시 읽기
    n1 = c.eval("__fetchCalls.length")
    click(c, "retry-fetch")
    assert c.eval("__fetchCalls.length") == n1 + 1
    print("retry ok")

    # 6) 네트워크 오류
    c = run(mode="network")
    panel = c.eval('__elements["state-panel"].innerHTML')
    assert "네트워크 오류" in panel and "다시 시도" in panel
    print("network ok")

    # 7) 빈 결과
    empty = json.dumps({"schema": 2, "week_start": "2026-12-27", "edition": "2026-53", "cards": []})
    c = run(fetch_text=empty)
    panel = c.eval('__elements["state-panel"].innerHTML')
    assert "비어 있어요" in panel, panel[:300]
    print("empty ok")

    # 8) 잘못된 형식
    c = run(mode="malformed")
    panel = c.eval('__elements["state-panel"].innerHTML')
    assert "잘못된 형식" in panel
    print("malformed ok")

    # 9) 새 주차 데이터 → 갱신 배너 + 주차 변경
    week = json.loads(WEEK_JSON)
    week["week_start"] = "2027-01-03"
    week["edition"] = "2027-01"
    for card in week["cards"]:
        card["week"] = "2027-01-03"
    c = run(fetch_text=json.dumps(week))
    status = c.eval('__elements["live-status"].textContent')
    assert "새 주차" in status and "갱신" in status, status
    assert "2027-01-03" in notices(c), notices(c)[:200]
    print("new week ok:", status)

    # 10) 모르는 ?q= 값 → 안내 + 오늘의 카드
    c = run(search="?q=no-such-question")
    assert "알아볼 수 없어" in notices(c), notices(c)[:200]
    assert "card-question" in c.eval('__elements["flip-card"].innerHTML')
    print("bad deeplink ok")

    # 11) ?q= 유효 → 그 질문 카드로 시작
    c = run(search="?q=film-korean-best-general")
    assert c.eval('__elements["flip-card"].getAttribute("data-card-id")') == "film-korean-best-general"
    html = c.eval('__elements["flip-card"].innerHTML')
    assert "천만 관객" in html and "명량" in html
    print("deeplink ok")

    # 12) ?c= 유효 → 그 주제 첫 카드
    c = run(search="?c=content-music-classical")
    assert c.eval('__elements["flip-card"].getAttribute("data-key")') == "content-music-classical"
    print("topic deeplink ok")

    # 13) 주제 칩 → 그 주제로 전환
    c = run()
    click(c, "topic", {"data-key": "content-music-classical"})
    c.eval("__runTimers(500)")
    assert c.eval('__elements["flip-card"].getAttribute("data-key")') == "content-music-classical"
    print("topic click ok")

    # 14) 카드 링크 복사
    c = run()
    click(c, "copy-question")
    assert "?q=" in c.eval('__elements["share-status"].innerHTML')
    print("copy link ok")

    print("ALL JS HARNESS CHECKS PASSED")


if __name__ == "__main__":
    main()
