/* 랭크 루틴 — 질문 카드 뒤집기 (브라우저 동작)
   ─────────────────────────────────────────────────────────────────────
   1) 첫 HTML 에는 오늘의 카드·질문 48장 표·원문 링크가 모두 들어 있다(정적 생성).
   2) 이 파일은 그 위에 카드 뒤집기·주제 바꾸기·내 1위 저장·알림(.ics)·공유·주간 확인을 얹는다.
   3) 페이지를 열면 같은 사이트의 data/week.json 을 다시 읽어(캐시 무시)
        - 1.2초 넘게 걸리면 "느린 응답" 안내를 띄우고 저장된 스냅샷으로 먼저 쓴다
        - 6초 안에 못 받거나 HTTP/JSON 오류면 오류 패널 + "다시 시도" 버튼
        - 빈 결과·형식 오류는 빈 결과 안내
        - 더 새 주차(일요일 00:00 KST 시작)가 오면 카드를 갈아 끼운다
   4) 개인 기록(내 선택·뒤집은 카드)은 서버로 보내지 않고 localStorage 에만 남긴다.
   5) 모든 데이터·주소·오류는 안내 배너로 알리고 화면은 깨지지 않는다.
   ───────────────────────────────────────────────────────────────────── */
(function () {
  "use strict";

  var KEY = "rank-routine:v2";
  var FETCH_TIMEOUT_MS = 6000;
  var SLOW_AFTER_MS = 1200;

  var dataEl = document.getElementById("rr-data");
  var page = document.body.getAttribute("data-page");
  var noticeArea = document.getElementById("notice-area");
  var noticeTimers = {};

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  /* ── 안내 배너 ───────────────────────────────────────────── */
  function showNotice(id, html, kind, autoHideMs) {
    if (!noticeArea) return;
    var el = document.getElementById("notice-" + id);
    if (!el) {
      el = document.createElement("p");
      el.id = "notice-" + id;
      noticeArea.appendChild(el);
    }
    el.className = "notice" + (kind ? " notice-" + kind : "");
    el.innerHTML = html;
    if (noticeTimers[id]) { clearTimeout(noticeTimers[id]); delete noticeTimers[id]; }
    if (autoHideMs) {
      noticeTimers[id] = setTimeout(function () { clearNotice(id); }, autoHideMs);
    }
  }
  function clearNotice(id) {
    var el = document.getElementById("notice-" + id);
    if (el && el.parentNode) el.parentNode.removeChild(el);
    if (noticeTimers[id]) { clearTimeout(noticeTimers[id]); delete noticeTimers[id]; }
  }

  function showOfflineNotice() {
    showNotice("offline",
      "인터넷에 연결되어 있지 않아요. 화면의 카드와 순위는 저장된 스냅샷이고, 내 선택·뒤집은 카드 기록은 이 기기에만 저장됩니다. 연결되면 그대로 이어집니다.",
      "offline");
  }
  window.addEventListener("offline", showOfflineNotice);
  window.addEventListener("online", function () {
    clearNotice("offline");
    showNotice("online", "다시 연결되었습니다. 최신 측정을 다시 확인합니다.", "info", 3500);
    if (page === "home") loadWeek(false);
  });
  if (typeof navigator !== "undefined" && navigator.onLine === false) showOfflineNotice();

  /* ── 날짜 도우미 (한국 시간 기준) ─────────────────────────── */
  function kstParts() {
    var t = new Date(Date.now() + 9 * 3600 * 1000);
    return { y: t.getUTCFullYear(), m: t.getUTCMonth() + 1, d: t.getUTCDate(), wd: t.getUTCDay(), h: t.getUTCHours(), mi: t.getUTCMinutes() };
  }
  function isoOf(y, m, d) {
    return y + "-" + String(m).padStart(2, "0") + "-" + String(d).padStart(2, "0");
  }
  function kstTodayIso() { var p = kstParts(); return isoOf(p.y, p.m, p.d); }
  function parseIso(iso) {
    var p = String(iso).slice(0, 10).split("-");
    return new Date(Date.UTC(parseInt(p[0], 10), parseInt(p[1], 10) - 1, parseInt(p[2], 10)));
  }
  function isoAdd(iso, delta) {
    var d = parseIso(iso);
    d.setUTCDate(d.getUTCDate() + delta);
    return isoOf(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate());
  }
  function kstWeekStartIso() {
    var p = kstParts();
    var t = new Date(Date.UTC(p.y, p.m - 1, p.d) - p.wd * 86400000);
    return isoOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate());
  }
  /* 파이썬 date.toordinal() 과 같은 값 (1970-01-01 = 719163) — 오늘의 카드 고르기에 쓴다 */
  function dateOrdinal(iso) {
    return Math.floor(parseIso(iso).getTime() / 86400000) + 719163;
  }

  /* ── .ics 도우미 ──────────────────────────────────────────── */
  function icsDate(iso) { return String(iso).replace(/-/g, ""); }
  function stampUtc() {
    var d = new Date();
    function z(n, w) { return String(n).padStart(w || 2, "0"); }
    return d.getUTCFullYear() + z(d.getUTCMonth() + 1) + z(d.getUTCDate()) + "T" +
      z(d.getUTCHours()) + z(d.getUTCMinutes()) + z(d.getUTCSeconds()) + "Z";
  }
  function icsEscape(s) {
    return String(s == null ? "" : s)
      .replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,")
      .replace(/\r\n/g, "\n").replace(/\r/g, "\n").replace(/\n/g, "\\n");
  }
  function utf8Len(s) {
    var n = 0;
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      if (c < 128) n += 1;
      else if (c < 2048) n += 2;
      else if (c >= 0xD800 && c <= 0xDBFF) { n += 4; i++; }
      else n += 3;
    }
    return n;
  }
  function icsFold(line) {
    var parts = [], cur = "", curBytes = 0;
    for (var i = 0; i < line.length; i++) {
      var ch = line.charAt(i);
      var b = utf8Len(ch);
      var max = parts.length ? 74 : 75;
      if (cur && curBytes + b > max) { parts.push(cur); cur = ch; curBytes = b; }
      else { cur += ch; curBytes += b; }
    }
    parts.push(cur);
    return parts.join("\r\n ");
  }
  function buildIcs(events, calName) {
    var lines = [
      "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Rank Routine//Rank Routine Flip 3.0//KO",
      "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
      "X-WR-CALNAME:" + icsEscape(calName || "랭크 루틴"), "X-WR-TIMEZONE:Asia/Seoul"
    ];
    var stamp = stampUtc();
    events.forEach(function (ev) {
      lines.push("BEGIN:VEVENT");
      lines.push("UID:" + ev.uid);
      lines.push("DTSTAMP:" + stamp);
      lines.push("DTSTART;VALUE=DATE:" + icsDate(ev.date));
      lines.push("DTEND;VALUE=DATE:" + icsDate(isoAdd(ev.date, 1)));
      lines.push("SUMMARY:" + icsEscape(ev.summary));
      if (ev.description) lines.push("DESCRIPTION:" + icsEscape(ev.description));
      if (ev.url) lines.push("URL:" + ev.url);
      lines.push("CATEGORIES:" + icsEscape(ev.category || "랭크 루틴"));
      lines.push("TRANSP:TRANSPARENT");
      lines.push("END:VEVENT");
    });
    lines.push("END:VCALENDAR");
    return lines.map(icsFold).join("\r\n") + "\r\n";
  }
  function downloadIcs(filename, text) {
    try {
      var blob = new Blob([text], { type: "text/calendar;charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.style.display = "none";
      document.body.appendChild(a);
      a.click();
      setTimeout(function () {
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }, 800);
      return true;
    } catch (e) {
      return false;
    }
  }

  if (page !== "home") return;

  /* ── 저장소 ──────────────────────────────────────────────── */
  function loadState() {
    var s = null;
    try { s = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { s = null; }
    if (!s || typeof s !== "object") s = {};
    if (!s.picks || typeof s.picks !== "object") s.picks = {};
    if (!Array.isArray(s.log)) s.log = [];
    return s;
  }
  function saveState() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* 저장소가 막혀도 화면은 그대로 */ }
  }
  var state = loadState();

  /* ── 화면 요소 ───────────────────────────────────────────── */
  var cardEl = document.getElementById("flip-card");
  var chipsEl = document.getElementById("topic-chips");
  var liveEl = document.getElementById("live-status");
  var panelEl = document.getElementById("state-panel");
  var myCardEl = document.getElementById("my-card");
  var myLogEl = document.getElementById("my-log");
  var myCountEl = document.getElementById("my-count");
  var shareStatus = document.getElementById("share-status");
  var nextEditionEl = document.getElementById("next-edition");

  var data = null;
  var activeId = null;
  var fetchSeq = 0;
  var slowTimer = null;
  var linkQ = null, linkC = null;

  function setStatus(text, kind) {
    if (!liveEl) return;
    liveEl.textContent = text;
    liveEl.className = "live-status" + (kind ? " is-" + kind : "");
  }
  function showPanel(html) {
    if (!panelEl) return;
    panelEl.innerHTML = html;
    panelEl.hidden = false;
  }
  function hidePanel() {
    if (!panelEl) return;
    panelEl.hidden = true;
    panelEl.innerHTML = "";
  }

  /* ── 데이터 다루기 ───────────────────────────────────────── */
  function cards() { return (data && Array.isArray(data.cards)) ? data.cards : []; }
  function cardById(id) {
    var list = cards();
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i];
    return null;
  }
  function cardsForKey(key) {
    return cards().filter(function (c) { return c.key === key; });
  }
  function dayCard() {
    var list = cards();
    if (!list.length) return null;
    var featured = list.filter(function (c) { return c.flags && c.flags.majorityOther; });
    var pool = featured.length ? featured : list;
    var ord = dateOrdinal(kstTodayIso());
    return pool[((ord % pool.length) + pool.length) % pool.length];
  }
  function firstStriking(key) {
    var list = cardsForKey(key);
    if (!list.length) return null;
    for (var i = 0; i < list.length; i++) if (list[i].flags && list[i].flags.majorityOther) return list[i];
    return list[0];
  }
  function nextCardInTopic(cur) {
    var list = cardsForKey(cur.key);
    if (list.length < 2) return cur;
    var idx = 0;
    for (var i = 0; i < list.length; i++) if (list[i].id === cur.id) idx = i;
    return list[(idx + 1) % list.length];
  }
  function validCard(c) {
    return !!(c && typeof c.id === "string" && typeof c.q === "string" && c.top1 &&
      Array.isArray(c.tally) && typeof c.answered === "number");
  }
  function validatePayload(p) {
    if (!p || typeof p !== "object") return "malformed";
    if (typeof p.week_start !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(p.week_start)) return "malformed";
    if (!Array.isArray(p.cards)) return "malformed";
    if (!p.cards.length) return "empty";
    for (var i = 0; i < p.cards.length; i++) {
      if (!validCard(p.cards[i])) return "malformed";
    }
    return "ok";
  }
  function adoptPayload(p) {
    data.cards = p.cards;
    data.week.start = p.week_start;
    if (p.edition) data.week.edition = p.edition;
    if (Array.isArray(p.topics)) data.topics = p.topics;
    var end = isoAdd(p.week_start, 6);
    data.week.end = end;
    data.week.dates = [0, 1, 2, 3, 4, 5, 6].map(function (i) { return isoAdd(p.week_start, i); });
    data.week.nextEdition = isoAdd(p.week_start, 7);
  }

  /* ── 내 선택 저장 ────────────────────────────────────────── */
  function weekBucket() {
    var wk = data.week.start;
    if (!state.picks[wk] || typeof state.picks[wk] !== "object") state.picks[wk] = {};
    return state.picks[wk];
  }
  function picksThisWeek() { return weekBucket(); }
  function pickFor(cardId) {
    var b = picksThisWeek();
    return b[cardId] || null;
  }
  function recordPick(card, name) {
    var t = null;
    (card.tally || []).forEach(function (x) { if (x.name === name) t = x; });
    if (!t && card.top1 && card.top1.name === name) t = { name: name, votes: card.top1Votes || 0 };
    var votes = t ? t.votes : 0;
    var rec = {
      name: name,
      votes: votes,
      isTop1: !!(card.top1 && card.top1.name === name),
      date: kstTodayIso(),
      week: data.week.start,
      edition: data.week.edition || "",
      cardId: card.id,
      q: card.q,
      cat: card.cat,
      short: card.short,
      top1: card.top1 ? card.top1.name : "",
      top1Votes: card.top1Votes || 0,
      answered: card.answered || 0
    };
    weekBucket()[card.id] = rec;
    // 같은 날 같은 카드의 같은 선택은 기록에 한 번만 남긴다
    var dup = false;
    for (var i = 0; i < state.log.length; i++) {
      var l = state.log[i];
      if (l.date === rec.date && l.cardId === rec.cardId && l.name === rec.name) { dup = true; break; }
    }
    if (!dup) state.log.unshift({
      date: rec.date, cardId: rec.cardId, q: rec.q, cat: rec.cat, short: rec.short,
      name: rec.name, votes: rec.votes, isTop1: rec.isTop1, answered: rec.answered,
      top1: rec.top1, top1Votes: rec.top1Votes
    });
    if (state.log.length > 60) state.log = state.log.slice(0, 60);
    saveState();
  }

  /* ── 카드 그리기 ─────────────────────────────────────────── */
  function pickOptions(card) {
    var opts = [];
    (card.tally || []).slice(0, 3).forEach(function (t) {
      opts.push({ name: t.name, votes: t.votes, isTop1: !!t.isTop1 });
    });
    var seen = {};
    opts.forEach(function (o) { seen[o.name] = true; });
    if (card.top1 && card.top1.name && !seen[card.top1.name]) {
      opts.push({ name: card.top1.name, votes: card.top1Votes || 0, isTop1: true });
    }
    return opts;
  }

  function tallyHtml(card) {
    var html = "";
    (card.tally || []).slice(0, 3).forEach(function (t) {
      html += '<li class="tally-row' + (t.isTop1 ? " is-top1" : "") + '">' +
        '<span class="tally-name">' + ((t.path || t.url) ? '<a href="' + esc(t.path || t.url) + '"' + (t.path ? "" : ' rel="noopener"') + '>' + esc(t.name) + "</a>" : esc(t.name)) + "</span>" +
        '<span class="tally-bar" aria-hidden="true"><i style="width: ' + esc(t.pct) + '%"></i></span>' +
        '<span class="tally-votes">' + esc(t.votes) + "곳</span></li>";
    });
    return html;
  }

  function cardHtml(card, picked) {
    var rest = (card.tally || []).slice(3);
    var restVotes = 0;
    rest.forEach(function (t) { restVotes += t.votes || 0; });
    var moveKind = (card.top1 && card.top1.moveKind) || "same";
    var moveText = (card.top1 && card.top1.move) || "–";
    var clash;
    if (card.flags && card.flags.absent) {
      clash = "정작 GenRank.com 1위 <strong>" + esc(card.top1.name) + "</strong>는 AI " + esc(card.answered) + "곳 중 <strong>0곳</strong>의 1순위에도 없었습니다.";
    } else {
      clash = "GenRank.com 1위 <strong>" + esc(card.top1.name) + "</strong>를 1순위로 꼽은 AI는 " + esc(card.answered) + "곳 중 <strong>" + esc(card.top1Votes) + "곳</strong>입니다.";
    }
    var picks = pickOptions(card).map(function (o) {
      var on = picked && picked.name === o.name;
      return '<button class="pick-btn' + (o.isTop1 ? " pick-official" : "") + (on ? " is-picked" : "") +
        '" type="button" data-action="pick" data-name="' + esc(o.name) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
        esc(o.name) + " <span>" + (o.isTop1 ? "공식 1위" : esc(o.votes) + "곳") + "</span></button>";
    }).join("");
    return '' +
      '<header class="card-head">' +
        '<p class="card-tags"><span class="topic-tag">' + esc(card.short || card.cat) + '</span>' +
        '<span class="card-serial mono">질문 카드 ' + esc(card.no || "") + " / " + esc(cards().length) + " · " + esc(data.week.edition || "") + " 주차</span></p>" +
        '<p class="card-official"><span class="official-label">GenRank.com 이번 주 1위</span>' +
        (card.top1.path ? '<a class="official-name" href="' + esc(card.top1.path) + '">' + esc(card.top1.name) + "</a>" : '<span class="official-name">' + esc(card.top1.name) + "</span>") +
        '<span class="official-score">' + (typeof card.top1.score === "number" ? card.top1.score.toFixed(1) : "") + "점</span>" +
        '<span class="move move-' + esc(moveKind) + '">' + esc(moveText) + "</span>" +
        (card.top1.url ? ' <a class="src-mini" href="' + esc(card.top1.url) + '" rel="noopener">GenRank ↗</a>' : "") + "</p>" +
      "</header>" +
      '<div class="card-body" id="card-body">' +
        '<p class="card-kicker">이 주제로 AI 6곳이 실제로 받은 질문</p>' +
        '<p class="card-question" id="card-question">“' + esc(card.q) + '”</p>' +
        '<p class="card-lead">1순위 추천 — AI ' + esc(card.answered) + "곳 중 <strong>" + esc(card.topVotes) + "곳</strong></p>" +
        '<p class="card-winner" id="card-winner">' + esc(card.topPick) + "</p>" +
        '<ol class="tally" id="card-tally" aria-label="AI ' + esc(card.answered) + '곳의 1순위 추천">' + tallyHtml(card) + "</ol>" +
        (rest.length ? '<p class="fine card-rest">그 밖에 다른 이름 ' + rest.length + "개에 " + restVotes + "곳의 1순위 표가 갈렸습니다.</p>" : "") +
        '<p class="card-clash" id="card-clash">' + clash + "</p>" +
        (card.missing ? '<p class="fine card-missing">※ AI 6곳 중 ' + esc(card.answered) + "곳만 1순위를 꼽았습니다 (" + esc(card.missing) + "곳은 1순위 없음).</p>" : "") +
      "</div>" +
      '<footer class="card-foot">' +
        '<div class="pick-row" id="card-picks" role="group" aria-label="이번 주 내 1위 정하기">' +
        '<span class="pick-label">이번 주 내 1위 정하기</span>' + picks + "</div>" +
        '<div class="card-cta">' +
        '<button class="btn flip-btn" type="button" data-action="flip">질문 바꿔 뒤집기 <span aria-hidden="true">↻</span></button>' +
        '<a class="act act-source" href="' + esc(card.qUrl) + '" rel="noopener">GenRank.com 질문 원문</a></div>' +
        '<p class="card-src">출처: GenRank.com · ' + esc(data.week.start) + ' 주차 · <a href="' + esc(card.catPath) + '">' + esc(card.cat) + " 순위 1~10</a> · " +
        '<a href="' + esc(card.editionUrl) + '" rel="noopener">' + esc(data.week.edition || "") + " 에디션</a></p>" +
      "</footer>";
  }

  function renderChips() {
    if (!chipsEl) return;
    var active = cardById(activeId);
    var btns = chipsEl.querySelectorAll('[data-action="topic"]');
    Array.prototype.forEach.call(btns, function (b) {
      var on = !!active && b.getAttribute("data-key") === active.key;
      b.classList.toggle("is-on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function renderCard() {
    var card = cardById(activeId) || dayCard();
    if (!card) {
      if (cardEl) cardEl.hidden = true;
      showPanel('<p><strong>이번 주 질문 카드가 비어 있어요.</strong> 저장된 스냅샷에도 불러온 자료에도 질문 카드가 없습니다. 잠시 뒤 다시 시도하거나 <a href="https://www.genrank.com/ko-kr" rel="noopener">GenRank.com</a>에서 이번 주 순위를 확인하세요.</p>' +
        '<div class="state-actions"><button class="act" type="button" data-action="retry-fetch">다시 시도</button></div>');
      return;
    }
    activeId = card.id;
    if (cardEl) {
      cardEl.hidden = false;
      cardEl.setAttribute("data-card-id", card.id);
      cardEl.setAttribute("data-key", card.key);
      cardEl.innerHTML = cardHtml(card, pickFor(card.id));
    }
    renderChips();
  }

  function flipTo(next) {
    if (!next || !cardEl) { activeId = next ? next.id : activeId; renderCard(); return; }
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      activeId = next.id;
      renderCard();
      return;
    }
    cardEl.classList.remove("is-flipping-in");
    cardEl.classList.add("is-flipping-out");
    setTimeout(function () {
      activeId = next.id;
      renderCard();
      cardEl.classList.remove("is-flipping-out");
      cardEl.classList.add("is-flipping-in");
      setTimeout(function () { cardEl.classList.remove("is-flipping-in"); }, 260);
    }, 180);
  }

  /* ── 내 카드 · 기록 ──────────────────────────────────────── */
  function myCardHtml(rec) {
    var card = cardById(rec.cardId);
    var qUrl = card ? card.qUrl : (rec.cardId ? "" : "");
    var flipHref = "?q=" + encodeURIComponent(rec.cardId);
    var same = rec.isTop1 ? "공식 1위 유지" : "공식 1위 뒤집기";
    var votesLine = rec.isTop1
      ? "GenRank.com 1위와 같은 선택 · AI " + rec.answered + "곳 중 " + rec.top1Votes + "곳이 1순위"
      : "AI " + rec.answered + "곳 중 " + rec.votes + "곳이 같은 선택 · GenRank.com 1위는 " + esc(rec.top1);
    return '<article class="my-ticket">' +
      '<p class="my-ticket-head"><span class="mono">' + esc(rec.date) + " · " + esc(rec.edition || data.week.edition || "") + " 주차</span><span>" + esc(rec.short || rec.cat) + " · " + same + "</span></p>" +
      '<p class="my-ticket-q">“' + esc(rec.q) + '”</p>' +
      '<p class="my-ticket-pick">' + esc(rec.name) + "</p>" +
      '<p class="my-ticket-meta">' + votesLine + "</p>" +
      '<div class="my-ticket-actions">' +
      '<button class="act" type="button" data-action="ics-pick">토요일 알림(.ics)</button>' +
      '<button class="act" type="button" data-action="copy-question">이 질문 링크 복사</button>' +
      (qUrl ? '<a class="act act-source" href="' + esc(qUrl) + '" rel="noopener">GenRank.com 질문 원문</a>' : "") +
      '<a class="act" href="' + esc(flipHref) + '">이 질문 카드 열기 →</a>' +
      "</div></article>";
  }

  function renderMine() {
    var b = picksThisWeek();
    var ids = Object.keys(b);
    if (myCountEl) {
      var flipped = 0;
      ids.forEach(function (id) { if (b[id] && !b[id].isTop1) flipped += 1; });
      myCountEl.textContent = "이번 주 " + ids.length + "장 · 공식 1위 뒤집기 " + flipped + "번";
    }
    if (myCardEl) {
      var cur = activeId ? b[activeId] : null;
      if (!cur && ids.length) {
        // 지금 카드에 저장된 선택이 없으면 가장 최근 기록을 보여 준다
        ids.sort(function (a, c) { return String(b[c].date).localeCompare(String(b[a].date)); });
        cur = b[ids[0]];
      }
      myCardEl.innerHTML = cur
        ? myCardHtml(cur)
        : '<p class="mine-empty">아직 정한 카드가 없어요. 위 질문 카드에서 “이번 주 내 1위 정하기” 이름을 눌러 보세요.</p>';
    }
    if (myLogEl) {
      if (!state.log.length) {
        myLogEl.innerHTML = '<li class="fine">아직 뒤집은 카드가 없습니다. 카드에서 이름을 누르면 날짜·질문·내 선택이 여기에 쌓입니다.</li>';
      } else {
        myLogEl.innerHTML = state.log.slice(0, 20).map(function (l) {
          var badge = l.isTop1 ? '<span class="log-same">공식 1위 유지</span>' : '<span class="log-diff">공식 1위 뒤집음</span>';
          return '<li><span class="log-date">' + esc(l.date) + '</span><span class="log-pick">' + esc(l.name) + "</span>" +
            '<span class="log-q">“' + esc(l.q) + '”</span>' + badge +
            ' <a class="src-mini" href="?q=' + encodeURIComponent(l.cardId) + '">카드 열기</a></li>';
        }).join("");
      }
    }
  }

  function renderAll() {
    renderCard();
    renderMine();
  }

  /* ── 주간 확인: data/week.json 다시 읽기 ─────────────────── */
  function describeError(kind, detail) {
    if (kind === "timeout") return "응답 시간 초과(6초)";
    if (kind === "network") return "네트워크 오류";
    if (kind === "http") return "HTTP " + detail;
    if (kind === "empty") return "빈 결과";
    if (kind === "malformed") return "잘못된 형식";
    return detail || "알 수 없는 오류";
  }

  function errorPanelHtml(kind, detail) {
    return "<p><strong>최신 데이터를 불러오지 못했어요</strong> (" + esc(describeError(kind, detail)) +
      "). 저장된 스냅샷(" + esc(data.week.start) + " 주차)으로 계속 볼 수 있고, 내 선택과 기록은 이 기기에 그대로 남습니다.</p>" +
      '<div class="state-actions"><button class="act" type="button" data-action="retry-fetch">다시 시도</button>' +
      '<a class="act act-source" href="https://www.genrank.com/ko-kr" rel="noopener">GenRank.com에서 보기</a>' +
      '<button class="act" type="button" data-action="dismiss-panel">닫기</button></div>';
  }

  function loadWeek(isRetry) {
    if (!data) return;
    var seq = ++fetchSeq;
    var url = (data.dataUrl || "data/week.json") + "?t=" + Date.now(); // 캐시를 무시하고 새로 읽는다
    if (slowTimer) { clearTimeout(slowTimer); slowTimer = null; }
    setStatus("최신 측정 확인 중…", "loading");
    if (!isRetry) hidePanel();

    var done = false;
    var ctrl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var timeoutId = setTimeout(function () {
      if (done) return;
      done = true;
      if (ctrl) { try { ctrl.abort(); } catch (e) {} }
      onFail("timeout");
    }, FETCH_TIMEOUT_MS);
    slowTimer = setTimeout(function () {
      if (done || seq !== fetchSeq) return;
      setStatus("응답이 느립니다 — 저장된 스냅샷으로 먼저 보여드리는 중", "slow");
      showNotice("slow",
        "최신 측정 응답이 느립니다. 저장된 스냅샷(" + esc(data.week.start) + " 주차)으로 먼저 보여드리고 있어요. 응답이 오면 그대로 갱신합니다.",
        "slow");
    }, SLOW_AFTER_MS);

    function finish() {
      done = true;
      clearTimeout(timeoutId);
      if (slowTimer) { clearTimeout(slowTimer); slowTimer = null; }
    }
    function onFail(kind, detail) {
      if (seq !== fetchSeq) return;
      clearNotice("slow");
      setStatus("최신 확인 실패 — 저장된 스냅샷으로 표시 중", "error");
      if (kind === "empty") {
        showPanel('<p><strong>이번 주 질문 카드가 비어 있어요.</strong> 불러온 응답의 카드 목록이 비어 있습니다(' + esc(data.week.start) + " 주차 저장본으로 계속 보여드립니다).</p>" +
          '<div class="state-actions"><button class="act" type="button" data-action="retry-fetch">다시 시도</button>' +
          '<a class="act act-source" href="https://www.genrank.com/ko-kr" rel="noopener">GenRank.com에서 보기</a></div>');
        return;
      }
      showPanel(errorPanelHtml(kind, detail));
    }
    function onOk(payload) {
      if (seq !== fetchSeq) return;
      clearTimeout(timeoutId);
      clearNotice("slow");
      var verdict = validatePayload(payload);
      if (verdict !== "ok") { onFail(verdict); return; }
      if (payload.week_start > data.week.start) {
        adoptPayload(payload);
        activeId = null;
        if (linkQ) { var qc = cardById(linkQ); activeId = qc ? qc.id : null; }
        if (!activeId && linkC) { var cc = firstStriking(linkC); activeId = cc ? cc.id : null; }
        if (!activeId) { var dc = dayCard(); activeId = dc ? dc.id : null; }
        hidePanel();
        setStatus("새 주차(" + payload.week_start + ") 측정을 불러와 갱신했습니다", "good");
        showNotice("updated",
          "새 주차 <strong>" + esc(payload.week_start) + "</strong> 측정을 불러와 카드를 갱신했습니다. 이번 주 질문 카드 " + cards().length + "장입니다.",
          "good", 8000);
        renderAll();
        updateCountdown();
        return;
      }
      hidePanel();
      if (payload.week_start < data.week.start) {
        setStatus("저장된 스냅샷이 더 새 주차(" + data.week.start + ")입니다", "good");
      } else {
        setStatus("최신 측정 확인됨 · " + data.week.start + " 주차 (" + kstParts().h + ":" + String(kstParts().mi).padStart(2, "0") + " KST)", "good");
      }
      if (kstWeekStartIso() > data.week.start) {
        showNotice("stale",
          "새 주간 에디션(" + esc(kstWeekStartIso()) + " 주차)이 아직 이 사이트에 반영되지 않았습니다. 매주 일요일 자동 갱신이 새 순위를 읽어 갱신합니다.",
          "info");
      } else {
        clearNotice("stale");
      }
    }

    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      finish();
      onFail("network");
      return;
    }
    var opts = { cache: "no-store", credentials: "same-origin" };
    if (ctrl) opts.signal = ctrl.signal;
    fetch(url, opts)
      .then(function (res) {
        if (!res.ok) { var e = new Error("HTTP " + res.status); e.kind = "http"; e.status = res.status; throw e; }
        return res.text();
      })
      .then(function (text) {
        var payload;
        try { payload = JSON.parse(text); } catch (err) { var e2 = new Error("bad json"); e2.kind = "malformed"; throw e2; }
        finish();
        onOk(payload);
      })
      .catch(function (err) {
        if (done) return;
        finish();
        var kind = err && err.kind ? err.kind : (err && err.name === "AbortError" ? "timeout" : "network");
        onFail(kind, err && (err.status || (err.message || "").slice(0, 40)));
      });
  }

  /* ── 다음 새 순위까지 ────────────────────────────────────── */
  function updateCountdown() {
    if (!nextEditionEl) return;
    var now = new Date(Date.now() + 9 * 3600 * 1000);
    var day = now.getUTCDay();
    var daysToSunday = (7 - day) % 7;
    if (daysToSunday === 0 && !(now.getUTCHours() === 0 && now.getUTCMinutes() === 0)) daysToSunday = 7;
    var target = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + daysToSunday);
    var diffMin = Math.max(0, Math.round((target - Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), now.getUTCHours(), now.getUTCMinutes())) / 60000));
    var d = Math.floor(diffMin / 1440), h = Math.floor((diffMin % 1440) / 60), m = diffMin % 60;
    if (!data) { nextEditionEl.textContent = "일요일 00:00(KST)"; return; }
    var targetIso = data.week.nextEdition || isoAdd(data.week.start, 7);
    var label = targetIso + " 일요일 00:00(KST)";
    var left = (d > 0 ? d + "일 " : "") + (h > 0 || d > 0 ? h + "시간 " : "") + m + "분 뒤";
    nextEditionEl.textContent = label + " · " + left;
  }

  /* ── .ics 내보내기 ───────────────────────────────────────── */
  function shareUrlFor(card) {
    var base = location.origin + location.pathname;
    return base + "?q=" + encodeURIComponent(card.id);
  }
  function icsToast(filename, count) {
    showNotice("ics",
      "캘린더 파일 <strong>" + esc(filename) + "</strong> (" + count + "개 일정)을 만들었어요. 기기에 저장된 .ics 파일을 열면 캘린더 앱에 추가됩니다." +
      ' <button class="notice-close" type="button" data-action="dismiss-notice" data-notice="ics" aria-label="안내 닫기">닫기</button>',
      "good", 9000);
  }
  function exportPickIcs() {
    var card = cardById(activeId);
    if (!card) { showNotice("ics", "질문 카드를 찾을 수 없어 알림을 만들지 못했어요.", "warn", 5000); return; }
    var pick = pickFor(card.id);
    if (!pick) { showNotice("ics", "먼저 카드에서 “이번 주 내 1위 정하기” 이름을 눌러 주세요.", "info", 5000); return; }
    var today = kstTodayIso();
    var when = data.week.end && data.week.end >= today ? data.week.end : isoAdd(today, 1);
    var desc = [
      "질문: " + card.q,
      "내 선택: " + pick.name + " (AI " + card.answered + "곳 중 " + (pick.votes || 0) + "곳이 같은 선택)",
      "GenRank.com 1위: " + card.top1.name + " · AI " + card.answered + "곳 중 " + card.top1Votes + "곳이 1순위",
      "GenRank.com " + data.week.start + " 주차 · 출처: GenRank.com",
      "질문 원문: " + card.qUrl,
      "카드: " + shareUrlFor(card)
    ].join("\n");
    var ev = {
      uid: when + "-pick-" + card.id + "@rank-routine",
      date: when,
      summary: "질문 뒤집기: " + card.q + " → " + pick.name,
      description: desc,
      url: card.qUrl,
      category: "랭크 루틴 · 내 1위"
    };
    var name = "rank-routine-pick-" + when + ".ics";
    if (downloadIcs(name, buildIcs([ev], "랭크 루틴 · 내 1위"))) icsToast(name, 1);
    else showNotice("ics", "이 브라우저에서는 파일을 바로 내려받지 못해요. 위 “이번 주 질문 7장 .ics” 링크를 이용해 주세요.", "warn", 8000);
  }
  function copyQuestionLink() {
    var card = cardById(activeId);
    if (!card) return;
    var url = shareUrlFor(card);
    var done = function () { if (shareStatus) shareStatus.innerHTML = '질문 링크를 복사했습니다: <a href="' + esc(url) + '">' + esc(url) + "</a>"; };
    var fallback = function () { if (shareStatus) shareStatus.textContent = "질문 링크: " + url; };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(done, fallback);
    } else { fallback(); }
  }

  /* ── 클릭 처리 ───────────────────────────────────────────── */
  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("[data-action]") : null;
    if (!btn) return;
    var action = btn.getAttribute("data-action");

    if (action === "flip") {
      var cur = cardById(activeId);
      if (cur) flipTo(nextCardInTopic(cur));
    } else if (action === "topic") {
      var nxt = firstStriking(btn.getAttribute("data-key"));
      if (nxt) flipTo(nxt);
    } else if (action === "pick") {
      var card = cardById(activeId);
      if (!card) return;
      recordPick(card, btn.getAttribute("data-name"));
      renderCard();
      renderMine();
    } else if (action === "retry-fetch") {
      hidePanel();
      loadWeek(true);
    } else if (action === "dismiss-panel") {
      hidePanel();
    } else if (action === "ics-pick") {
      exportPickIcs();
    } else if (action === "copy-question") {
      copyQuestionLink();
    } else if (action === "dismiss-notice") {
      clearNotice(btn.getAttribute("data-notice"));
    }
  });

  /* ── 시작 ────────────────────────────────────────────────── */
  function boot() {
    try {
      var usp = new URLSearchParams(location.search);
      linkQ = usp.get("q");
      linkC = usp.get("c");
    } catch (e) { /* 주소를 읽지 못하면 오늘의 카드로 */ }

    if (!dataEl) {
      if (panelEl) showPanel('<p><strong>이번 주 질문 카드 데이터를 불러오지 못했어요.</strong> 화면에 저장된 스냅샷이 없습니다. <a href="https://www.genrank.com/ko-kr" rel="noopener">GenRank.com</a>에서 이번 주 순위를 확인해 주세요.</p><div class="state-actions"><button class="act" type="button" data-action="retry-fetch">다시 시도</button></div>');
      return;
    }
    try { data = JSON.parse(dataEl.textContent); } catch (e) { data = null; }
    if (!data || !data.week || !data.week.start || !Array.isArray(data.cards)) {
      data = null;
      showPanel('<p><strong>이번 주 질문 카드 데이터를 읽지 못했어요</strong> (형식 오류). 새로 불러와 다시 시도할 수 있습니다.</p><div class="state-actions"><button class="act" type="button" data-action="reload-page">페이지 새로고침</button></div>');
      return;
    }

    if (linkQ) {
      var qc = cardById(linkQ);
      if (qc) activeId = qc.id;
      else showNotice("deeplink", "주소의 질문 값(“" + esc(String(linkQ).slice(0, 30)) + "”)을 알아볼 수 없어 오늘의 카드로 시작했어요.", "info");
    }
    if (!activeId && linkC) {
      var cc = firstStriking(linkC);
      if (cc) activeId = cc.id;
      else showNotice("deeplink", "주소의 주제 값(“" + esc(String(linkC).slice(0, 30)) + "”)을 알아볼 수 없어 오늘의 카드로 시작했어요.", "info");
    }
    if (!activeId) {
      var dc = dayCard();
      activeId = dc ? dc.id : null;
    }
    if (data.week.nextEdition == null && data.week.start) data.week.nextEdition = isoAdd(data.week.start, 7);
    if (data.week.end == null && data.week.start) data.week.end = isoAdd(data.week.start, 6);

    renderAll();
    updateCountdown();
    setInterval(updateCountdown, 60000);
    loadWeek(false);
  }

  boot();
})();
