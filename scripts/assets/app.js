/* 랭크 루틴 — AI 6곳 눈치 게임 (브라우저 동작)
   ─────────────────────────────────────────────────────────────────────
   1) 첫 HTML 에 1라운드 질문·선택지와 질문 48개 데이터가 들어 있다(정적 생성).
   2) 이 파일은 5라운드 게임을 굴린다:
        선택 → 즉시 AI 6곳의 실제 1순위 분포·공식 1위 공개(소리·진동) → 5라운드
        → 결과: 나와 가장 닮은/다른 AI 모델, 편향 진단, 결과 카드 PNG(canvas),
          친구 도전장 링크(?r=), 다음 주 .ics, 위키백과 요약(외부 데이터) + 검색·지도 링크.
   3) 페이지를 열면 같은 사이트의 data/week.json 을 다시 읽어(캐시 무시)
        - 1.2초 넘게 걸리면 "느린 응답" 안내를 띄우고 저장된 스냅샷으로 먼저 쓴다
        - 6초 안에 못 받거나 HTTP/JSON 오류면 오류 패널 + "다시 시도" 버튼
        - 빈 결과·형식 오류는 빈 결과 안내
        - 더 새 주차(일요일 00:00 KST 시작)가 오면 카드를 갈아 끼운다
   4) 개인 기록(게임 결과·소리 설정)은 서버로 보내지 않고 localStorage 에만 남긴다.
   5) 모든 데이터·주소·오류는 안내 배너로 알리고 화면은 깨지지 않는다.
   ───────────────────────────────────────────────────────────────────── */
