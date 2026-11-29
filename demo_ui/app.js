/* ANTICIPATE · live demo of the AgentX engine.
   Talks only to demo_ui/server.py (local tools.search, backend="local").
   Nothing here decides what the answer is: the product on show is the agent's commit /
   finish() result. Before a search has run, cards are labelled as a catalogue preview. */
(function () {
  'use strict';

  var SLOTS = ['category', 'colour', 'size', 'brand', 'max_price'];
  var SLOT_LABEL = { category: 'Category', colour: 'Colour', size: 'Size', brand: 'Brand', max_price: 'Max Price' };
  var SLOT_ICON = { category: 'i-grid', colour: 'i-colour', size: 'i-size', brand: 'i-tag', max_price: 'i-price' };
  var HERO_NAMES = { plain: 'Plain request', mid_reversal: 'Mid-sentence reversal', late_price: 'Late price constraint', hinglish: 'Hinglish code-mixed' };
  var BASE_DELAY_MS = 700;
  var SPEEDS = [{ label: '1x', mult: 1 }, { label: '0.5x', mult: 2 }, { label: '2x', mult: 0.5 }];
  var STREAM_BARS = 9;
  var SVG_NS = 'http://www.w3.org/2000/svg';

  var $ = function (id) { return document.getElementById(id); };

  var S = {
    catalogue: [], byId: {}, scenarios: {}, boot: null, photos: null,
    scenario: null, words: [], injected: {}, mutated: false,
    mode: 'idle',               // idle | ready | playing | paused | finished
    finishing: false, busy: false, timer: null, speedIdx: 0, epoch: 0,
    pos: 0, session: null, steps: [], last: null,
    wordMeta: [], runs: {}, prevNegated: {}, prevInCorrection: false,
    commitStep: null, winnerId: null, finish: null, picked: null,
    maxWasted: 2, customSeq: 0, activeSlot: null, shownSlots: {}, shownCards: {}
  };

  /* ───────────── helpers ───────────── */
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function icon(id) {
    var s = document.createElementNS(SVG_NS, 'svg'), u = document.createElementNS(SVG_NS, 'use');
    s.setAttribute('class', 'ic'); u.setAttribute('href', '#' + id); s.appendChild(u);
    return s;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function cap(s) { return String(s).replace(/(^|\s)([a-z])/g, function (m, a, b) { return a + b.toUpperCase(); }); }
  function has(v) { return v !== null && v !== undefined; }
  function fmtPrice(n) { return '₹' + Number(n).toLocaleString('en-IN'); }
  function cleanTok(w) { return String(w).toLowerCase().replace(/[^a-z0-9₹']/g, ''); }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }
  function stripCue(w) { return String(w).replace(/[.,!?]+$/, ''); }

  function api(path, body) {
    var opt = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return fetch(path, opt).then(function (r) {
      if (!r.ok) throw new Error(path + ' → HTTP ' + r.status);
      return r.json();
    });
  }

  /* Real photographs (photos/manifest.json, or image_url on a catalogue row) win over drawn art. */
  function photoOf(it) {
    if (it.image_url || it.image) return it.image_url || it.image;
    var m = S.photos;
    if (!m) return null;
    var l = (m.by_product && m.by_product[it.product_id]) ||
      (m.by_category_colour && m.by_category_colour[it.category + '|' + it.colour]) ||
      (m.by_category && m.by_category[it.category]);
    return l && l.length ? l[0] : null;
  }
  function artFor(it) {
    var box = el('div', 'card-art'), src = photoOf(it);
    if (src) { var img = document.createElement('img'); img.src = src; img.alt = it.title; box.appendChild(img); }
    else box.innerHTML = window.ProductArt.svg(it, 'front', { card: true });
    return box;
  }

  /* ───────────── window scaling + health ───────────── */
  function fit() {
    var s = Math.min((window.innerWidth - 40) / 1764, (window.innerHeight - 40) / 1010);
    document.documentElement.style.setProperty('--scale', String(s));
  }
  function health() {
    fetch('/api/health', { cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error(); setOnline(true); })
      .catch(function () { setOnline(false); });
  }
  function setOnline(ok) {
    $('system').className = 'system ' + (ok ? 'is-online' : 'is-offline');
    $('systemText').textContent = ok ? 'System Online' : 'System Offline';
  }

  /* ───────────── boot ───────────── */
  function boot() {
    fit(); window.addEventListener('resize', fit);
    health(); setInterval(health, 5000);
    renderStream(); renderSlots(null);
    var photos = fetch('photos/manifest.json').then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    Promise.all([api('/api/bootstrap'), api('/api/catalogue'), photos]).then(function (res) {
      S.boot = res[0];
      S.catalogue = res[1].items || [];
      S.photos = res[2];
      S.catalogue.forEach(function (it) { S.byId[it.product_id] = it; });
      buildScenarios();
      wire();
      fullRender();
      $('queryInput').focus();
    }).catch(function (e) {
      setBanner('bad', 'Offline', 'Could not reach the demo server: ' + e.message);
    });
  }

  function buildScenarios() {
    var wrap = $('presets');
    (S.boot.heroes || []).forEach(function (h) {
      S.scenarios['hero:' + h.key] = scenarioFrom(h, h.key);
      var b = el('button', 'menu-item', HERO_NAMES[h.key] || h.label);
      b.type = 'button'; b.dataset.key = h.key;
      b.appendChild(el('small', '', h.subtitle || ''));
      b.addEventListener('click', function () { closeMenus(); loadScenario(S.scenarios['hero:' + h.key], true); });
      wrap.appendChild(b);
    });
    var sel = $('requestPicker');
    (S.boot.groups || []).forEach(function (g) {
      if (!g.scenarios || !g.scenarios.length) return;
      var og = document.createElement('optgroup');
      og.label = g.label;
      g.scenarios.forEach(function (sc, i) {
        var key = g.key + ':' + i;
        S.scenarios[key] = scenarioFrom(sc, null);
        var op = el('option', '', sc.label); op.value = key; og.appendChild(op);
      });
      sel.appendChild(og);
    });
  }
  function scenarioFrom(raw, heroKey) {
    return { id: raw.id, text: raw.text, words: raw.words.slice(), target: raw.target || null, source: raw.source, tags: raw.tags || [], heroKey: heroKey };
  }

  /* ───────────── wiring ───────────── */
  function closeMenus(except) {
    [['btnExamples', 'menuExamples'], ['btnMore', 'menuMore']].forEach(function (m) {
      if (m[1] === except) return;
      $(m[1]).hidden = true; $(m[0]).setAttribute('aria-expanded', 'false');
    });
  }
  function wireMenu(btn, menu) {
    $(btn).addEventListener('click', function (e) {
      e.stopPropagation(); closeMenus(menu);
      $(menu).hidden = !$(menu).hidden;
      $(btn).setAttribute('aria-expanded', String(!$(menu).hidden));
    });
    $(menu).addEventListener('click', function (e) { e.stopPropagation(); });
  }

  function wire() {
    wireMenu('btnExamples', 'menuExamples'); wireMenu('btnMore', 'menuMore');
    document.addEventListener('click', function () { closeMenus(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { closeMenus(); toggleDrawer(false); } });
    $('btnPlay').addEventListener('click', onPlayClick);
    $('btnStep').addEventListener('click', onStepClick);
    $('btnReset').addEventListener('click', onResetClick);
    $('btnSpeed').addEventListener('click', function () {
      S.speedIdx = (S.speedIdx + 1) % SPEEDS.length;
      $('btnSpeed').textContent = SPEEDS[S.speedIdx].label;
    });
    $('queryInput').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); startCustomFromInput(); } });
    $('queryInput').addEventListener('input', syncControls);
    var stage = $('queryStage');
    stage.addEventListener('click', enterEditMode);
    stage.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); enterEditMode(); } });
    $('requestPicker').addEventListener('change', function (e) {
      var sc = S.scenarios[e.target.value];
      if (sc) { closeMenus(); loadScenario(sc, true); }
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-inject]'), function (b) {
      b.addEventListener('click', function () { injectWords(b.getAttribute('data-inject')); });
    });
    Array.prototype.forEach.call(document.querySelectorAll('.nav-item'), function (b) {
      b.addEventListener('click', function () { showView(b.dataset.view, b.textContent.trim()); });
    });
    $('traceToggle').addEventListener('click', function () { closeMenus(); toggleDrawer(); });
    $('drawerClose').addEventListener('click', function () { toggleDrawer(false); });
  }

  function showView(view, label) {
    Array.prototype.forEach.call(document.querySelectorAll('.nav-item'), function (b) { b.classList.toggle('is-active', b.dataset.view === view); });
    $('view-search').hidden = view !== 'search';
    $('view-other').hidden = view === 'search';
    $('otherTitle').textContent = label;
  }

  function toggleDrawer(force) {
    var d = $('drawer');
    var open = force === undefined ? d.hidden : force;
    d.hidden = !open;
    $('traceToggle').textContent = open ? 'Hide raw trace' : 'Show raw trace';
  }

  /* ───────────── scenario loading ───────────── */
  function resetSession() {
    S.epoch += 1;
    clearTimeout(S.timer); S.timer = null;
    S.session = null; S.pos = 0; S.steps = []; S.last = null;
    S.wordMeta = []; S.runs = {}; S.prevNegated = {}; S.prevInCorrection = false;
    S.commitStep = null; S.winnerId = null; S.finish = null; S.picked = null;
    S.finishing = false; S.busy = false; S.mutated = false; S.injected = {};
    S.activeSlot = null; S.shownSlots = {}; S.shownCards = {};
    S.words = S.scenario ? S.scenario.words.slice() : [];
    clear($('traceBody'));
    $('trapNote').textContent = 'Change your mind';
    var dl = $('downloadLog');
    dl.classList.add('is-disabled'); dl.setAttribute('href', '#');
  }

  function markPreset(key) {
    Array.prototype.forEach.call(document.querySelectorAll('#presets .menu-item'), function (b) {
      b.classList.toggle('is-active', !!key && b.dataset.key === key);
    });
  }

  function loadScenario(sc, autoplay) {
    S.scenario = sc;
    resetSession();
    S.mode = 'ready';
    $('queryInput').value = sc.text;
    if (sc.heroKey) $('requestPicker').value = '';
    markPreset(sc.heroKey);
    fullRender();
    if (autoplay) play();
  }

  function startCustomFromInput() {
    var text = $('queryInput').value.trim();
    if (!text) { setBanner('listening', 'Listening', 'Type a request first, e.g. “black running shoes size 9 under 4000 please”.'); return; }
    S.customSeq += 1;
    S.scenario = { id: 'custom-' + String(S.customSeq).padStart(4, '0'), text: text, words: text.split(/\s+/), target: null, source: 'custom', tags: [], heroKey: null };
    markPreset(null);
    $('requestPicker').value = '';
    resetSession();
    S.mode = 'ready';
    fullRender();
    play();
  }

  function enterEditMode() {
    if (S.mode !== 'ready' && S.mode !== 'finished') return;
    var text = S.scenario ? S.scenario.text : '';
    resetSession();
    S.mode = 'idle';
    $('queryInput').value = text;
    fullRender();
    var inp = $('queryInput');
    inp.focus(); inp.select();
  }

  function fullRender() {
    renderQuery(); renderStream(); renderSlots(null); renderResults(null); syncControls();
    if (S.mode === 'ready' && S.scenario) setBanner('listening', 'Ready', 'Press send to stream this request one word at a time.');
    else if (S.mode === 'idle') setBanner('listening', 'Listening', 'Pick an example or describe what you want.');
  }

  /* ───────────── playback ───────────── */
  function onPlayClick() {
    if (S.mode === 'playing') { pause(); return; }
    if (S.mode === 'finished') { var sc = S.scenario; resetSession(); S.scenario = sc; S.words = sc.words.slice(); S.mode = 'ready'; fullRender(); play(); return; }
    if (S.mode === 'idle') { startCustomFromInput(); return; }
    play();
  }
  function onStepClick() {
    if (S.mode === 'idle') {
      if (!$('queryInput').value.trim()) return;
      startCustomFromInput(); pause(); return;
    }
    if (S.mode === 'ready' || S.mode === 'paused') { S.mode = 'paused'; syncControls(); stepOnce(); }
  }
  function onResetClick() {
    if (S.scenario) { resetSession(); S.mode = 'ready'; fullRender(); }
    else { $('queryInput').value = ''; fullRender(); }
  }
  function play() {
    if (S.mode === 'finished' || !S.scenario) return;
    S.mode = 'playing'; syncControls(); tick();
  }
  function pause() {
    clearTimeout(S.timer); S.timer = null;
    if (S.mode === 'playing') S.mode = 'paused';
    syncControls();
  }
  function tick() {
    stepOnce().then(function (committed) {
      if (S.mode !== 'playing') return;
      S.timer = setTimeout(tick, BASE_DELAY_MS * SPEEDS[S.speedIdx].mult + (committed ? 500 : 0));
    });
  }

  function ensureSession(epoch) {
    if (S.session) return Promise.resolve(S.session);
    return api('/api/session/start', { request_id: S.scenario.id, max_wasted_searches: S.maxWasted, target_id: S.scenario.target }).then(function (r) {
      var sess = { id: r.session_id, maxTotal: r.max_total_searches };
      if (epoch === S.epoch) {
        S.session = sess;
        var dl = $('downloadLog');
        dl.setAttribute('href', '/api/session/log?session_id=' + encodeURIComponent(r.session_id));
        dl.classList.remove('is-disabled');
      }
      return sess;
    });
  }

  /* Resolves to true when this word triggered a commit. */
  function stepOnce() {
    if (S.busy || S.finishing || S.mode === 'finished' || S.pos >= S.words.length) return Promise.resolve(false);
    S.busy = true;
    var epoch = S.epoch, idx = S.pos, word = S.words[idx];
    S.pos += 1;
    syncControls();
    return ensureSession(epoch).then(function (sess) {
      if (epoch !== S.epoch) throw new Error('stale');
      return api('/api/session/step', { session_id: sess.id, word: word, injected: !!S.injected[idx] });
    }).then(function (p) {
      if (epoch !== S.epoch) return false;
      S.steps.push(p); S.last = p;
      applyStep(p, idx);
      S.busy = false;
      if (S.pos >= S.words.length) return finishSession(epoch).then(function () { return !!p.commit; });
      syncControls();
      return !!p.commit;
    }).catch(function (e) {
      if (epoch !== S.epoch) return false;
      S.busy = false; S.finishing = false;
      if (S.mode === 'playing') S.mode = 'paused';
      syncControls();
      setBanner('bad', 'Error', e.message);
      return false;
    });
  }

  function finishSession(epoch) {
    S.finishing = true;
    syncControls();
    var sc = S.scenario;
    return api('/api/session/finish', { session_id: S.session.id, words: S.words, target_id: S.mutated ? null : sc.target, mutated: S.mutated }).then(function (f) {
      if (epoch !== S.epoch) return;
      f.noExact = !f.target_id && !S.catalogue.some(function (it) { return matches(it, f.final_slots || {}, {}); });
      S.finish = f; S.finishing = false; S.mode = 'finished';
      clearTimeout(S.timer); S.timer = null;
      S.winnerId = f.final_id || S.winnerId; S.picked = null;
      renderFinish(f);
      syncControls();
    }).catch(function (e) {
      if (epoch !== S.epoch) return;
      S.finishing = false; S.mode = 'paused'; syncControls();
      setBanner('bad', 'Error', e.message);
    });
  }

  /* ───────────── mid-stream injection ───────────── */
  function injectWords(text) {
    if (!S.scenario || S.finishing || (S.mode !== 'playing' && S.mode !== 'paused')) return;
    var ws = text.split(/\s+/), shifted = {};
    Object.keys(S.injected).forEach(function (k) {
      var i = parseInt(k, 10);
      shifted[i >= S.pos ? i + ws.length : i] = true;
    });
    S.injected = shifted;
    ws.forEach(function (w, i) { S.injected[S.pos + i] = true; });
    Array.prototype.splice.apply(S.words, [S.pos, 0].concat(ws));
    S.mutated = true;
    $('trapNote').textContent = 'Added after word ' + S.pos;
    $('trapNote').title = 'This run is now scored against the catalogue.';
    renderQuery();
    syncControls();
  }

  /* ───────────── per-step handling ───────────── */
  function isValueish(tok, slot, val) {
    if (!tok) return false;
    if (slot === 'size') return tok === 'size' || tok === 'uk' || tok === 'waist' || /^\d+$/.test(tok) || tok === String(val).toLowerCase();
    if (slot === 'max_price') return /^[\d,.₹k]+$/.test(tok) || tok === 'rs' || tok === 'rupees';
    return false;
  }

  function applyStep(p, idx) {
    var word = S.words[idx];
    var meta = { cue: false, struck: false, injected: !!S.injected[idx], commit: false };
    S.wordMeta[idx] = meta;
    var f = p.fuse || {}, tok = cleanTok(word);
    if (f.lexical_reversal_cue || (f.in_correction && !S.prevInCorrection) || tok === 'not' || tok === 'instead') meta.cue = true;
    S.prevInCorrection = !!f.in_correction;

    SLOTS.forEach(function (k) {
      var cur = {};
      (p.negated && p.negated[k] || []).forEach(function (v) { cur[v] = true; });
      var prev = S.prevNegated[k] || {};
      Object.keys(cur).forEach(function (v) { if (!prev[v]) meta.struck = true; });
      S.prevNegated[k] = cur;
    });
    (p.overridden_slots || []).forEach(function (ov) {
      var run = S.runs[ov.slot];
      if (run) run.forEach(function (i) { if (S.wordMeta[i]) S.wordMeta[i].struck = true; });
    });
    (p.changed_slots || []).forEach(function (k) {
      var val = p.slots[k];
      if (!has(val)) { delete S.runs[k]; return; }
      var run = [], vtxt = String(val).toLowerCase();
      if (k === 'size' || k === 'max_price') {
        var j = isValueish(tok, k, val) ? idx : idx - 1, guard = 0;
        while (j >= 0 && guard < 5 && isValueish(cleanTok(S.words[j]), k, val)) { run.unshift(j); j -= 1; guard += 1; }
        if (!run.length) run.push(idx);
      } else {
        run.push(idx);
        for (var q = idx - 1; q >= Math.max(0, idx - 2); q -= 1) {
          var t = cleanTok(S.words[q]);
          if (t && vtxt.indexOf(t) !== -1) run.unshift(q); else break;
        }
      }
      S.runs[k] = run;
      S.activeSlot = k;
    });
    if (p.commit) { meta.commit = true; S.commitStep = p.step; S.winnerId = p.commit; S.picked = null; }

    renderQuery(idx); renderStream(); renderSlots(p); renderResults(p);
    renderBannerFor(p);
    appendTraceRow(p);
  }

  /* ───────────── search bar ───────────── */
  function renderQuery(freshIdx) {
    var inp = $('queryInput'), stage = $('queryStage');
    $('searchbar').classList.toggle('is-holding', isDoubting(S.last) && S.mode !== 'finished');
    if (S.mode === 'idle' || !S.scenario) { inp.hidden = false; stage.hidden = true; return; }
    inp.hidden = true; stage.hidden = false;
    clear(stage);
    if (S.pos === 0) stage.appendChild(el('span', 'qplaceholder', 'Ready to stream ' + S.scenario.id + ' '));
    for (var i = 0; i < S.pos; i += 1) {
      var m = S.wordMeta[i] || { injected: !!S.injected[i] };
      var cls = 'qw' + (m.cue ? ' is-cue' : '') + (m.struck ? ' is-struck' : '') + (m.injected ? ' is-injected' : '') + (m.commit ? ' is-commit' : '') + (i === freshIdx ? ' fresh' : '');
      var w = el('span', cls, S.words[i]);
      if (m.injected) w.title = 'Added mid-stream';
      stage.appendChild(w);
      stage.appendChild(document.createTextNode(' '));
    }
    if (S.mode !== 'finished') stage.appendChild(el('span', 'qcursor'));
    fitQuery(stage);
  }

  /* Largest size at which the whole sentence still fits on one line; otherwise two lines. */
  function fitQuery(stage) {
    stage.classList.remove('is-long');
    var sizes = [46, 40, 35];
    for (var i = 0; i < sizes.length; i += 1) {
      stage.style.fontSize = sizes[i] + 'px';
      if (stage.scrollHeight <= sizes[i] * 1.6) return;
    }
    stage.style.fontSize = '';
    stage.classList.add('is-long');
    stage.scrollTop = stage.scrollHeight;
  }

  /* One bar per recent word; height follows the word's length. */
  function renderStream() {
    var host = $('stream');
    if (host.children.length !== STREAM_BARS) { clear(host); for (var k = 0; k < STREAM_BARS; k += 1) host.appendChild(el('i')); }
    var seen = S.words.slice(Math.max(0, S.pos - STREAM_BARS), S.pos);
    for (var i = 0; i < STREAM_BARS; i += 1) {
      var w = seen[i - (STREAM_BARS - seen.length)];
      var bar = host.children[i];
      bar.style.height = (w ? Math.min(64, 12 + cleanTok(w).length * 7) : 7) + 'px';
      bar.className = (w && i === STREAM_BARS - 1 && S.mode !== 'finished') ? 'is-new' : '';
    }
  }

  /* ───────────── status line ───────────── */
  function setBanner(kind, badge, text) {
    $('banner').className = 'status is-' + kind;
    $('bannerBadge').textContent = badge;
    $('bannerText').textContent = text;
    $('bannerText').title = text;
  }
  function wordsLeft(step) { return Math.max(0, S.words.length - step); }
  function isDoubting(p) { var f = p && p.fuse; return !!f && !!(f.in_correction || f.pending_negation || f.lexical_reversal_cue); }

  function renderBannerFor(p) {
    var f = p.fuse || {}, id = p.committed_id;
    if (id) {
      var left = wordsLeft(S.commitStep || p.step);
      if (p.gate_status === 'REVISED / HOLDING') setBanner('holding', 'Holding', 'A change arrived after the commit; the answer is re-checked at the last word.');
      else setBanner('locked', 'Committed early', id + ' committed with ' + plural(left, 'word') + ' still to come.');
      return;
    }
    if (f.in_correction || f.lexical_reversal_cue) {
      var cue = f.lexical_reversal_cue ? stripCue(p.word) : null;
      setBanner('holding', 'Correction', cue ? 'Heard “' + cue + '”. Waiting for the replacement value.' : 'Correction in progress. Waiting for the new value.');
    } else if (f.pending_negation) setBanner('holding', 'Exclusion', '“not…” heard. Excluding that value before any commit.');
    else if (f.price_pending) setBanner('holding', 'Holding', 'Budget phrase still open. Waiting for the number to finish.');
    else if (f.in_unfinished_modifier) setBanner('holding', 'Holding', 'Phrase still open' + (f.slot_hint ? ' (' + f.slot_hint + ')' : '') + '. Waiting for the next word.');
    else if (p.candidate_count === 1 && !p.truncated) setBanner('holding', 'Armed', 'One candidate (' + p.candidate_ids[0] + '). Waiting for a closing phrase before committing.');
    else if (p.candidate_count > 1) setBanner('listening', 'Listening', plural(p.candidate_count, 'candidate') + ' still match. Listening for the next filter.');
    else setBanner('listening', 'Listening', 'Collecting selective filters before spending a search.');
  }

  function renderFinish(f) {
    var hadCommit = f.commits && f.commits.length;
    if (f.noExact) setBanner('listening', 'No exact match', 'No product fits every filter. Closest candidate: ' + (f.final_id || 'none') + '.');
    else if (!f.correct) setBanner('bad', 'Missed', 'The final answer ' + (f.final_id || 'none') + ' did not match the target.');
    else if (f.wrong_commits) setBanner('bad', plural(f.wrong_commits, 'wrong commit'), 'A committed product turned out wrong; the final answer is correct.');
    else if (hadCommit && f.early_words > 0) setBanner('locked', 'Committed early', f.final_id + ' committed ' + plural(f.early_words, 'word') + ' early · 0 wrong commits.');
    else setBanner('listening', 'Answered at the end', 'No early commit was safe. Answered ' + (f.final_id || 'nothing') + ' once the request was complete.');
    renderQuery(); renderStream(); renderSlots(S.last); renderResults(S.last);
    appendFinishTraceRow(f);
  }

  /* ───────────── matching helpers ───────────── */
  function matches(item, slots, negated) {
    var checks = ['category', 'colour', 'size', 'brand'];
    for (var i = 0; i < checks.length; i += 1) {
      var k = checks[i], iv = String(item[k]).toLowerCase();
      if (has(slots[k]) && iv !== String(slots[k]).toLowerCase()) return false;
      var ng = (negated && negated[k]) || [];
      for (var j = 0; j < ng.length; j += 1) if (iv === String(ng[j]).toLowerCase()) return false;
    }
    if (has(slots.max_price) && item.price > slots.max_price) return false;
    return true;
  }
  function currentSlots(p) { return S.finish ? (S.finish.final_slots || {}) : (p ? p.slots : {}); }

  /* ───────────── intent slot cards ───────────── */
  function categoryIcon(c) {
    if (!c) return 'i-grid';
    if (/shoes|sneakers|sandals/.test(c)) return 'i-shoe';
    if (c === 'watches') return 'i-watch';
    if (c === 'headphones') return 'i-audio';
    if (c === 'backpacks' || c === 'wallets') return 'i-bag';
    return 'i-shirt';
  }
  function slotText(slot, v) {
    if (slot === 'max_price') return fmtPrice(v);
    if (slot === 'category' || slot === 'colour') return cap(v);
    return String(v);
  }

  function renderSlots(p) {
    var host = $('slots');
    var slots = currentSlots(p), neg = (p && p.negated) || {};
    clear(host);
    SLOTS.forEach(function (k) {
      var v = slots[k];
      var ovs = (p && p.overrides_by_slot && p.overrides_by_slot[k]) || [];
      var old = ovs.length ? ovs[ovs.length - 1].old_val : null;
      /* while a correction is open the target slot is not yet known, so none is highlighted */
      var card = el('div', 'slot' + (S.activeSlot === k && !S.finish && !isDoubting(p) ? ' is-active' : ''));
      card.dataset.slot = k;
      card.appendChild(icon(k === 'category' ? categoryIcon(v) : SLOT_ICON[k]));
      card.appendChild(el('div', 'slot-label', SLOT_LABEL[k]));
      var fresh = has(v) && S.shownSlots[k] !== v;
      var val = el('div', 'slot-value' + (has(v) ? '' : ' is-empty') + (fresh ? ' is-in' : ''), has(v) ? slotText(k, v) : '—');
      if (has(v)) val.title = slotText(k, v);
      card.appendChild(val);
      S.shownSlots[k] = v;
      if (has(old)) card.appendChild(el('div', 'slot-old', slotText(k, old)));
      if (neg[k] && neg[k].length) card.appendChild(el('div', 'slot-not', 'not ' + neg[k].join(', ')));
      host.appendChild(card);
    });
  }

  /* ───────────── live results ─────────────
     Agent candidates once the agent has them; otherwise an explicitly labelled
     catalogue preview computed in the browser from the current filters. */
  function resultSet(p) {
    var byIds = function (ids) { return ids.map(function (id) { return S.byId[id]; }).filter(Boolean); };
    var f = S.finish;
    if (f) {
      var final = f.final_id ? byIds([f.final_id]) : [];
      var rest = byIds(((p && p.candidate_ids) || []).filter(function (id) { return id !== f.final_id && p && matches(S.byId[id] || {}, f.final_slots || {}, p.negated); }));
      return { title: 'Final Result', sub: f.noExact ? 'No exact match · closest candidate' : plural(f.searches_used, 'search', 'searches') + ' · ' + plural(f.words_total, 'word'), items: final.concat(rest), badge: final.length ? 'Answer' : null, dot: 'is-locked' };
    }
    if (p && p.candidate_ids && p.candidate_ids.length) {
      var ids = p.candidate_ids.slice();
      if (S.winnerId) ids = [S.winnerId].concat(ids.filter(function (id) { return id !== S.winnerId; }));
      var n = p.candidate_count + (p.truncated ? '+' : '');
      return {
        title: 'Live Results', items: byIds(ids), dot: S.winnerId ? 'is-locked' : '',
        badge: S.winnerId ? 'Committed' : (p.candidate_count === 1 && !p.truncated ? 'Held' : null),
        sub: n + (p.candidate_count === 1 && !p.truncated ? ' candidate' : ' candidates') + ' · ' + (p.searched_this_step ? 'Searched on “' + stripCue(p.word) + '”' : 'From search ' + p.searches_used)
      };
    }
    var slots = currentSlots(p);
    var filled = SLOTS.some(function (k) { return has(slots[k]); }) || (p && SLOTS.some(function (k) { return (p.negated[k] || []).length; }));
    if (p && p.searches_used > 0 && !p.truncated && filled) return { title: 'Live Results', sub: '0 candidates for these filters', items: [], dot: '' };
    if (!filled) return { title: 'Live Results', sub: 'Waiting for intent · ' + S.catalogue.length.toLocaleString('en-IN') + ' products in catalogue', items: [], dot: 'is-idle', empty: true };
    var seen = {}, list = [];
    var all = S.catalogue.filter(function (it) { return matches(it, slots, p.negated); });
    var more = [];
    all.forEach(function (it) { if (!seen[it.title]) { seen[it.title] = true; list.push(it); } else more.push(it); });
    list = list.concat(more);
    return { title: 'Catalogue Preview', sub: plural(all.length, 'product') + ' match · no search yet', items: list, dot: 'is-idle' };
  }

  function renderResults(p) {
    var r = resultSet(p), host = $('cards');
    $('resultsTitle').textContent = r.title;
    $('resultsSub').textContent = r.sub;
    $('resultsDot').className = 'dot ' + (r.dot || '');
    clear(host);
    if (!r.items.length) {
      if (r.empty) for (var i = 0; i < 4; i += 1) host.appendChild(el('div', 'card is-empty'));
      else host.appendChild(el('p', 'cards-note', 'Nothing to show for these filters yet.'));
      S.shownCards = {};
      return;
    }
    var now = {};
    var selected = S.picked || (r.title === 'Catalogue Preview' ? null : r.items[0].product_id);
    r.items.slice(0, 4).forEach(function (it, i) {
      var id = it.product_id;
      var c = el('button', 'card' + (id === selected ? ' is-selected' : '') + (S.shownCards[id] ? '' : ' is-new'));
      c.type = 'button'; c.dataset.id = id; c.title = it.title + ' · ' + id;
      c.style.animationDelay = (i * 70) + 'ms';
      c.appendChild(artFor(it));
      var meta = el('span', 'card-meta');
      var twin = r.items.slice(0, 4).some(function (o) { return o !== it && o.title === it.title; });
      meta.appendChild(el('span', 'card-name', (twin && it.size ? 'Size ' + it.size + ' · ' : '') + it.title));
      meta.appendChild(el('span', 'card-price', fmtPrice(it.price)));
      c.appendChild(meta);
      if (i === 0 && r.badge) c.appendChild(el('span', 'card-badge', r.badge + ' · ' + id));
      c.addEventListener('click', function () { S.picked = id; renderResults(S.last); });
      host.appendChild(c);
      now[id] = true;
    });
    if (r.items.length === 1) host.appendChild(matchPanel(p, r.items[0]));
    S.shownCards = now;
  }

  /* With a single product on show, the free columns explain how it compares with each filter. */
  function matchPanel(p, it) {
    var box = el('div', 'match'), slots = currentSlots(p);
    var head = el('div', 'match-head');
    head.appendChild(el('b', '', it.title));
    head.appendChild(el('span', '', it.product_id + ' · ' + it.brand));
    box.appendChild(head);
    var list = el('ul', 'match-list');
    SLOTS.forEach(function (k) {
      var v = slots[k];
      var ok = has(v) && (k === 'max_price' ? it.price <= v : String(it[k]).toLowerCase() === String(v).toLowerCase());
      var li = el('li', !has(v) ? 'is-none' : (ok ? 'is-ok' : 'is-no'));
      li.appendChild(el('i', '', !has(v) ? '–' : (ok ? '✓' : '✕')));
      var text = !has(v) ? SLOT_LABEL[k] + ' not specified'
        : (k === 'max_price' ? fmtPrice(it.price) + (ok ? ' within ' : ' over ') + fmtPrice(v) : SLOT_LABEL[k] + ' ' + slotText(k, v) + (ok ? '' : ' (product: ' + (it[k] || 'n/a') + ')'));
      li.appendChild(el('span', '', text));
      list.appendChild(li);
    });
    box.appendChild(list);
    return box;
  }

  /* ───────────── raw trace ───────────── */
  function flag(text, cls) { return el('span', 'flag' + (cls ? ' ' + cls : ''), text); }
  function appendTraceRow(p) {
    var tr = el('tr', p.commit ? 'is-commit' : '');
    tr.appendChild(el('td', 'mono', String(p.step)));
    tr.appendChild(el('td', '', p.word));
    tr.appendChild(el('td', 'mono', p.latency_ms.toFixed(2) + ' ms'));
    var filt = SLOTS.filter(function (k) { return has(p.slots[k]); }).map(function (k) { return k + '=' + p.slots[k]; }).join('  ');
    tr.appendChild(el('td', 'mono', filt || '—'));
    var flags = el('td'), f = p.fuse || {};
    if (f.lexical_reversal_cue) flags.appendChild(flag('cue', 'red'));
    if (f.in_correction) flags.appendChild(flag('correction', 'red'));
    if (f.pending_negation) flags.appendChild(flag('negation', 'red'));
    if (f.price_pending) flags.appendChild(flag('price open'));
    if (f.in_unfinished_modifier) flags.appendChild(flag('phrase open'));
    if (f.in_closing_tail) flags.appendChild(flag('closing tail'));
    if (p.commit) flags.appendChild(flag('COMMIT ' + p.commit, 'white'));
    tr.appendChild(flags);
    var sc = el('td');
    if (p.searched_this_step) sc.appendChild(flag('search ' + p.searches_used + '/' + p.max_total_searches, 'red'));
    else if (p.cache_hit_this_step) sc.appendChild(flag('cache hit'));
    tr.appendChild(sc);
    tr.appendChild(el('td', 'mono', p.truncated ? p.candidate_count + '+' : String(p.candidate_count)));
    $('traceBody').appendChild(tr);
    var scroller = document.querySelector('.drawer-scroll');
    scroller.scrollTop = scroller.scrollHeight;
  }
  function appendFinishTraceRow(f) {
    var tr = el('tr');
    tr.appendChild(el('td', 'mono', '—'));
    tr.appendChild(el('td', '', 'finish()'));
    tr.appendChild(el('td', 'mono', f.finish_ms.toFixed(2) + ' ms'));
    tr.appendChild(el('td', 'mono', 'final=' + (f.final_id || 'none')));
    var flags = el('td');
    flags.appendChild(flag(f.correct ? 'correct' : 'incorrect', f.correct ? 'white' : 'red'));
    flags.appendChild(flag(f.wrong_commits + ' wrong commits', f.wrong_commits ? 'red' : ''));
    tr.appendChild(flags);
    var sc = el('td');
    if (f.finish_searched) sc.appendChild(flag('final search', 'red'));
    tr.appendChild(sc);
    tr.appendChild(el('td', 'mono', 'score ' + Number(f.score).toFixed(1)));
    $('traceBody').appendChild(tr);
  }

  /* ───────────── controls state ───────────── */
  function syncControls() {
    var playing = S.mode === 'playing';
    var label = playing ? 'Pause' : (S.mode === 'finished' ? 'Replay' : 'Play');
    $('btnPlay').setAttribute('aria-label', label); $('btnPlay').title = label;
    $('sendIcon').setAttribute('href', playing ? '#i-pause' : (S.mode === 'finished' ? '#i-replay' : '#i-send'));
    var hasText = !!$('queryInput').value.trim();
    var canStart = S.mode === 'idle' ? hasText : !!S.scenario;
    $('btnPlay').disabled = !canStart || S.finishing;
    $('btnStep').disabled = playing || S.mode === 'finished' || S.finishing || S.busy || (S.mode === 'idle' && !hasText);
    $('btnReset').disabled = S.mode === 'idle' && !hasText;
    var live = !S.finishing && (playing || S.mode === 'paused');
    Array.prototype.forEach.call(document.querySelectorAll('[data-inject]'), function (b) { b.disabled = !live; });
    var state = { idle: ['', 'Ready'], ready: ['', 'Ready'], playing: ['is-live', 'Live'], paused: ['is-paused', 'Paused'], finished: ['is-done', 'Done'] }[S.mode];
    $('livePill').className = 'pill live-pill ' + state[0];
    $('liveText').textContent = state[1];
    $('heading').textContent = S.mode === 'finished' ? 'Request complete'
      : (isDoubting(S.last) ? 'Intent changing…' : (S.winnerId ? 'Committed early' : 'Anticipating intent…'));
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
