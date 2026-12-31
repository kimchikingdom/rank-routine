/* 랭크 루틴 — 브라우저에서 오늘 날짜·슬롯·바꾸기·도장·캘린더(.ics)·기록을 덧붙인다.
   순위와 근거는 첫 HTML(정적 생성)에 이미 들어 있고, 개인 기록은 localStorage에만 남는다.
   데이터·주소·오프라인 문제는 안내 배너로 알리고, 화면은 깨지지 않는다. */
(function () {
  "use strict";

  var KEY = "rank-routine:v1";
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
      "인터넷에 연결되어 있지 않아요. 화면의 순위는 저장된 스냅샷이고, 도장·슬롯 기록은 이 기기에만 저장됩니다. 연결되면 그대로 이어집니다.",
      "offline");
  }
  window.addEventListener("offline", showOfflineNotice);
  window.addEventListener("online", function () {
    clearNotice("offline");
    showNotice("online", "다시 연결되었습니다.", "info", 3500);
  });
  if (typeof navigator !== "undefined" && navigator.onLine === false) showOfflineNotice();

  /* ── 상태 ────────────────────────────────────────────────── */
  function loadState() {
    var s = null;
    try { s = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { s = null; }
    if (!s || typeof s !== "object") s = {};
    if (!Array.isArray(s.slots)) s.slots = null;
    if (!s.swaps || typeof s.swaps !== "object") s.swaps = {};
    if (!s.checks || typeof s.checks !== "object") s.checks = {};
    return s;
  }

  function saveState(state) {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* 저장소가 막혀도 화면은 그대로 */ }
  }

  function kstParts() {
    var t = new Date(Date.now() + 9 * 3600 * 1000);
    return { y: t.getUTCFullYear(), m: t.getUTCMonth() + 1, d: t.getUTCDate(), wd: t.getUTCDay() };
  }

  function isoOf(y, m, d) {
    return y + "-" + String(m).padStart(2, "0") + "-" + String(d).padStart(2, "0");
  }

  function kstTodayIso() {
    var p = kstParts();
    return isoOf(p.y, p.m, p.d);
  }

  function kstWeekStartIso() {
    var p = kstParts();
    var t = new Date(Date.UTC(p.y, p.m - 1, p.d) - p.wd * 86400000);
    return isoOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate());
  }

  /* ── 날짜·ICS 도우미 ─────────────────────────────────────── */
  function parseIso(iso) {
    var p = String(iso).slice(0, 10).split("-");
    return new Date(Date.UTC(parseInt(p[0], 10), parseInt(p[1], 10) - 1, parseInt(p[2], 10)));
  }
  function isoAdd(iso, delta) {
    var d = parseIso(iso);
    d.setUTCDate(d.getUTCDate() + delta);
    return isoOf(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate());
  }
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
      "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Rank Routine//Rank Routine 2.0//KO",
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
      lines.push("CATEGORIES:" + icsEscape(ev.category || "루틴"));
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

  /* ── 카테고리 페이지: 슬롯 담기 ─────────────────────────── */
  if (page === "category") {
    var slotEl = document.getElementById("rr-slot");
    var slotIdCat = null;
    try { slotIdCat = JSON.parse(slotEl.textContent); } catch (e) { slotIdCat = null; }
    var statusCat = document.getElementById("slot-add-status");
    var rootCat = "";

    document.addEventListener("click", function (ev) {
      var btn = ev.target.closest && ev.target.closest('[data-action="add-slot"]');
      if (!btn) return;
      rootCat = btn.getAttribute("data-root") || "";
      var state = loadState();
      if (!state.slots) state.slots = [];
      var already = state.slots.indexOf(slotIdCat) !== -1;
      if (!already) {
        state.slots.push(slotIdCat);
        saveState(state);
      }
      if (statusCat) {
        statusCat.innerHTML = (already ? "이 슬롯은 이미 내 루틴에 들어 있어요. " : "내 루틴에 넣었어요. ")
          + '<a href="' + rootCat + '">오늘의 루틴에서 보기 →</a>';
      }
    });
    return;
  }

  if (page !== "home") return;

  function dataErrorNotice() {
    showNotice("data",
      "이번 주 순위 데이터를 불러오지 못했어요. 화면에 보이는 기본 순위는 저장본이며, 최신 순위는 " +
      '<a href="https://www.genrank.com/ko-kr" rel="noopener">GenRank.com</a>에서 확인할 수 있습니다.',
      "warn");
  }

  if (!dataEl) { dataErrorNotice(); return; }
  var data;
  try { data = JSON.parse(dataEl.textContent); } catch (e) { data = null; }
  if (!data || !data.week || !data.week.start || !Array.isArray(data.week.dates) || data.week.dates.length < 7 ||
      !data.slots || typeof data.slots !== "object" || !Array.isArray(data.slotOrder)) {
    dataErrorNotice();
    return;
  }

  var state = loadState();
  var validIds = data.slotOrder.filter(function (id) { return data.slots[id] && Array.isArray(data.slots[id].items); });
  if (!validIds.length) { dataErrorNotice(); return; }

  // 주소의 ?slots= 로 들어오면 그 구성을 따른다 (친구가 보낸 링크) — 잘못된 값은 배너로 알린다
  var hadSlotsParam = false, rawSlots = "";
  try {
    var usp = new URLSearchParams(location.search);
    hadSlotsParam = usp.has("slots");
    rawSlots = hadSlotsParam ? (usp.get("slots") || "") : "";
  } catch (e) { hadSlotsParam = false; }

  if (hadSlotsParam) {
    var tokens = rawSlots.split(",").map(function (x) { return x.trim(); })
      .filter(function (x) { return x.length > 0; });
    var seen = {}, picked = [], unknown = [], dupes = 0;
    tokens.forEach(function (id) {
      if (validIds.indexOf(id) !== -1) {
        if (!seen[id]) { seen[id] = true; picked.push(id); } else { dupes += 1; }
      } else { unknown.push(id); }
    });
    if (picked.length) {
      state.slots = picked;
      saveState(state);
      if (unknown.length) {
        showNotice("slots",
          "주소의 slots 값 중 알 수 없는 " + unknown.length + "개(" + esc(unknown.slice(0, 3).join(", ")) +
          (unknown.length > 3 ? " 외" : "") + ")를 건너뛰고 " + picked.length + "칸으로 시작했어요. 슬롯은 아래 “내 루틴 슬롯 고르기”에서 바꿀 수 있습니다.",
          "info");
      } else if (dupes > 0) {
        showNotice("slots", "주소의 slots 값에 겹친 슬롯 " + dupes + "개를 한 번만 담았어요.", "info", 7000);
      }
    } else if (tokens.length) {
      showNotice("slots",
        "주소의 slots 값(“" + esc(rawSlots.slice(0, 30)) + (rawSlots.length > 30 ? "…" : "") +
        "”)을 알아볼 수 없어 기본 루틴으로 시작했어요. 기본은 커피·점심·K-드라마입니다.",
        "info");
    } else {
      showNotice("slots",
        "주소에 slots 값이 비어 있어 기본 루틴으로 시작했어요. 기본은 커피·점심·K-드라마입니다.",
        "info");
    }
  }

  if (!state.slots || !state.slots.length) state.slots = data.defaultSlots.slice();
  state.slots = state.slots.filter(function (id) { return validIds.indexOf(id) !== -1; });
  if (!state.slots.length) state.slots = data.defaultSlots.slice();
  state.slots = data.slotOrder.filter(function (id) { return state.slots.indexOf(id) !== -1; });

  function metaOf(slotId) { return data.slots[slotId]; }
  function items(slotId) {
    var m = data.slots[slotId];
    return (m && Array.isArray(m.items)) ? m.items : [];
  }

  function swapKey(slotId, dayIdx) { return data.week.start + "|" + dayIdx + "|" + slotId; }

  function itemIndex(slotId, dayIdx) {
    var list = items(slotId);
    if (!list.length) return -1;
    var k = swapKey(slotId, dayIdx);
    var v = state.swaps[k];
    if (typeof v === "number" && v >= 0 && v < list.length) return v;
    return Math.min(dayIdx, list.length - 1);
  }

  function itemFor(slotId, dayIdx) {
    var list = items(slotId);
    var idx = itemIndex(slotId, dayIdx);
    return idx === -1 ? null : list[idx];
  }

  function isChecked(iso, slotId) {
    var arr = state.checks[iso];
    return Array.isArray(arr) && arr.indexOf(slotId) !== -1;
  }

  function toggleCheck(iso, slotId) {
    var arr = Array.isArray(state.checks[iso]) ? state.checks[iso] : [];
    var i = arr.indexOf(slotId);
    if (i === -1) arr.push(slotId); else arr.splice(i, 1);
    if (arr.length) state.checks[iso] = arr; else delete state.checks[iso];
    saveState(state);
  }

  function moveHtml(m) {
    var kind = m && m.kind ? m.kind : "same";
    var text = m && m.text ? m.text : "–";
    return '<span class="move move-' + esc(kind) + '">' + esc(text) + "</span>";
  }

  var p = kstParts();
  var todayIso = kstTodayIso();
  var current = kstWeekStartIso() === data.week.start;
  var dayIdx = p.wd; // 0 = 일요일
  var todayDateIso = data.week.dates[dayIdx] || data.week.dates[0];
  var label = data.labels || ["일", "월", "화", "수", "목", "금", "토"];

  var todayList = document.getElementById("today-list");
  var todayHeading = document.getElementById("today-date");
  var todayProgress = document.getElementById("today-progress");
  var weekGrid = document.getElementById("week-grid");
  var weekProgress = document.getElementById("week-progress");
  var slotList = document.getElementById("slot-list");
  var slotCount = document.getElementById("slot-count");
  var todaySection = document.getElementById("today");
  var heatmapEl = document.getElementById("heatmap");
  var streakSummary = document.getElementById("streak-summary");
  var heatmapNote = document.getElementById("heatmap-note");

  function ensureNotice() {
    if (!current) {
      showNotice("stale",
        "새 주간 에디션(" + kstWeekStartIso() + " 주차)은 아직 이 사이트에 반영되지 않아 " +
        data.week.start + " 주차 루틴을 보여드립니다. 주 1회 자동 빌드가 새 순위를 읽어 갱신합니다.",
        "info");
    } else {
      clearNotice("stale");
    }
  }

  function sourceHref(it, sid) {
    var m = metaOf(sid) || {};
    return it.genrankUrl || it.categoryUrl || m.categoryUrl || "https://www.genrank.com/ko-kr";
  }

  function renderToday() {
    var slots = state.slots;
    var done = 0, emptySlots = [];
    var html = "";
    slots.forEach(function (sid) {
      var meta = metaOf(sid);
      if (!meta) return;
      var it = itemFor(sid, dayIdx);
      if (!it) {
        emptySlots.push(meta.short || sid);
        html += '<li class="pick pick-empty" data-slot="' + esc(sid) + '">' +
          '<div class="pick-body"><p class="pick-slot">' + esc(meta.title) + "</p>" +
          '<p class="pick-empty-text">이 슬롯은 이번 주 순위 데이터가 비어 있어요. “내 루틴 슬롯 고르기”에서 다른 칸으로 바꿔 보세요.</p>' +
          '<div class="action-row"><a class="act act-source" href="' + esc(meta.categoryUrl || "https://www.genrank.com/ko-kr") +
          '" rel="noopener">GenRank.com 원문 보기</a></div></div></li>';
        return;
      }
      var checked = isChecked(todayDateIso, sid);
      if (checked) done += 1;
      var consTag = it.consTag ? '<span class="cons-tag' + (it.consTag === "의견 갈림" ? " cons-tag-low" : "") + '">' + esc(it.consTag) + "</span> " : "";
      html += '<li class="pick" data-slot="' + esc(sid) + '">' +
        '<div class="pick-top"><div class="pick-body">' +
        '<p class="pick-slot"><a href="' + esc(meta.catPath || "#") + '">' + esc(meta.title) + "</a>" +
        (meta.catName ? ' <span class="pick-cat">· ' + esc(meta.catName) + "</span>" : "") + "</p>" +
        '<p class="pick-name"><a href="' + esc(it.path) + '">' + esc(it.name) + "</a></p>" +
        '<p class="pick-meta"><span class="rank-pill">' + esc(it.rank) + "위</span> " + moveHtml(it.move) +
        (consTag ? " " + consTag.trim() : "") +
        (it.consFull ? ' <span class="cons">' + esc(it.consFull) + "</span>" : "") + "</p>" +
        "</div>" +
        '<button class="stamp' + (checked ? " is-done" : "") + '" type="button" data-action="check" data-slot="' + esc(sid) +
        '" data-date="' + esc(todayDateIso) + '" aria-pressed="' + (checked ? "true" : "false") +
        '" aria-label="' + esc(meta.title + " 오늘의 루틴 해냈어요 도장") + '">' +
        '<span class="stamp-label">' + (checked ? "해냄<br>✓" : "해냈어요<br>도장") + "</span></button></div>" +
        '<div class="action-row">' +
        '<button class="act" type="button" data-action="swap" data-slot="' + esc(sid) + '" data-day="' + dayIdx + '">다른 순위로 바꾸기</button>' +
        '<button class="act" type="button" data-action="ics-today" data-slot="' + esc(sid) + '">캘린더(.ics) 추가</button>' +
        '<a class="act act-source" href="' + esc(sourceHref(it, sid)) + '" rel="noopener">GenRank.com 원문 보기</a>' +
        "</div></li>";
    });
    if (todayList) todayList.innerHTML = html;
    if (emptySlots.length) {
      showNotice("empty-slot", "순위 데이터가 비어 있는 슬롯 " + emptySlots.length + "개(" + esc(emptySlots.join(", ")) +
        ")를 건너뛰었어요. 다른 슬롯을 골라 보세요.", "warn");
    } else {
      clearNotice("empty-slot");
    }
    if (todayProgress) todayProgress.textContent = "오늘 " + done + " / " + slots.length + " 완료";
    if (todayHeading) {
      if (current) {
        todayHeading.textContent = "오늘의 루틴 · " + p.m + "월 " + p.d + "일 " + label[dayIdx] + "요일";
      } else {
        todayHeading.textContent = "이번 주 루틴 · " + data.week.start + " 주차";
      }
    }
  }

  function renderWeek() {
    var slots = state.slots;
    var html = "";
    var done = 0;
    var total = 7 * slots.length;
    for (var d = 0; d < 7; d++) {
      var iso = data.week.dates[d];
      var md = (parseInt(iso.slice(5, 7), 10)) + "/" + (parseInt(iso.slice(8, 10), 10));
      var isToday = current && d === dayIdx;
      html += '<article class="day' + (isToday ? " is-today" : "") + '" data-day="' + d + '" data-date="' + esc(iso) + '">' +
        '<header class="day-head"><span class="day-name">' + esc(label[d]) + '</span><span class="day-date">' + md + "</span></header>";
      slots.forEach(function (sid) {
        var meta = metaOf(sid);
        if (!meta) return;
        var it = itemFor(sid, d);
        if (!it) {
          html += '<div class="cell cell-empty" data-slot="' + esc(sid) + '"><p class="cell-slot">' + esc(meta.short) +
            '</p><p class="cell-name fine">순위 데이터 없음</p></div>';
          return;
        }
        var checked = isChecked(iso, sid);
        var swapped = swapKey(sid, d) in state.swaps;
        if (checked) done += 1;
        html += '<div class="cell' + (swapped ? " is-swapped" : "") + '" data-slot="' + esc(sid) + '">' +
          '<p class="cell-slot">' + esc(meta.short) + "</p>" +
          '<p class="cell-name"><a href="' + esc(it.path) + '">' + esc(it.name) + "</a></p>" +
          '<p class="cell-meta"><span class="cell-rank">' + esc(it.rank) + "위</span> " + moveHtml(it.move) +
          ' <a class="src-mini" href="' + esc(sourceHref(it, sid)) + '" rel="noopener" aria-label="' + esc(it.name + " GenRank.com 원문") + '">GenRank ↗</a></p>' +
          '<p class="cell-act">' +
          '<button class="cell-swap" type="button" data-action="swap" data-slot="' + esc(sid) + '" data-day="' + d + '">바꾸기</button>' +
          '<button class="cell-ics" type="button" data-action="ics-day" data-slot="' + esc(sid) + '" data-day="' + d +
          '" aria-label="' + esc(meta.title + " " + md + " 캘린더(.ics) 추가") + '">.ics</button>' +
          '<button class="cell-check' + (checked ? " is-done" : "") + '" type="button" data-action="check" data-slot="' +
          esc(sid) + '" data-date="' + esc(iso) + '" aria-pressed="' + (checked ? "true" : "false") +
          '" aria-label="' + esc(meta.title + " " + md + " 완료 표시") + '"></button>' +
          "</p></div>";
      });
      html += "</article>";
    }
    if (weekGrid) weekGrid.innerHTML = html;
    if (weekProgress) weekProgress.textContent = "이번 주 " + done + " / " + total + " 완료";
  }

  function renderSlots() {
    if (slotList) {
      var buttons = slotList.querySelectorAll('[data-action="toggle-slot"]');
      Array.prototype.forEach.call(buttons, function (b) {
        var on = state.slots.indexOf(b.getAttribute("data-slot")) !== -1;
        b.classList.toggle("is-on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }
    if (slotCount) slotCount.textContent = "선택 " + state.slots.length + "칸";
  }

  /* ── 도장 기록 (연속 달성일 · 히트맵) ────────────────────── */
  function checkedCount(iso) {
    var arr = state.checks[iso];
    return Array.isArray(arr) ? arr.length : 0;
  }

  function computeStreak() {
    var cur = 0;
    var anchor = todayIso;
    if (!checkedCount(todayIso)) anchor = isoAdd(todayIso, -1);
    while (checkedCount(anchor) > 0) { cur += 1; anchor = isoAdd(anchor, -1); }

    var keys = Object.keys(state.checks).filter(function (k) { return checkedCount(k) > 0; }).sort();
    var best = 0, run = 0, prev = null;
    keys.forEach(function (k) {
      if (prev !== null && isoAdd(prev, 1) === k) run += 1; else run = 1;
      if (run > best) best = run;
      prev = k;
    });
    var total = 0;
    Object.keys(state.checks).forEach(function (k) { total += checkedCount(k); });

    var weekStart = kstWeekStartIso();
    var weekDays = 0;
    for (var i = 0; i < 7; i++) {
      var iso = isoAdd(weekStart, i);
      if (iso > todayIso) break;
      if (checkedCount(iso) > 0) weekDays += 1;
    }
    return { current: cur, best: Math.max(best, cur), total: total, weekDays: weekDays };
  }

  function renderStreak() {
    var st = computeStreak();
    var set = function (id, text) { var el = document.getElementById(id); if (el) el.textContent = text; };
    set("streak-current", "연속 달성 " + st.current + "일");
    set("streak-total", "도장 " + st.total + "개");
    set("streak-week", "이번 주 " + st.weekDays + "일 달성");
    if (streakSummary) streakSummary.textContent = "연속 " + st.current + "일 · 최장 " + st.best + "일";
  }

  function renderHeatmap() {
    if (!heatmapEl) return;
    var weekStart = kstWeekStartIso();
    var firstWeek = isoAdd(weekStart, -28); // 5주 (이번 주 포함)
    var names = ["일", "월", "화", "수", "목", "금", "토"];
    var html = '<div class="hm-row hm-head">';
    html += '<span class="hm-week-label"></span>';
    for (var w = 0; w < 7; w++) html += '<span class="hm-wd">' + names[w] + "</span>";
    html += "</div>";
    for (var week = 0; week < 5; week++) {
      var ws = isoAdd(firstWeek, week * 7);
      var wd = parseIso(ws);
      html += '<div class="hm-row"><span class="hm-week-label">' + (wd.getUTCMonth() + 1) + "/" + wd.getUTCDate() + "</span>";
      for (var d = 0; d < 7; d++) {
        var iso = isoAdd(ws, d);
        var dt = parseIso(iso);
        var dayNum = dt.getUTCDate();
        var future = iso > todayIso;
        var cnt = checkedCount(iso);
        var level = 0;
        if (!future && cnt > 0) {
          var ratio = cnt / Math.max(state.slots.length, 1);
          level = ratio < 0.34 ? 1 : ratio < 0.67 ? 2 : 3;
        }
        var title = (dt.getUTCMonth() + 1) + "월 " + dayNum + "일 " + names[d] + "요일 · " + (future ? "아직 오지 않은 날" : (cnt ? "도장 " + cnt + "개" : "도장 없음"));
        html += '<span class="hm-cell hm-l' + level + (future ? " hm-future" : "") + (iso === todayIso ? " hm-today" : "") +
          '" title="' + esc(title) + '">' + dayNum + "</span>";
      }
      html += "</div>";
    }
    heatmapEl.innerHTML = html;
    var st = computeStreak();
    if (heatmapNote) {
      heatmapNote.textContent = st.total
        ? "최근 5주 동안 " + Object.keys(state.checks).filter(function (k) { return k >= firstWeek && checkedCount(k) > 0; }).length +
          "일에 도장을 찍었어요. 오늘까지 연속 " + st.current + "일, 최장 " + st.best + "일입니다."
        : "도장을 찍으면 오늘 칸이 칠해지고 연속 달성일이 늘어납니다. 기록은 다른 기기로 옮겨지지 않습니다.";
    }
  }

  function renderAll() {
    ensureNotice();
    renderToday();
    renderWeek();
    renderSlots();
    renderStreak();
    renderHeatmap();
  }

  function doSwap(slotId, d) {
    var list = items(slotId);
    if (!list.length) return;
    var cur = itemIndex(slotId, d);
    var used = {};
    for (var i = 0; i < 7; i++) {
      if (i !== d) used[itemIndex(slotId, i)] = true;
    }
    var next = cur;
    for (var step = 1; step <= list.length; step++) {
      var cand = (cur + step) % list.length;
      if (!used[cand]) { next = cand; break; }
    }
    var k = swapKey(slotId, d);
    if (next === Math.min(d, list.length - 1)) delete state.swaps[k];
    else state.swaps[k] = next;
    saveState(state);
    renderAll();
  }

  function toggleSlot(slotId) {
    var i = state.slots.indexOf(slotId);
    if (i === -1) {
      state.slots.push(slotId);
    } else {
      if (state.slots.length === 1) {
        showNotice("slot-min", "슬롯은 최소 한 칸은 남겨 주세요.", "info", 4000);
        return;
      }
      state.slots.splice(i, 1);
    }
    state.slots = data.slotOrder.filter(function (id) { return state.slots.indexOf(id) !== -1; });
    saveState(state);
    renderAll();
  }

  /* ── 캘린더(.ics) 이벤트 만들기 ──────────────────────────── */
  function eventFor(slotId, dayIdxForIcs) {
    var meta = metaOf(slotId);
    var it = itemFor(slotId, dayIdxForIcs);
    if (!meta || !it) return null;
    var iso = data.week.dates[dayIdxForIcs];
    var descLines = [];
    descLines.push(meta.title + " · " + it.rank + "위 (" + (it.move && it.move.text ? it.move.text : "–") + ")");
    if (it.consFull) descLines.push(it.consFull);
    descLines.push("GenRank.com " + data.week.start + " 주차 · 출처: GenRank.com");
    if (it.genrankUrl) descLines.push("원문: " + it.genrankUrl);
    descLines.push("랭크 루틴 " + (data.siteUrl || ""));
    return {
      uid: iso + "-" + slotId + "@rank-routine",
      date: iso,
      summary: meta.short + ": " + it.name + " (" + it.rank + "위)",
      description: descLines.join("\n"),
      url: it.genrankUrl || "",
      category: meta.title
    };
  }

  function icsToast(filename, count) {
    showNotice("ics",
      "캘린더 파일 <strong>" + esc(filename) + "</strong> (" + count + "개 일정)을 만들었어요. 기기에 저장된 .ics 파일을 열면 캘린더 앱에 추가됩니다." +
      ' <button class="notice-close" type="button" data-action="dismiss-notice" data-notice="ics" aria-label="안내 닫기">닫기</button>',
      "good", 9000);
  }

  function exportIcs(events, filename, calName) {
    var evs = events.filter(function (e) { return !!e; });
    if (!evs.length) {
      showNotice("ics", "내보낼 일정이 없습니다 — 이번 주 순위 데이터가 비어 있어요.", "warn", 6000);
      return;
    }
    var text = buildIcs(evs, calName);
    if (downloadIcs(filename, text)) {
      icsToast(filename, evs.length);
    } else {
      showNotice("ics", "이 브라우저에서는 파일을 바로 내려받지 못해요. 아래 “기본 루틴 정적 .ics 내려받기” 링크를 이용해 주세요.", "warn", 8000);
    }
  }

  function icsToday(slotId) {
    var ev = eventFor(slotId, dayIdx);
    if (!ev) {
      showNotice("ics", "이 슬롯의 오늘 순위 데이터가 비어 있어 캘린더에 넣을 수 없어요.", "warn", 5000);
      return;
    }
    exportIcs([ev], "rank-routine-" + slotId + "-" + todayDateIso + ".ics", "랭크 루틴 · " + metaOf(slotId).short);
  }

  function icsDay(slotId, d) {
    var ev = eventFor(slotId, d);
    if (!ev) return;
    exportIcs([ev], "rank-routine-" + slotId + "-" + data.week.dates[d] + ".ics", "랭크 루틴 · " + metaOf(slotId).short);
  }

  function icsWeek() {
    var evs = [];
    for (var d = 0; d < 7; d++) {
      state.slots.forEach(function (sid) { evs.push(eventFor(sid, d)); });
    }
    exportIcs(evs, "rank-routine-" + data.week.start + ".ics", "랭크 루틴 " + (data.edition || data.week.start) + " 주차");
  }

  function shareUrl() {
    var base = location.origin + location.pathname;
    return base + "?slots=" + encodeURIComponent(state.slots.join(","));
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("[data-action], [data-share]") : null;
    if (!btn) return;

    if (btn.hasAttribute("data-share")) {
      var st = document.getElementById("share-status");
      var url = shareUrl();
      var done = function () { if (st) st.innerHTML = '링크를 복사했습니다: <a href="' + esc(url) + '">' + esc(url) + "</a>"; };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(done, function () { if (st) st.textContent = "링크: " + url; });
      } else if (st) {
        st.textContent = "링크: " + url;
      }
      return;
    }

    var action = btn.getAttribute("data-action");
    if (action === "check") {
      toggleCheck(btn.getAttribute("data-date"), btn.getAttribute("data-slot"));
      renderAll();
    } else if (action === "swap") {
      doSwap(btn.getAttribute("data-slot"), parseInt(btn.getAttribute("data-day"), 10));
    } else if (action === "toggle-slot") {
      toggleSlot(btn.getAttribute("data-slot"));
    } else if (action === "ics-today") {
      icsToday(btn.getAttribute("data-slot"));
    } else if (action === "ics-day") {
      icsDay(btn.getAttribute("data-slot"), parseInt(btn.getAttribute("data-day"), 10));
    } else if (action === "ics-week") {
      icsWeek();
    } else if (action === "dismiss-notice") {
      clearNotice(btn.getAttribute("data-notice"));
    }
  });

  renderAll();
})();