(function () {
  "use strict";

  var KEY = "rank-routine:v3";
  var FETCH_TIMEOUT_MS = 6000;
  var SLOW_AFTER_MS = 1200;
  var ROUNDS_TOTAL = 5;

  var dataEl = document.getElementById("rr-data");
  var page = document.body.getAttribute("data-page");
  var noticeArea = document.getElementById("notice-area");
  var noticeTimers = {};

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function enc(s) { return encodeURIComponent(String(s == null ? "" : s)); }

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
      "인터넷에 연결되어 있지 않아요. 화면의 문제와 순위는 저장된 스냅샷이고, 게임은 그대로 할 수 있으며 기록은 이 기기에만 저장됩니다. 연결되면 그대로 이어집니다.",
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
  function dailySeedFor(iso) { return String(iso).replace(/-/g, ""); }

  /* ── 해시 · 문제 고르기 (파이썬 derive.py 와 같은 FNV-1a) ──── */
  function fnv1a(str) {
    var h = 0x811c9dc5;
    var s = String(str == null ? "" : str);
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      var bytes = [];
      if (c < 0x80) bytes = [c];
      else if (c < 0x800) bytes = [0xc0 | (c >> 6), 0x80 | (c & 63)];
      else if (c >= 0xd800 && c <= 0xdbff) {
        var c2 = s.charCodeAt(++i);
        var cp = 0x10000 + ((c & 0x3ff) << 10) + (c2 & 0x3ff);
        bytes = [0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 63), 0x80 | ((cp >> 6) & 63), 0x80 | (cp & 63)];
      } else bytes = [0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63)];
      for (var j = 0; j < bytes.length; j++) {
        h ^= bytes[j];
        h = Math.imul(h, 0x01000193) >>> 0;
      }
    }
    return h >>> 0;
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
      "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Rank Routine//Rank Routine Blind Game 4.0//KO",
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

  /* ── 저장소 (localStorage) ───────────────────────────────── */
  function loadStore() {
    var s = null;
    try { s = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { s = null; }
    if (!s || typeof s !== "object") s = {};
    if (typeof s.sound !== "boolean") s.sound = true;
    if (!Array.isArray(s.history)) s.history = [];
    if (!s.best || typeof s.best !== "object") s.best = { score: -1, date: null };
    return s;
  }
  function saveStore() {
    try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* 저장소가 막혀도 화면은 그대로 */ }
  }
  var store = loadStore();

  /* ── 화면 요소 ───────────────────────────────────────────── */
  var liveEl = document.getElementById("live-status");
  var panelEl = document.getElementById("state-panel");
  var gameEl = document.getElementById("game");
  var resultEl = document.getElementById("result");
  var roundCountEl = document.getElementById("round-count");
  var progressEl = document.getElementById("progress-track");
  var soundEl = document.getElementById("sound-toggle");
  var nextEditionEl = document.getElementById("next-edition");

  var data = null;
  var game = null;
  var fetchSeq = 0;
  var slowTimer = null;
  var audioCtx = null;
  var wikiCache = {};
  var linkQ = null, linkC = null, linkR = null;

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
  function validCard(c) {
    return !!(c && typeof c.id === "string" && typeof c.q === "string" && c.top1 &&
      Array.isArray(c.tally) && Array.isArray(c.options) && c.options.length >= 2 &&
      Array.isArray(c.modelPicks) && typeof c.answered === "number");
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
    if (Array.isArray(p.models)) data.models = p.models;
    if (p.roundsTotal) data.roundsTotal = p.roundsTotal;
    if (p.daily) data.daily = p.daily;
    data.week.end = isoAdd(p.week_start, 6);
    data.week.dates = [0, 1, 2, 3, 4, 5, 6].map(function (i) { return isoAdd(p.week_start, i); });
    data.week.nextEdition = isoAdd(p.week_start, 7);
  }

  /* ── 문제 고르기 · 선택지 순서 ───────────────────────────── */
  function buildRoundIds(seed, firstId) {
    var list = cards();
    // 게임 pool: AI 1순위가 3곳 이상으로 뚜렷한 질문(공개가 강렬한 문제). 주제가 5개 미만이면 전체.
    var pool = list.filter(function (c) { return (c.topVotes || 0) >= 3; });
    var keysSeen = {};
    pool.forEach(function (c) { keysSeen[c.key] = true; });
    if (Object.keys(keysSeen).length < ROUNDS_TOTAL) pool = list;
    var pairs = pool.map(function (c) { return { id: c.id, key: c.key, score: fnv1a(seed + "|" + c.id) }; });
    var sorted = pairs.slice().sort(function (a, b) {
      if (a.score !== b.score) return a.score - b.score;
      return a.id < b.id ? -1 : (a.id > b.id ? 1 : 0);
    });
    var out = [], seen = {};
    if (firstId) {
      var fc = cardById(firstId);
      if (fc) { out.push(fc.id); seen[fc.key] = true; }
    }
    for (var j = 0; j < sorted.length && out.length < ROUNDS_TOTAL; j++) {
      if (seen[sorted[j].key]) continue;
      if (out.indexOf(sorted[j].id) >= 0) continue;
      out.push(sorted[j].id);
      seen[sorted[j].key] = true;
    }
    return out;
  }
  function rotateOptions(options, seed, cardId) {
    if (!options || !options.length) return options || [];
    var r = fnv1a(seed + "|" + cardId) % options.length;
    return options.slice(r).concat(options.slice(0, r));
  }
  function optionsFor(card, seed) { return rotateOptions(card.options || [], seed, card.id); }

  /* ── 소리 · 진동 ─────────────────────────────────────────── */
  function playTones(freqs, durMs, type) {
    if (!store.sound) return;
    try {
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!audioCtx) audioCtx = new AC();
      var t0 = audioCtx.currentTime;
      var dur = (durMs || 110) / 1000;
      for (var i = 0; i < freqs.length; i++) {
        var osc = audioCtx.createOscillator();
        var gain = audioCtx.createGain();
        osc.type = type || "triangle";
        osc.frequency.value = freqs[i];
        gain.gain.setValueAtTime(0.0001, t0 + i * dur * 0.9);
        gain.gain.exponentialRampToValueAtTime(0.16, t0 + i * dur * 0.9 + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, t0 + (i + 1) * dur * 0.9);
        osc.connect(gain); gain.connect(audioCtx.destination);
        osc.start(t0 + i * dur * 0.9);
        osc.stop(t0 + (i + 1) * dur * 0.9 + 0.02);
      }
    } catch (e) { /* 소리를 낼 수 없는 브라우저에서도 게임은 그대로 */ }
  }
  function playFeedback(kind) {
    if (kind === "hit") playTones([660, 880], 120, "triangle");
    else if (kind === "official") playTones([440, 330], 130, "sine");
    else playTones([240], 160, "sawtooth");
    try { if (navigator.vibrate) navigator.vibrate(kind === "hit" ? [12, 36, 12] : 28); } catch (e) {}
  }
  function syncSoundButton() {
    if (!soundEl) return;
    soundEl.setAttribute("aria-pressed", store.sound ? "true" : "false");
    soundEl.textContent = store.sound ? "소리 켬" : "소리 끔";
  }

  /* ── 게임 시작 · 라운드 그리기 ───────────────────────────── */
  function startGame(opts) {
    opts = opts || {};
    var seed = opts.seed || dailySeedFor(kstTodayIso());
    var firstId = opts.firstId || null;
    var ids = buildRoundIds(seed, firstId);
    var rounds = [];
    for (var i = 0; i < ids.length; i++) { var c = cardById(ids[i]); if (c) rounds.push(c); }
    if (!rounds.length) { renderNoCards(); return; }
    game = {
      seed: seed,
      roundIds: ids,
      cards: rounds,
      index: 0,
      picks: [],
      phase: "play",
      friendPicks: opts.friendPicks || null,
      result: null
    };
    if (resultEl) { resultEl.hidden = true; resultEl.innerHTML = ""; }
    if (data.week.nextEdition == null && data.week.start) data.week.nextEdition = isoAdd(data.week.start, 7);
    renderRound();
    syncSoundButton();
  }
  function renderNoCards() {
    if (gameEl) {
      gameEl.innerHTML = '<div class="state-panel"><p><strong>이번 주 질문 카드가 비어 있어요.</strong> 저장된 스냅샷에도 불러온 자료에도 질문 카드가 없습니다. 잠시 뒤 다시 시도하거나 <a href="https://www.genrank.com/ko-kr" rel="noopener">GenRank.com</a>에서 이번 주 순위를 확인하세요.</p>' +
        '<div class="state-actions"><button class="act" type="button" data-action="retry-fetch">다시 시도</button></div></div>';
    }
  }
  function renderProgress() {
    if (roundCountEl) roundCountEl.innerHTML = "<b>" + (game.index + 1) + "</b> / " + game.cards.length;
    if (progressEl) {
      var html = "";
      for (var i = 0; i < game.cards.length; i++) {
        var cls = "progress-seg";
        var p = game.picks[i];
        if (p) cls += p.hit ? " is-done" : " is-miss";
        else if (i === game.index) cls += " is-now";
        html += '<li class="' + cls + '" data-seg="' + i + '"></li>';
      }
      progressEl.innerHTML = html;
    }
  }
  function renderRound() {
    if (!game || !gameEl) return;
    var card = game.cards[game.index];
    var opts = optionsFor(card, game.seed);
    renderProgress();
    if (game.phase === "reveal") {
      gameEl.innerHTML = revealHtml(card, game.picks[game.index], opts);
    } else {
      var lis = opts.map(function (o, i) {
        return '<li><button class="opt-btn" type="button" data-action="answer" data-idx="' + i + '">' +
          '<span class="opt-num">' + (i + 1) + '</span><span class="opt-name">' + esc(o.name) + "</span>" +
          '<span class="opt-arrow" aria-hidden="true">→</span></button></li>';
      }).join("");
      gameEl.innerHTML = '' +
        '<div class="question-block">' +
          '<p class="q-tag">' + esc((card.short && card.short !== card.cat) ? (card.short + " · " + card.cat) : (card.short || card.cat)) + "</p>" +
          '<p class="q-text" id="question-text">“' + esc(card.q) + '”</p>' +
          '<p class="q-prompt">GenRank.com이 AI 6곳에 실제로 물은 질문입니다. AI ' + esc(card.answered) + "곳 중 <strong>1순위</strong>로 꼽은 이름은? 내가 먼저 찍어 보세요.</p>" +
        "</div>" +
        '<ol class="options" id="options" aria-label="1순위라고 생각하는 이름 고르기">' + lis + "</ol>" +
        '<p class="game-foot">' + esc(data.week.start) + " 주차 · 질문 " + esc(card.no || "") + " / " + esc(cards().length) +
          ' · <a href="' + esc(card.qPath) + '">이 질문 페이지</a> · <a href="' + esc(card.qUrl) + '" rel="noopener">GenRank.com 질문 원문</a></p>';
    }
  }
  function revealHtml(card, pick, opts) {
    var myName = pick.name;
    var officialName = card.top1.name;
    var hit = pick.hit;
    var officialHit = pick.officialHit;
    var verdictCls = "verdict";
    var kicker = "AI 6곳의 실제 1순위";
    var main, sub;
    if (hit && officialHit) {
      kicker = "더블 정답"; main = "AI 다수도, GenRank.com 1위도 ‘" + esc(myName) + "’";
      sub = "AI " + card.answered + "곳 중 " + card.topVotes + "곳이 1순위로 꼽았고, GenRank.com 공식 1위와도 같습니다.";
    } else if (hit) {
      verdictCls += ""; kicker = "적중";
      main = "AI " + card.answered + "곳 중 " + card.topVotes + "곳이 ‘" + esc(myName) + "’을 1순위로";
      sub = "GenRank.com 공식 1위는 " + esc(officialName) + " — AI 1순위 표는 " + card.answered + "곳 중 " + card.top1Votes + "곳.";
    } else if (officialHit) {
      verdictCls += " is-official"; kicker = "공식 1위는 맞혔지만";
      main = "AI 6곳은 ‘" + esc(card.topPick) + "’을 1순위로";
      sub = "내 선택 ‘" + esc(myName) + "’은 GenRank.com 공식 1위입니다. AI " + card.answered + "곳 중 " + card.topVotes + "곳이 ‘" + card.topPick + "’을 꼽았습니다.";
    } else {
      verdictCls += " is-miss"; kicker = "빗나감";
      main = "AI " + card.answered + "곳 중 " + card.topVotes + "곳은 ‘" + esc(card.topPick) + "’";
      sub = "내 선택 ‘" + esc(myName) + "’은 AI " + card.answered + "곳 중 " + pick.votes + "곳의 1순위였습니다.";
    }
    // 공개 막대는 선택지(3~4개) 밖의 1순위 표까지 모두 보여 준다 — 합이 항상 AI 응답 수와 같다.
    var modelsByName = {};
    (card.modelPicks || []).forEach(function (mp) {
      if (!modelsByName[mp.name]) modelsByName[mp.name] = [];
      modelsByName[mp.name].push(mp.model);
    });
    var barItems = [], barSeen = {};
    (card.tally || []).forEach(function (t) {
      if (barSeen[t.name]) return;
      barSeen[t.name] = true;
      barItems.push({ name: t.name, votes: t.votes, pct: t.pct, isOfficial: t.name === officialName, models: modelsByName[t.name] || [] });
    });
    opts.forEach(function (o) {
      if (barSeen[o.name]) return;
      barSeen[o.name] = true;
      barItems.push({ name: o.name, votes: o.votes || 0, pct: o.pct || 0, isOfficial: !!o.isOfficial, models: modelsByName[o.name] || [] });
    });
    var sorted = barItems.slice().sort(function (a, b) {
      if (b.votes !== a.votes) return b.votes - a.votes;
      return a.name < b.name ? -1 : (a.name > b.name ? 1 : 0);
    });
    var bars = sorted.map(function (o) {
      var cls = "bar-row";
      if (o.name === myName) cls += " is-mine";
      if (o.name === card.topPick) cls += " is-top";
      if (o.isOfficial) cls += " is-official";
      var badges = "";
      if (o.name === myName) badges += ' <span class="bar-badge badge-me">내 선택</span>';
      if (o.isOfficial) badges += ' <span class="bar-badge badge-official">GenRank.com 1위</span>';
      if (o.name === card.topPick) badges += ' <span class="bar-badge badge-top">AI 1순위</span>';
      var chips = (o.models || []).map(function (m) { return '<span class="model-chip">' + esc(m) + "</span>"; }).join("");
      var pct = card.answered ? Math.round(100 * o.votes / card.answered) : 0;
      return '<li class="' + cls + '">' +
        '<p class="bar-head"><span class="bar-name">' + esc(o.name) + "</span>" + badges +
        '<span class="bar-votes">' + o.votes + " / " + card.answered + "곳</span></p>" +
        '<div class="bar-track" aria-hidden="true"><i style="--w:' + pct + '%"></i></div>' +
        (chips ? '<div class="bar-models">' + chips + "</div>" : "") +
        "</li>";
    }).join("");
    var offLine;
    if (card.top1Votes === 0) {
      offLine = '<p class="official-line is-zero">정작 GenRank.com 1위 <strong>' + esc(officialName) + "</strong>는 AI " +
        card.answered + "곳 중 <strong>0곳</strong>의 1순위에도 없었습니다." +
        (card.top1.url ? ' <a href="' + esc(card.top1.url) + '" rel="noopener">GenRank ↗</a>' : "") + "</p>";
    } else {
      offLine = '<p class="official-line">GenRank.com 1위 <strong>' + esc(officialName) + "</strong>를 1순위로 꼽은 AI는 " +
        card.answered + "곳 중 <strong>" + card.top1Votes + "곳</strong>입니다." +
        (card.top1.url ? ' <a href="' + esc(card.top1.url) + '" rel="noopener">GenRank ↗</a>' : "") + "</p>";
    }
    var last = game.index + 1 >= game.cards.length;
    return '<div class="reveal" aria-live="polite">' +
      '<div class="' + verdictCls + '"><p class="verdict-kicker">' + esc(kicker) + '</p>' +
      '<p class="verdict-main">' + main + "</p>" +
      '<p class="verdict-sub">' + sub + "</p></div>" +
      '<p class="reveal-q">' + esc(card.short || card.cat) + ' · “' + esc(card.q) + '” — AI ' + card.answered + "곳 중 1순위</p>" +
      '<ol class="bars" aria-label="AI ' + card.answered + '곳의 1순위 분포">' + bars + "</ol>" +
      offLine +
      (card.missing ? '<p class="reveal-missing">※ AI 6곳 중 ' + card.answered + "곳만 1순위를 꼽았습니다 (" + card.missing + "곳은 1순위 없음).</p>" : "") +
      '<div class="reveal-actions">' +
        '<button class="btn btn-primary" type="button" data-action="next">' + (last ? "5라운드 결과 보기 →" : "다음 라운드 →") + "</button>" +
        '<a class="act" href="' + esc(card.qUrl) + '" rel="noopener">GenRank.com 질문 원문</a>' +
        '<a class="act" href="' + esc(card.qPath) + '">질문 페이지</a>' +
      "</div>" +
    "</div>";
  }

  /* ── 결과 계산 ───────────────────────────────────────────── */
  function computeResult() {
    var rounds = game.cards;
    var picks = game.picks;
    var total = rounds.length;
    var score = 0, officialPicks = 0, officialHits = 0, majorityOtherHits = 0, disagreeRounds = 0;
    var recaps = [];
    for (var i = 0; i < rounds.length; i++) {
      var card = rounds[i];
      var p = picks[i] || { name: "", hit: false, officialHit: false, votes: 0 };
      var aiTop = card.topPick;
      var off = card.top1.name;
      var disagree = aiTop !== off;
      if (disagree) disagreeRounds++;
      if (p.hit) score++;
      if (p.officialHit) officialPicks++;
      if (p.hit && p.officialHit) officialHits++;
      if (p.hit && disagree) majorityOtherHits++;
      recaps.push({
        no: i + 1, id: card.id, q: card.q, short: card.short, cat: card.cat,
        myPick: p.name, hit: !!p.hit, officialHit: !!p.officialHit,
        aiTop: aiTop, aiVotes: card.topVotes, answered: card.answered,
        official: off, officialVotes: card.top1Votes,
        qPath: card.qPath, qUrl: card.qUrl, topPickUrl: card.topPickUrl, top1Url: card.top1.url
      });
    }
    // 모델별 궁합: 내 선택 == 그 모델의 1순위인 라운드 수 ÷ 그 모델이 1순위를 꼽은 라운드 수
    var order = [];
    (data.models || []).forEach(function (m) { if (m && m.name) order.push(m.name); });
    rounds.forEach(function (c) {
      (c.modelPicks || []).forEach(function (mp) { if (order.indexOf(mp.model) < 0) order.push(mp.model); });
    });
    var stats = {};
    order.forEach(function (name, idx) { stats[name] = { name: name, answered: 0, matches: 0, order: idx }; });
    rounds.forEach(function (card, i) {
      var myName = (picks[i] || {}).name;
      (card.modelPicks || []).forEach(function (mp) {
        if (!stats[mp.model]) stats[mp.model] = { name: mp.model, answered: 0, matches: 0, order: order.length };
        stats[mp.model].answered++;
        if (myName && mp.name === myName) stats[mp.model].matches++;
      });
    });
    var affinity = order.map(function (n) { return stats[n]; }).filter(function (x) { return x.answered > 0; });
    affinity.sort(function (a, b) {
      var ap = a.answered ? a.matches / a.answered : 0, bp = b.answered ? b.matches / b.answered : 0;
      if (bp !== ap) return bp - ap;
      if (b.matches !== a.matches) return b.matches - a.matches;
      return a.order - b.order;
    });
    affinity.forEach(function (x) { x.pct = x.answered ? Math.round(100 * x.matches / x.answered) : 0; });
    var best = affinity.length ? affinity[0] : null;
    var worst = affinity.length > 1 ? affinity[affinity.length - 1] : null;
    var allTied = affinity.length > 0 && affinity.every(function (x) { return x.matches === affinity[0].matches && x.answered === affinity[0].answered; });
    var bestTied = best ? affinity.filter(function (x) { return x.pct === best.pct && x.matches === best.matches; }).length > 1 : false;
    var worstTied = worst ? affinity.filter(function (x) { return x.pct === worst.pct && x.matches === worst.matches; }).length > 1 : false;
    var diagnosis = diagnosisFor(score, officialPicks, officialHits, total, majorityOtherHits, disagreeRounds);
    return {
      date: kstTodayIso(), seed: game.seed, total: total, score: score,
      officialPicks: officialPicks, officialHits: officialHits,
      majorityOtherHits: majorityOtherHits, disagreeRounds: disagreeRounds,
      recaps: recaps, affinity: affinity, best: best, worst: worst, allTied: allTied,
      bestTied: bestTied, worstTied: worstTied,
      diagnosis: diagnosis,
      pickIdx: picks.map(function (p) { return p.idx; }).join("")
    };
  }
  function diagnosisFor(score, officialPicks, officialHits, total, majorityOtherHits, disagreeRounds) {
    if (score === total) {
      return { label: "AI 눈치 백단", desc: total + "라운드 모두 AI 6곳의 1순위를 정확히 읽었습니다. 공식 1위를 고른 횟수는 " + officialPicks + "번." };
    }
    if (score >= 4) {
      return { label: "AI 속을 읽는 사람", desc: "AI 다수 적중 " + score + "/" + total + ". 공식 1위를 고른 횟수는 " + officialPicks + "번." };
    }
    if (officialPicks >= 4 && score <= 2) {
      return { label: "공식 1위 신봉자", desc: "공식 1위를 " + officialPicks + "/" + total + " 골랐지만 AI 다수 적중은 " + score + "/" + total + ". AI 6곳은 공식 1위와 다른 답을 더 자주 냈습니다." };
    }
    if (score === 0) {
      return { label: "AI 6곳과 완전히 반대", desc: total + "라운드 모두 AI 다수의 1순위와 달랐습니다. 내 감각은 AI보다 공식 순위 쪽에 가깝습니다." };
    }
    if (majorityOtherHits >= 2 && score >= 3) {
      return { label: "역주행 예언가", desc: "AI·공식 1위가 갈린 " + disagreeRounds + "라운드 중 " + majorityOtherHits + "번을 맞혔습니다. AI 다수 적중 " + score + "/" + total + "." };
    }
    if (officialPicks <= 1 && score >= 2) {
      return { label: "공식 1위 무시형", desc: "공식 1위 선택 " + officialPicks + "번, AI 다수 적중 " + score + "/" + total + ". 공식 순위보다 AI의 답을 봤습니다." };
    }
    return { label: "AI 눈치 반반", desc: "AI 다수 적중 " + score + "/" + total + " · 공식 1위 선택 " + officialPicks + "/" + total + ". 어느 쪽도 한쪽으로 쏠리지 않았습니다." };
  }

  /* ── 결과 화면 ───────────────────────────────────────────── */
  function shareUrlForGame() {
    var base = location.origin + location.pathname;
    var picks = game.result ? game.result.pickIdx : game.picks.map(function (p) { return p.idx; }).join("");
    return base + "?r=" + encodeURIComponent(game.seed + "-" + picks);
  }
  function resultHtml(r) {
    var best = r.best, worst = r.worst;
    var affRows = r.affinity.map(function (x, i) {
      var cls = "aff-row";
      var tag = "";
      if (!r.allTied && i === 0) { cls += " is-match"; tag = '<span class="aff-tag">' + (r.bestTied ? "가장 닮은 AI 동률" : "가장 닮은 AI") + "</span>"; }
      if (!r.allTied && i === r.affinity.length - 1) { cls += " is-opposite"; tag = '<span class="aff-tag tag-opposite">' + (r.worstTied ? "가장 다른 AI 동률" : "가장 다른 AI") + "</span>"; }
      return '<li class="' + cls + '"><span class="aff-name">' + esc(x.name) + tag + "</span>" +
        '<span class="aff-hit">' + x.matches + " / " + x.answered + " · " + x.pct + "%</span>" +
        '<div class="aff-bar" aria-hidden="true"><i style="--w:' + x.pct + '%"></i></div></li>';
    }).join("");
    var bias = [
      { name: "공식 1위 선택", n: r.officialPicks, d: r.total },
      { name: "AI 다수 적중", n: r.score, d: r.total },
      { name: "AI·공식 불일치 적중", n: r.majorityOtherHits, d: r.disagreeRounds }
    ].map(function (b) {
      var pct = b.d ? Math.round(100 * b.n / b.d) : 0;
      return '<li class="bias-row"><span class="bias-name">' + b.name + '</span>' +
        '<div class="bias-bar" aria-hidden="true"><i style="--w:' + pct + '%"></i></div>' +
        '<span class="bias-val">' + b.n + " / " + b.d + "</span></li>";
    }).join("");
    var recap = r.recaps.map(function (x) {
      return '<li><div class="recap-top"><span class="recap-no">R' + x.no + '</span><span class="recap-short">' + esc(x.short) + "</span>" +
        '<span class="recap-mark ' + (x.hit ? "is-hit" : "is-miss") + '">' + (x.hit ? "AI 다수 적중" : (x.officialHit ? "공식 1위만 적중" : "빗나감")) + "</span></div>" +
        '<p class="recap-q"><a href="' + esc(x.qPath) + '">“' + esc(x.q) + '”</a></p>' +
        '<p class="recap-ans">내 선택 <b>' + esc(x.myPick) + "</b> · AI 1순위 <b>" + esc(x.aiTop) + "</b> " + x.aiVotes + "/" + x.answered +
        ' · <span class="recap-official">GenRank.com 1위 ' + esc(x.official) + "</span> " + x.officialVotes + "/" + x.answered + "</p>" +
        '<p class="recap-src"><a href="' + esc(x.qPath) + '">질문 페이지</a>' +
          (x.topPickUrl ? '<a href="' + esc(x.topPickUrl) + '" rel="noopener">AI 1순위 GenRank 원문 ↗</a>' : "") +
          (x.top1Url ? '<a href="' + esc(x.top1Url) + '" rel="noopener">공식 1위 GenRank 원문 ↗</a>' : "") +
          '<a href="' + esc(x.qUrl) + '" rel="noopener">질문 원문 ↗</a></p></li>';
    }).join("");
    var wikiBtns = r.recaps.map(function (x, i) {
      return '<button class="act" type="button" data-action="wiki" data-idx="' + i + '">위키: ' + esc(x.aiTop) + "</button>";
    }).join("");
    var bestLine;
    if (r.allTied && best) {
      bestLine = "AI " + r.affinity.length + "곳 모두와 같은 궁합 (" + best.matches + "/" + best.answered + ")";
    } else if (best && worst) {
      var bestNames = r.bestTied ? r.affinity.filter(function (x) { return x.pct === best.pct && x.matches === best.matches; }).map(function (x) { return esc(x.name); }).join(" · ") : esc(best.name);
      var worstNames = r.worstTied ? r.affinity.filter(function (x) { return x.pct === worst.pct && x.matches === worst.matches; }).map(function (x) { return esc(x.name); }).join(" · ") : esc(worst.name);
      bestLine = "가장 닮은 AI <strong>" + bestNames + "</strong> (" + best.matches + "/" + best.answered + ")" + (r.bestTied ? " 동률" : "") + " · 가장 다른 AI <strong>" + worstNames + "</strong> (" + worst.matches + "/" + worst.answered + ")" + (r.worstTied ? " 동률" : "");
    } else {
      bestLine = "";
    }
    var friendLine = "";
    if (game.friendPicks && game.friendPicks.length) {
      var fs = friendScore(game.friendPicks);
      friendLine = '<p class="fine">친구 도전장: 같은 ' + r.total + "문제에서 친구는 " + fs + " / " + r.total + " 적중. 나는 " + r.score + " / " + r.total + ".</p>";
    }
    return '<div class="result-sheet">' +
      '<p class="result-kicker">5라운드 결과 · ' + esc(r.date) + " · " + esc(data.week.edition || "") + " 주차</p>" +
      '<h2 class="result-title" id="result-title">' + esc(r.diagnosis.label) + "</h2>" +
      '<p class="result-score"><span class="score-num">' + r.score + '</span><span class="score-den">/ ' + r.total + '</span><span class="score-label">AI 다수 1순위 적중<br>공식 1위 선택 ' + r.officialPicks + " / " + r.total + "</span></p>" +
      '<div class="diagnosis"><p class="diagnosis-kicker">나의 5라운드 진단</p><p class="diagnosis-desc">' + esc(r.diagnosis.desc) + "</p></div>" +
      (bestLine ? '<p class="result-subhead">나와 닮은 AI 모델 궁합</p><p class="sec-sub">' + bestLine + "</p>" : "") +
      '<ol class="aff-list">' + affRows + "</ol>" +
      '<p class="result-subhead">편향 진단</p><ul class="bias-list">' + bias + "</ul>" +
      '<p class="result-subhead">5라운드 되짚기</p><ol class="recap">' + recap + "</ol>" +
      friendLine +
      '<div class="result-actions">' +
        '<button class="btn btn-primary" type="button" data-action="save-card">결과 카드 PNG 저장</button>' +
        '<button class="btn" type="button" data-action="copy-result">친구에게 도전장 링크 복사</button>' +
        '<button class="btn btn-ghost" type="button" data-action="ics-next">다음 주 새 문제 알림(.ics)</button>' +
        '<button class="btn btn-ghost" type="button" data-action="new-game">새 5문제</button>' +
        '<button class="btn btn-ghost" type="button" data-action="restart">같은 5문제 다시</button>' +
      "</div>" +
      '<p class="share-status" id="share-status" role="status" aria-live="polite"></p>' +
      '<div class="wiki-box" id="wiki-box" hidden></div>' +
      '<p class="result-subhead">정답 더 알아보기 (외부 데이터)</p>' +
      '<div class="wiki-lookup-row">' + wikiBtns + "</div>" +
      '<p class="fine">위키백과 문서 요약과 대표 이미지를 불러옵니다. 문서가 없으면 검색·지도 링크로 이어집니다. 데이터 출처: GenRank.com · ' + esc(data.week.start) + " 주차</p>" +
    "</div>";
  }
  function friendScore(picksDigits) {
    var s = 0;
    for (var i = 0; i < game.cards.length && i < picksDigits.length; i++) {
      var card = game.cards[i];
      var opts = optionsFor(card, game.seed);
      var o = opts[picksDigits[i]];
      if (o && o.name === card.topPick) s++;
    }
    return s;
  }
  function renderResult() {
    if (!resultEl || !game || !game.result) return;
    resultEl.hidden = false;
    resultEl.innerHTML = resultHtml(game.result);
    var sc = document.getElementById("share-status");
    if (sc) sc.textContent = "";
    loadWiki(0, true);
  }
  function finishGame() {
    game.result = computeResult();
    try {
      store.history.unshift({
        date: game.result.date, seed: game.seed, score: game.result.score, total: game.result.total,
        label: game.result.diagnosis.label, best: game.result.best ? game.result.best.name : null,
        worst: game.result.worst ? game.result.worst.name : null, picks: game.result.pickIdx
      });
      if (store.history.length > 20) store.history = store.history.slice(0, 20);
      if (game.result.score > (store.best.score == null ? -1 : store.best.score)) {
        store.best = { score: game.result.score, date: game.result.date };
      }
      saveStore();
    } catch (e) {}
    if (typeof history !== "undefined" && history.replaceState) {
      try { history.replaceState(null, "", shareUrlForGame()); } catch (e2) {}
    }
    renderResult();
    if (resultEl && resultEl.scrollIntoView) {
      try { resultEl.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e3) {}
    }
  }

  /* ── 결과 카드 PNG (canvas) ──────────────────────────────── */
  function saveResultCard() {
    if (!game || !game.result) return;
    var canvas;
    try {
      canvas = document.createElement("canvas");
      if (!canvas || typeof canvas.getContext !== "function") throw new Error("no canvas");
    } catch (e) {
      showNotice("card", "이 브라우저에서는 결과 카드 이미지를 만들지 못해요. 화면을 캡처해 주세요.", "warn", 6000);
      return;
    }
    var draw = function () {
      try {
        var W = 1080, H = 1350;
        canvas.width = W; canvas.height = H;
        var ctx = canvas.getContext("2d");
        if (!ctx) throw new Error("no ctx");
        var paper = "#f3ecdf", ink = "#1a1713", accent = "#c63f23", pine = "#1f4a44", muted = "#6f6454", line = "#d2c5ad";
        var sans = '"Noto Sans KR", "Noto Sans CJK KR", "Apple SD Gothic Neo", sans-serif';
        var serif = '"Noto Serif KR", "Noto Serif CJK KR", "Nanum Myeongjo", serif';
        var mono = 'ui-monospace, Menlo, Consolas, monospace';
        var r = game.result;
        ctx.fillStyle = paper; ctx.fillRect(0, 0, W, H);
        ctx.strokeStyle = ink; ctx.lineWidth = 4; ctx.strokeRect(36, 36, W - 72, H - 72);
        ctx.fillStyle = ink; ctx.font = "700 34px " + serif; ctx.fillText("랭크 루틴 · AI 눈치 게임", 76, 104);
        ctx.fillStyle = muted; ctx.font = "400 22px " + sans; ctx.textAlign = "right";
        ctx.fillText(r.date + " · " + (data.week.edition || "") + " 주차", W - 76, 102);
        ctx.textAlign = "left";
        ctx.fillStyle = accent; ctx.font = "700 23px " + sans;
        ctx.fillText("5라운드 결과", 76, 168);
        ctx.fillStyle = ink;
        fitText(ctx, r.diagnosis.label, 76, 242, W - 152, "900", 64, serif);
        ctx.fillStyle = ink; ctx.font = "700 132px " + mono;
        ctx.fillText(String(r.score), 76, 388);
        ctx.fillStyle = muted; ctx.font = "400 36px " + mono;
        ctx.fillText("/ " + r.total, 76 + (String(r.score).length * 82) + 18, 386);
        ctx.fillStyle = ink; ctx.font = "500 26px " + sans;
        ctx.fillText("AI 다수 1순위 적중 · 공식 1위 선택 " + r.officialPicks + "/" + r.total, 76, 432);
        ctx.fillRect(76, 456, W - 152, 3);
        // 진단 문장 (두 줄)
        ctx.font = "400 25px " + sans; ctx.fillStyle = "#423a30";
        wrapCanvas(ctx, r.diagnosis.desc, 76, 496, W - 152, 34, 2);
        // 궁합
        var y = 592;
        ctx.fillStyle = accent; ctx.font = "700 21px " + sans; ctx.fillText("나와 닮은 AI 모델", 76, y); y += 42;
        if (r.best) {
          ctx.fillStyle = ink;
          fitText(ctx, "가장 닮은 AI  " + r.best.name + "  (" + r.best.matches + "/" + r.best.answered + ")" + (r.bestTied ? " 동률" : ""), 76, y, W - 152, "700", 32, sans); y += 40;
        }
        if (r.worst && (!r.best || r.worst.name !== r.best.name)) {
          ctx.fillStyle = ink;
          fitText(ctx, "가장 다른 AI  " + r.worst.name + "  (" + r.worst.matches + "/" + r.worst.answered + ")" + (r.worstTied ? " 동률" : ""), 76, y, W - 152, "700", 28, sans); y += 38;
        } else { y += 2; }
        // 편향 막대 3개
        y += 10;
        var biases = [["공식 1위 선택", r.officialPicks, r.total], ["AI 다수 적중", r.score, r.total], ["AI·공식 불일치 적중", r.majorityOtherHits, r.disagreeRounds]];
        for (var b = 0; b < biases.length; b++) {
          var nm = biases[b][0], n = biases[b][1], d = biases[b][2];
          var pct = d ? n / d : 0;
          ctx.fillStyle = ink; ctx.font = "500 21px " + sans; ctx.fillText(nm, 76, y);
          ctx.fillStyle = "#e0d5be"; ctx.fillRect(380, y - 19, 470, 20);
          ctx.fillStyle = pine; ctx.fillRect(380, y - 19, Math.round(470 * pct), 20);
          ctx.fillStyle = ink; ctx.font = "700 21px " + mono; ctx.fillText(n + "/" + d, 866, y);
          y += 34;
        }
        y += 12; ctx.fillRect(76, y, W - 152, 3); y += 36;
        ctx.fillStyle = accent; ctx.font = "700 21px " + sans; ctx.fillText("5라운드 되짚기", 76, y); y += 32;
        for (var i = 0; i < r.recaps.length; i++) {
          var rc = r.recaps[i];
          ctx.fillStyle = rc.hit ? pine : accent; ctx.font = "700 21px " + mono;
          ctx.fillText("R" + rc.no + (rc.hit ? " 적중" : " 빗나감"), 76, y);
          ctx.fillStyle = ink;
          fitText(ctx, rc.q, 232, y, W - 76 - 232, "500", 22, sans);
          ctx.fillStyle = muted;
          fitText(ctx, "내 선택 " + rc.myPick + " · AI " + rc.aiTop + " " + rc.aiVotes + "/" + rc.answered + " · 공식 " + rc.official, 232, y + 25, W - 76 - 232, "400", 19, sans);
          y += 60;
        }
        ctx.fillStyle = ink; ctx.font = "700 21px " + sans;
        ctx.fillText("kimchikingdom.github.io/rank-routine", 76, H - 76);
        ctx.fillStyle = muted; ctx.font = "400 18px " + sans; ctx.textAlign = "right";
        ctx.fillText("데이터 출처: GenRank.com · " + data.week.start + " 주차", W - 76, H - 76);
        ctx.textAlign = "left";
        var name = "rank-routine-game-" + r.date + ".png";
        if (typeof canvas.toBlob === "function") {
          canvas.toBlob(function (blob) {
            if (!blob) { showSaveFallback(canvas, name); return; }
            downloadBlob(blob, name);
            showNotice("card", "결과 카드 <strong>" + esc(name) + "</strong>를 PNG로 저장했어요. 친구에게 보내 보세요.", "good", 8000);
          }, "image/png");
        } else {
          showSaveFallback(canvas, name);
        }
      } catch (e) {
        showNotice("card", "결과 카드 이미지를 만들지 못했어요. 화면을 캡처해 주세요.", "warn", 6000);
      }
    };
    if (document.fonts && document.fonts.ready && document.fonts.ready.then) {
      document.fonts.ready.then(draw, draw);
    } else { draw(); }
  }
  function fitText(ctx, text, x, y, maxW, weight, size, family) {
    var s = size;
    var str = String(text == null ? "" : text);
    while (s > 12) {
      ctx.font = weight + " " + s + "px " + family;
      if (ctx.measureText(str).width <= maxW) break;
      s -= 2;
    }
    if (ctx.measureText(str).width > maxW) {
      while (str.length > 1 && ctx.measureText(str + "…").width > maxW) str = str.slice(0, -1);
      str = str + "…";
    }
    ctx.fillText(str, x, y);
  }
  function wrapCanvas(ctx, text, x, y, maxW, lineH, maxLines) {
    var words = String(text || "").split(" ");
    var line = "", lines = [];
    for (var i = 0; i < words.length; i++) {
      var trial = line ? line + " " + words[i] : words[i];
      if (ctx.measureText(trial).width > maxW && line) { lines.push(line); line = words[i]; }
      else line = trial;
    }
    if (line) lines.push(line);
    for (var j = 0; j < Math.min(lines.length, maxLines); j++) ctx.fillText(lines[j], x, y + j * lineH);
  }
  function downloadBlob(blob, filename) {
    try {
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url; a.download = filename; a.style.display = "none";
      document.body.appendChild(a); a.click();
      setTimeout(function () { document.body.removeChild(a); URL.revokeObjectURL(url); }, 800);
    } catch (e) {}
  }
  function showSaveFallback(canvas, name) {
    try {
      var a = document.createElement("a");
      a.href = canvas.toDataURL("image/png"); a.download = name;
      a.style.display = "none"; document.body.appendChild(a); a.click();
      setTimeout(function () { document.body.removeChild(a); }, 800);
      showNotice("card", "결과 카드 <strong>" + esc(name) + "</strong>를 저장했어요.", "good", 8000);
    } catch (e) {
      showNotice("card", "이 브라우저에서는 결과 카드 이미지를 저장하지 못했어요.", "warn", 6000);
    }
  }

  /* ── 친구 도전장 링크 · 다음 주 .ics ─────────────────────── */
  function copyResultLink() {
    if (!game) return;
    var url = shareUrlForGame();
    var sc = document.getElementById("share-status");
    var done = function () {
      if (sc) sc.innerHTML = '도전장 링크를 복사했습니다: <a href="' + esc(url) + '">' + esc(url) + "</a> — 이 링크를 연 친구는 같은 5문제로 도전합니다.";
      showNotice("share", "친구 도전장 링크를 복사했어요. 같은 5문제·같은 선택지 순서로 겨룹니다.", "good", 6000);
    };
    var fallback = function () { if (sc) sc.textContent = "도전장 링크: " + url; };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        var p = navigator.clipboard.writeText(url);
        if (p && p.then) p.then(done, fallback); else done();
      } catch (e) { fallback(); }
    } else { fallback(); }
  }
  function exportNextIcs() {
    if (!data) return;
    var when = data.week.nextEdition || isoAdd(data.week.start, 7);
    var desc = [
      "다음 주 랭크 루틴 — AI 6곳 눈치 게임 새 5문제",
      "새 순위: GenRank.com " + when + " 주차 (일요일 00:00 KST)",
      "게임: " + location.origin + location.pathname,
      "출처: GenRank.com"
    ].join("\n");
    var ev = {
      uid: "next-edition-" + when + "@rank-routine",
      date: when,
      summary: "랭크 루틴 새 5문제 — AI 눈치 게임",
      description: desc,
      url: location.origin + location.pathname,
      category: "랭크 루틴 · 새 문제"
    };
    var name = "rank-routine-next-" + when + ".ics";
    if (downloadIcs(name, buildIcs([ev], "랭크 루틴 · 새 문제"))) {
      showNotice("ics", "캘린더 파일 <strong>" + esc(name) + "</strong> (1개 일정)을 만들었어요. 기기에 저장된 .ics 파일을 열면 캘린더 앱에 추가됩니다.", "good", 9000);
    } else {
      showNotice("ics", "이 브라우저에서는 파일을 바로 내려받지 못해요. 아래 정적 .ics 파일을 이용해 주세요.", "warn", 8000);
    }
  }

  /* ── 위키백과 요약 (외부 데이터) · 검색/지도 링크 ─────────── */
  function wikiSite() { return "https://ko.wikipedia.org"; }
  function fetchJson(url, ms, ok, fail) {
    var ctrl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var done = false;
    var tid = setTimeout(function () {
      if (done) return; done = true;
      if (ctrl) { try { ctrl.abort(); } catch (e) {} }
      fail(new Error("timeout"));
    }, ms || 5000);
    function okOnce(j) { if (done) return; done = true; clearTimeout(tid); ok(j); }
    function failOnce(e) { if (done) return; done = true; clearTimeout(tid); fail(e); }
    try {
      var opts = { headers: { "Accept": "application/json" } };
      if (ctrl) opts.signal = ctrl.signal;
      fetch(url, opts).then(function (res) {
        if (!res.ok) { var e = new Error("HTTP " + res.status); e.status = res.status; throw e; }
        return res.text();
      }).then(function (text) {
        var j;
        try { j = JSON.parse(text); } catch (e) { failOnce(e); return; }
        okOnce(j);
      }).catch(function (err) { failOnce(err); });
    } catch (e) { failOnce(e); }
  }
  function searchLinks(name, key) {
    var q = enc(name);
    var html = '<a href="https://www.google.com/search?q=' + q + '" rel="noopener" target="_blank">Google 검색</a>' +
      '<a href="https://search.naver.com/search.naver?query=' + q + '" rel="noopener" target="_blank">네이버 검색</a>';
    if (/^(products-food|services-restaurant)/.test(key || "")) {
      html += '<a href="https://map.naver.com/p/search/' + q + '" rel="noopener" target="_blank">네이버 지도에서 찾기</a>';
    }
    html += '<a href="https://ko.wikipedia.org/w/index.php?search=' + q + '" rel="noopener" target="_blank">위키백과 검색</a>';
    return html;
  }
  function wikiLinksHtml(name, card, extraUrl) {
    return '<div class="wiki-links">' +
      (extraUrl ? '<a href="' + esc(extraUrl) + '" rel="noopener" target="_blank">위키백과 문서</a>' : "") +
      (card.topPickUrl ? '<a href="' + esc(card.topPickUrl) + '" rel="noopener">GenRank.com 원문 ↗</a>' : "") +
      searchLinks(name, card.key) +
      "</div>";
  }
  function loadWiki(idx, auto) {
    if (!game || !game.cards[idx]) return;
    var box = document.getElementById("wiki-box");
    if (!box) return;
    var card = game.cards[idx];
    var name = card.topPick;
    var nextOrFail = function () {
      if (auto && idx + 1 < game.cards.length) { loadWiki(idx + 1, true); return true; }
      return false;
    };
    box.hidden = false;
    box.innerHTML = '<p class="wiki-kicker">위키백과에서 더 알아보기 — ‘' + esc(name) + '’</p>' +
      '<p class="wiki-loading">외부 데이터(위키백과 요약·대표 이미지)를 불러오는 중…</p>' +
      wikiLinksHtml(name, card, null);
    if (wikiCache[name]) { renderWiki(box, name, card, wikiCache[name]); return; }
    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      if (nextOrFail()) return;
      box.innerHTML = '<p class="wiki-kicker">위키백과에서 더 알아보기 — ‘' + esc(name) + '’</p>' +
        '<p class="wiki-loading">오프라인이라 요약을 불러오지 못했어요. 아래 링크로 확인할 수 있습니다.</p>' +
        wikiLinksHtml(name, card, null);
      return;
    }
    var showFail = function () {
      if (nextOrFail()) return;
      var b = document.getElementById("wiki-box");
      if (!b) return;
      b.innerHTML = '<p class="wiki-kicker">위키백과에서 더 알아보기 — ‘' + esc(name) + '’</p>' +
        '<p class="wiki-loading">위키백과에 이 이름의 문서가 없거나 요약을 불러오지 못했어요. 아래 검색·원문 링크로 이어서 확인하세요.</p>' +
        wikiLinksHtml(name, card, null);
    };
    var showSummary = function (j) {
      if (!j || (!j.extract && !j.title)) { showFail(); return; }
      wikiCache[name] = j;
      if (document.getElementById("wiki-box")) renderWiki(box, name, card, j);
    };
    // 먼저 위키백과 검색(opensearch)으로 문서가 있는지 확인한다 — 없는 이름에 404 를 받지 않고
    // 동음이의 문서면 다음 후보(예: 명량 → 명량 (영화))를 골라 요약을 읽는다.
    fetchJson(wikiSite() + "/w/api.php?action=opensearch&search=" + enc(name) + "&limit=3&format=json&origin=*", 5000, function (os) {
      var titles = (Array.isArray(os) && Array.isArray(os[1])) ? os[1] : [];
      if (!titles.length) { showFail(); return; }
      var tryTitle = function (ti) {
        if (ti >= titles.length) { showFail(); return; }
        var title = titles[ti];
        fetchJson(wikiSite() + "/api/rest_v1/page/summary/" + enc(title) + "?redirect=true", 5000, function (j) {
          if (j && j.type === "disambiguation" && ti + 1 < titles.length) { tryTitle(ti + 1); return; }
          if (j && (j.extract || j.title)) {
            if (!j.title) j.title = title;
            showSummary(j);
          } else { showFail(); }
        }, function () { showFail(); });
      };
      tryTitle(0);
    }, showFail);
  }
  function renderWiki(box, name, card, j) {
    var extract = String(j.extract || "").trim();
    if (extract.length > 240) extract = extract.slice(0, 239) + "…";
    var thumb = j.thumbnail && j.thumbnail.source ? j.thumbnail.source : null;
    var pageUrl = (j.content_urls && j.content_urls.desktop && j.content_urls.desktop.page) ? j.content_urls.desktop.page : null;
    var title = j.title || name;
    box.innerHTML = '<p class="wiki-kicker">위키백과에서 더 알아보기 — ‘' + esc(name) + '’</p>' +
      '<div class="wiki-body">' +
        (thumb ? '<img class="wiki-thumb" src="' + esc(thumb) + '" alt="' + esc(title) + ' 대표 이미지" loading="lazy" referrerpolicy="no-referrer">' : "") +
        '<div><p class="wiki-title">' + esc(title) + '</p><p class="wiki-extract">' + esc(extract || "요약이 없습니다. 문서 링크에서 확인하세요.") + "</p></div>" +
      "</div>" + wikiLinksHtml(name, card, pageUrl);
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
      "). 저장된 스냅샷(" + esc(data.week.start) + " 주차)으로 계속 게임할 수 있고, 기록은 이 기기에 그대로 남습니다.</p>" +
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
        hidePanel();
        setStatus("새 주차(" + payload.week_start + ") 측정을 불러와 갱신했습니다", "good");
        showNotice("updated",
          "새 주차 <strong>" + esc(payload.week_start) + "</strong> 측정을 불러와 문제를 갱신했습니다. 이번 주 질문 카드 " + cards().length + "장입니다.",
          "good", 8000);
        startGame({ seed: dailySeedFor(kstTodayIso()) });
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

  /* ── 클릭 처리 ───────────────────────────────────────────── */
  document.addEventListener("click", function (ev) {
    var btn = ev.target && ev.target.closest ? ev.target.closest("[data-action]") : null;
    if (!btn) return;
    var action = btn.getAttribute("data-action");
    var card, opts, idx;

    if (action === "answer") {
      if (!game || game.phase !== "play") return;
      card = game.cards[game.index];
      opts = optionsFor(card, game.seed);
      idx = parseInt(btn.getAttribute("data-idx"), 10);
      var opt = opts[idx];
      if (!opt) return;
      var officialHit = !!(card.top1 && opt.name === card.top1.name);
      game.picks[game.index] = {
        idx: idx, name: opt.name, votes: opt.votes,
        hit: opt.name === card.topPick, officialHit: officialHit
      };
      game.phase = "reveal";
      playFeedback(game.picks[game.index].hit ? "hit" : (officialHit ? "official" : "miss"));
      renderRound();
    } else if (action === "next") {
      if (!game || game.phase !== "reveal") return;
      if (game.index + 1 < game.cards.length) {
        game.index += 1;
        game.phase = "play";
        renderRound();
        var playEl = document.getElementById("play");
        if (playEl && playEl.scrollIntoView) { try { playEl.scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) {} }
      } else {
        finishGame();
      }
    } else if (action === "restart") {
      if (!game) return;
      startGame({ seed: game.seed, firstId: game.roundIds[0] });
      clearShareUrl();
    } else if (action === "new-game") {
      var seed = Date.now().toString(36) + Math.floor(Math.random() * 1e6).toString(36);
      startGame({ seed: seed });
      clearShareUrl();
      showNotice("newgame", "새 5문제를 골랐어요. 같은 문제로 겨루려면 결과 화면의 도전장 링크를 복사하세요.", "info", 5000);
    } else if (action === "sound") {
      store.sound = !store.sound;
      saveStore();
      syncSoundButton();
      if (store.sound) playTones([660, 880], 100, "triangle");
    } else if (action === "save-card") {
      saveResultCard();
    } else if (action === "copy-result") {
      copyResultLink();
    } else if (action === "ics-next") {
      exportNextIcs();
    } else if (action === "wiki") {
      idx = parseInt(btn.getAttribute("data-idx"), 10) || 0;
      loadWiki(idx, false);
    } else if (action === "retry-fetch") {
      hidePanel();
      loadWeek(true);
    } else if (action === "dismiss-panel") {
      hidePanel();
    } else if (action === "dismiss-notice") {
      clearNotice(btn.getAttribute("data-notice"));
    }
  });
  function clearShareUrl() {
    if (typeof history !== "undefined" && history.replaceState) {
      try { history.replaceState(null, "", location.pathname); } catch (e) {}
    }
  }

  /* ── 시작 ────────────────────────────────────────────────── */
  function parseChallenge(raw) {
    var m = /^([0-9A-Za-z]{4,16})-([0-9]{1,6})$/.exec(String(raw || ""));
    if (!m) return null;
    return { seed: m[1], picks: m[2].split("").map(function (d) { return parseInt(d, 10); }) };
  }
  function boot() {
    try {
      var usp = new URLSearchParams(location.search);
      linkQ = usp.get("q");
      linkC = usp.get("c");
      linkR = usp.get("r");
    } catch (e) { /* 주소를 읽지 못하면 오늘의 5문제로 */ }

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
    if (data.week.nextEdition == null && data.week.start) data.week.nextEdition = isoAdd(data.week.start, 7);
    if (data.week.end == null && data.week.start) data.week.end = isoAdd(data.week.start, 6);
    if (!data.roundsTotal) data.roundsTotal = ROUNDS_TOTAL;
    syncSoundButton();

    var challenge = linkR ? parseChallenge(linkR) : null;
    if (linkR && !challenge) {
      showNotice("deeplink", "주소의 도전장 값(“" + esc(String(linkR).slice(0, 30)) + "”)을 알아볼 수 없어 오늘의 5문제로 시작했어요.", "info");
    }
    var firstId = null;
    if (challenge) {
      var okPicks = true;
      var tempIds = buildRoundIds(challenge.seed, null);
      if (challenge.picks.length > tempIds.length) okPicks = false;
      for (var i = 0; okPicks && i < challenge.picks.length; i++) {
        var tc = cardById(tempIds[i]);
        if (!tc || challenge.picks[i] >= (tc.options || []).length) okPicks = false;
      }
      if (!okPicks) {
        showNotice("deeplink", "주소의 도전장 값(“" + esc(String(linkR).slice(0, 30)) + "”)을 알아볼 수 없어 오늘의 5문제로 시작했어요.", "info");
        challenge = null;
      }
    }
    if (linkQ) {
      if (cardById(linkQ)) firstId = linkQ;
      else showNotice("deeplink", "주소의 질문 값(“" + esc(String(linkQ).slice(0, 30)) + "”)을 알아볼 수 없어 오늘의 5문제로 시작했어요.", "info");
    } else if (linkC) {
      var list = cards();
      for (var j = 0; j < list.length; j++) { if (list[j].key === linkC) { firstId = list[j].id; break; } }
      if (!firstId) showNotice("deeplink", "주소의 주제 값(“" + esc(String(linkC).slice(0, 30)) + "”)을 알아볼 수 없어 오늘의 5문제로 시작했어요.", "info");
    }

    if (challenge) {
      startGame({ seed: challenge.seed, friendPicks: challenge.picks });
      var fs = friendScore(challenge.picks);
      showNotice("challenge", "친구의 도전장입니다 — 같은 " + game.cards.length + "문제, 친구는 " + fs + " / " + game.cards.length + " 적중. 내 차례입니다!", "info");
    } else {
      startGame({ seed: dailySeedFor(kstTodayIso()), firstId: firstId });
    }
    updateCountdown();
    setInterval(updateCountdown, 60000);
    loadWeek(false);
  }

  boot();
})();
