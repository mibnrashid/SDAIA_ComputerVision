/* ============================================================
   store.js — the only thing on this site that touches localStorage.
   Every key is namespaced 'cvd:' so nothing can collide with another
   project served from the same GitHub Pages origin (github.io is one
   origin for every repo the account publishes — this matters).

   API:
     Store.set(key, value)
     Store.get(key, fallback)
     Store.saveScore(activityId, score, max, team)   // keeps the BEST score
     Store.clearScore(activityId)
     Store.getScore(activityId)                // -> {score, max} | null
     Store.allScores()                         // -> { id: {score, max} }
     Store.reset()
   ============================================================ */

var Store = (function () {
  'use strict';

  /* COHORT: change this one line before each new run of the course.
     It namespaces localStorage (so a shared lab laptop does not show the
     last group's results) and tags every row sent to Supabase. */
  var COHORT = '2026-12';
  var COURSE = 'cv';
  var PREFIX = 'cvd:' + COHORT + ':';
  var SCORES_KEY = 'scores';

  /* Supabase: the publishable key is meant to be public. The table only
     accepts INSERTs from it; nobody can read rows without the instructor
     password (see content/supabase-schema.sql). */
  var SB_URL = 'https://fxyhpyardfzvxomucnin.supabase.co';
  var SB_KEY = 'sb_publishable_x4sg6bPCWznMz1S0hdmsGQ_UjUOp_bs';
  var OUTBOX_KEY = 'outbox';

  /* Private browsing and locked-down browsers can throw on access, so
     every call is guarded. A failed write must never break a page. */
  function backend() {
    try {
      var ls = window.localStorage;
      var probe = PREFIX + '__probe';
      ls.setItem(probe, '1');
      ls.removeItem(probe);
      return ls;
    } catch (e) {
      return null;
    }
  }

  var ls = backend();
  var memory = {};                 // fallback so the page still works

  function set(key, value) {
    var raw = JSON.stringify(value);
    if (ls) {
      try { ls.setItem(PREFIX + key, raw); return true; } catch (e) { /* quota */ }
    }
    memory[key] = raw;
    return false;
  }

  function get(key, fallback) {
    var raw = null;
    if (ls) {
      try { raw = ls.getItem(PREFIX + key); } catch (e) { raw = null; }
    }
    if (raw === null && Object.prototype.hasOwnProperty.call(memory, key)) {
      raw = memory[key];
    }
    if (raw === null || raw === undefined) {
      return fallback === undefined ? null : fallback;
    }
    try {
      return JSON.parse(raw);
    } catch (e) {
      return fallback === undefined ? null : fallback;
    }
  }

  function remove(key) {
    if (ls) { try { ls.removeItem(PREFIX + key); } catch (e) {} }
    delete memory[key];
  }

  function allScores() {
    var scores = get(SCORES_KEY, {});
    return (scores && typeof scores === 'object') ? scores : {};
  }

  function getScore(activityId) {
    var entry = allScores()[activityId];
    if (!entry || typeof entry.score !== 'number') return null;
    return { score: entry.score, max: entry.max };
  }

  /* Best-score semantics: replaying an activity can only improve the
     stored result, so a student can retry without losing their record. */
  function saveScore(activityId, score, max, team) {
    var scores = allScores();
    var existing = scores[activityId];
    if (!existing || score > existing.score) {
      scores[activityId] = { score: score, max: max, team: team || '', at: new Date().toISOString() };
      set(SCORES_KEY, scores);
    } else if (existing.max !== max) {
      existing.max = max;                 // activity was re-scored
      set(SCORES_KEY, scores);
    }
    return getScore(activityId);
  }

  /* Clears one activity's saved best score. */
  function clearScore(activityId) {
    var scores = allScores();
    delete scores[activityId];
    set(SCORES_KEY, scores);
  }

  /* Clears every cvd: key, including test results — not just scores.
     Unsent results (the outbox) and the device id are kept. */
  function reset() {
    if (ls) {
      try {
        var doomed = [];
        for (var i = 0; i < ls.length; i++) {
          var k = ls.key(i);
          if (k && k.indexOf('cvd:') === 0 &&
              k !== PREFIX + OUTBOX_KEY && k !== PREFIX + 'device') doomed.push(k);   // keep unsent results
        }
        for (var j = 0; j < doomed.length; j++) ls.removeItem(doomed[j]);
      } catch (e) {}
    }
    var keep = { outbox: memory[OUTBOX_KEY], device: memory.device };
    memory = {};
    if (keep.outbox) memory[OUTBOX_KEY] = keep.outbox;
    if (keep.device) memory.device = keep.device;
  }

  /* ---- Sending results to the instructor ---------------------
     Every submission goes into an outbox in localStorage first, then
     the outbox is flushed to Supabase. If the Wi-Fi is down, the row
     stays in the outbox and is sent on the next page load, when the
     browser comes back online, or on the 20-second retry. Each row has
     its own id, so a row that was sent twice is stored once (409). */
  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      var r = Math.random() * 16 | 0;
      return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16);
    });
  }

  function device() {
    var d = get('device', null);
    if (!d) { d = uuid(); set('device', d); }
    return d;
  }

  var flushing = false;
  var listeners = [];

  function pending() { var o = get(OUTBOX_KEY, []); return Array.isArray(o) ? o : []; }

  function notify() {
    var n = pending().length;
    listeners.forEach(function (fn) { try { fn(n); } catch (e) {} });
  }

  function flush() {
    if (flushing || !window.fetch) return;
    var box = pending();
    if (!box.length) { notify(); return; }
    flushing = true;
    var row = box[0];
    fetch(SB_URL + '/rest/v1/submissions', {
      method: 'POST',
      headers: { apikey: SB_KEY, 'Content-Type': 'application/json', Prefer: 'return=minimal' },
      body: JSON.stringify(row)
    }).then(function (res) {
      flushing = false;
      if (res.ok || res.status === 409) {
        set(OUTBOX_KEY, pending().filter(function (r) { return r.id !== row.id; }));
        notify();
        flush();                                  // next one
      } else if (res.status >= 400 && res.status < 500) {
        // The server rejected the row itself (e.g. too long). Drop it so
        // it does not block the rest of the outbox.
        if (window.console) console.warn('[sync] row rejected', res.status);
        set(OUTBOX_KEY, pending().filter(function (r) { return r.id !== row.id; }));
        notify();
        flush();
      } else {
        notify();
      }
    }, function () { flushing = false; notify(); });
  }

  /* kind: 'pretest' | 'posttest' | 'exam' | 'project-team' | 'activity' */
  function submit(kind, data) {
    data = data || {};
    var row = {
      id: uuid(),
      course: COURSE,
      cohort: COHORT,
      kind: kind,
      item: data.item || null,
      name: data.name ? String(data.name).slice(0, 120) : null,
      team: data.team ? String(data.team).slice(0, 120) : null,
      score: typeof data.score === 'number' ? data.score : null,
      max: typeof data.max === 'number' ? data.max : null,
      answers: data.answers ? String(data.answers).slice(0, 200) : null,
      payload: data.payload || null,
      device: device(),
      client_at: new Date().toISOString()
    };
    var box = pending();
    box.push(row);
    set(OUTBOX_KEY, box);
    notify();
    flush();
    return row.id;
  }

  function onSync(fn) { listeners.push(fn); fn(pending().length); }

  if (typeof window !== 'undefined') {
    window.addEventListener('online', flush);
    setInterval(flush, 20000);
    setTimeout(flush, 500);
  }

  return {
    COHORT: COHORT,
    COURSE: COURSE,
    SB_URL: SB_URL,
    SB_KEY: SB_KEY,
    submit: submit,
    flush: flush,
    pending: function () { return pending().length; },
    onSync: onSync,
    set: set,
    get: get,
    remove: remove,
    saveScore: saveScore,
    clearScore: clearScore,
    getScore: getScore,
    allScores: allScores,
    reset: reset
  };
})();
