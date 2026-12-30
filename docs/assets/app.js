/* 랭크 루틴 — 브라우저에서 오늘 날짜·슬롯·바꾸기·도장만 덧붙인다.
   순위와 근거는 첫 HTML(정적 생성)에 이미 들어 있고, 개인 기록은 localStorage에만 남는다. */
(function () {
  "use strict";

  var KEY = "rank-routine:v1";
  var dataEl = document.getElementById("rr-data");
  var page = document.body.getAttribute("data-page");

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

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
    return {
      y: t.getUTCFullYear(), m: t.getUTCMonth() + 1, d: t.getUTCDate(), wd: t.getUTCDay()
    };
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

  /* ── 카테고리 페이지: 슬롯 담기 ─────────────────────────── */
  if (page === "category") {
    var slotEl = document.getElementById("rr-slot");
    var slotId = null;
    try { slotId = JSON.parse(slotEl.textContent); } catch (e) { slotId = null; }
    var status = document.getElementById("slot-add-status");
    var root = "";

    document.addEventListener("click", function (ev) {
      var btn = ev.target.closest && ev.target.closest('[data-action="add-slot"]');
      if (!btn) return;
      root = btn.getAttribute("data-root") || "";
      var state = loadState();
      if (!state.slots) state.slots = [];
      var already = state.slots.indexOf(slotId) !== -1;
      if (!already) {
        state.slots.push(slotId);
        saveState(state);
      }
      if (status) {
        status.innerHTML = (already ? "이 슬롯은 이미 내 루틴에 들어 있어요. " : "내 루틴에 넣었어요. ")
          + '<a href="' + root + '">오늘의 루틴에서 보기 →</a>';
      }
    });
    return;
  }

  if (page !== "home" || !dataEl) return;

  var data;
  try { data = JSON.parse(dataEl.textContent); } catch (e) { return; }

  var state = loadState();
  var validIds = data.slotOrder.filter(function (id) { return data.slots[id]; });

  // 주소의 ?slots= 로 들어오면 그 구성을 따른다 (친구가 보낸 링크)
  try {
    var qp = new URLSearchParams(location.search).get("slots");
    if (qp) {
      var picked = qp.split(",").map(function (x) { return x.trim(); })
        .filter(function (id, i, arr) { return validIds.indexOf(id) !== -1 && arr.indexOf(id) === i; });
      if (picked.length) { state.slots = picked; saveState(state); }
    }
  } catch (e) { /* 구형 브라우저는 주소 인자를 건너뛴다 */ }

  if (!state.slots || !state.slots.length) state.slots = data.defaultSlots.slice();
  state.slots = state.slots.filter(function (id) { return validIds.indexOf(id) !== -1; });
  if (!state.slots.length) state.slots = data.defaultSlots.slice();

  function items(slotId) { return data.slots[slotId].items; }

  function swapKey(slotId, dayIdx) { return data.week.start + "|" + dayIdx + "|" + slotId; }

  function itemIndex(slotId, dayIdx) {
    var list = items(slotId);
    var k = swapKey(slotId, dayIdx);
    var v = state.swaps[k];
    if (typeof v === "number" && v >= 0 && v < list.length) return v;
    return Math.min(dayIdx, list.length - 1);
  }

  function itemFor(slotId, dayIdx) {
    var list = items(slotId);
    return list[itemIndex(slotId, dayIdx)];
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
  var todayDateIso = data.week.dates[dayIdx];
  var label = data.labels;

  var todayList = document.getElementById("today-list");
  var todayHeading = document.getElementById("today-date");
  var todayProgress = document.getElementById("today-progress");
  var weekGrid = document.getElementById("week-grid");
  var weekProgress = document.getElementById("week-progress");
  var slotList = document.getElementById("slot-list");
  var slotCount = document.getElementById("slot-count");
  var todaySection = document.getElementById("today");

  function ensureNotice() {
    var n = document.getElementById("today-notice");
    if (!current) {
      if (!n) {
        n = document.createElement("p");
        n.id = "today-notice";
        n.className = "notice";
        n.style.cssText = "margin:0 0 14px;padding:10px 12px;border:1px solid var(--line-strong);background:var(--paper-2);font-size:13px;";
        todaySection.querySelector(".sec-head").after(n);
      }
      n.textContent = "새 주간 에디션(" + kstWeekStartIso() + " 주차)은 아직 이 사이트에 반영되지 않아 " +
        data.week.start + " 주차 루틴을 보여드립니다. 주 1회 자동 빌드가 새 순위를 읽어 갱신합니다.";
    } else if (n) {
      n.remove();
    }
  }

  function renderToday() {
    var slots = state.slots;
    var done = 0;
    var html = "";
    slots.forEach(function (sid) {
      var meta = data.slots[sid];
      var it = itemFor(sid, dayIdx);
      var checked = isChecked(todayDateIso, sid);
      if (checked) done += 1;
      html += '<li class="pick" data-slot="' + esc(sid) + '">' +
        '<div class="pick-body">' +
        '<p class="pick-slot">' + esc(meta.title) + "</p>" +
        '<p class="pick-name"><a href="' + esc(it.path) + '">' + esc(it.name) + "</a></p>" +
        '<p class="pick-meta"><span class="rank-pill">' + esc(it.rank) + "위</span> " + moveHtml(it.move) +
        (it.consFull ? ' <span class="cons">' + esc(it.consFull) + "</span>" : "") +
        ' <button class="cell-swap" type="button" data-action="swap" data-slot="' + esc(sid) +
        '" data-day="' + dayIdx + '">다른 것으로 바꾸기</button></p>' +
        "</div>" +
        '<button class="stamp' + (checked ? " is-done" : "") + '" type="button" data-action="check" data-slot="' +
        esc(sid) + '" data-date="' + esc(todayDateIso) + '" aria-pressed="' + (checked ? "true" : "false") +
        '"><span class="stamp-label">' + (checked ? "해냄 ✓" : "해냈어요") + "</span></button>" +
        "</li>";
    });
    if (todayList) todayList.innerHTML = html;
    if (todayProgress) {
      todayProgress.textContent = "오늘 " + done + " / " + slots.length + " 완료";
    }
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
        var meta = data.slots[sid];
        var it = itemFor(sid, d);
        var checked = isChecked(iso, sid);
        var swapped = swapKey(sid, d) in state.swaps;
        if (checked) done += 1;
        html += '<div class="cell' + (swapped ? " is-swapped" : "") + '" data-slot="' + esc(sid) + '">' +
          '<p class="cell-slot">' + esc(meta.short) + "</p>" +
          '<p class="cell-name"><a href="' + esc(it.path) + '">' + esc(it.name) + "</a></p>" +
          '<p class="cell-meta"><span class="cell-rank">' + esc(it.rank) + "위</span> " + moveHtml(it.move) +
          '<button class="cell-swap" type="button" data-action="swap" data-slot="' + esc(sid) + '" data-day="' + d + '">바꾸기</button></p>' +
          '<button class="cell-check' + (checked ? " is-done" : "") + '" type="button" data-action="check" data-slot="' +
          esc(sid) + '" data-date="' + esc(iso) + '" aria-pressed="' + (checked ? "true" : "false") +
          '" aria-label="' + esc(meta.title + " " + md + " 완료 표시") + '"></button>' +
          "</div>";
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

  function renderAll() {
    ensureNotice();
    renderToday();
    renderWeek();
    renderSlots();
  }

  function doSwap(slotId, d) {
    var list = items(slotId);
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
        var st = document.getElementById("share-status");
        if (st) st.textContent = "슬롯은 최소 한 칸은 남겨 주세요.";
        return;
      }
      state.slots.splice(i, 1);
    }
    // 슬롯 순서는 항상 화면의 고정 순서대로
    state.slots = data.slotOrder.filter(function (id) { return state.slots.indexOf(id) !== -1; });
    saveState(state);
    renderAll();
  }

  function shareUrl() {
    var base = location.origin + location.pathname;
    return base + "?slots=" + encodeURIComponent(state.slots.join(","));
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("[data-action]") : null;
    if (!btn) return;
    var action = btn.getAttribute("data-action");

    if (action === "check") {
      toggleCheck(btn.getAttribute("data-date"), btn.getAttribute("data-slot"));
      renderAll();
    } else if (action === "swap") {
      doSwap(btn.getAttribute("data-slot"), parseInt(btn.getAttribute("data-day"), 10));
    } else if (action === "toggle-slot") {
      toggleSlot(btn.getAttribute("data-slot"));
    } else if (action === "share") {
      var st = document.getElementById("share-status");
      var url = shareUrl();
      var done = function () { if (st) st.innerHTML = '링크를 복사했습니다: <a href="' + esc(url) + '">' + esc(url) + "</a>"; };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(done, function () { if (st) st.textContent = "링크: " + url; });
      } else if (st) {
        st.textContent = "링크: " + url;
      }
    }
  });

  renderAll();
})();
