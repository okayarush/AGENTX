/* URBANXY storefront · live AgentX demo.
   Talks only to demo_ui/server.py (local tools.search, backend="local").
   Nothing here decides what the answer is: the product on show is the agent's commit /
   finish() result, and the baseline's is BaselineAgent's. */
(function () {
  'use strict';

  var SLOTS = ['category', 'colour', 'size', 'brand', 'max_price'];
  var HERO_NAMES = { plain: 'Plain request', mid_reversal: 'Mid-sentence reversal', late_price: 'Late price constraint', hinglish: 'Hinglish code-mixed' };
  var BASE_DELAY_MS = 700;
  var SPEEDS = [{ label: '1x', mult: 1 }, { label: '0.5x', mult: 2 }, { label: '2x', mult: 0.5 }];
  var HEART = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M12 21s-7-4.35-9.5-9A5.5 5.5 0 0 1 12 6.5 5.5 5.5 0 0 1 21.5 12c-2.5 4.65-9.5 9-9.5 9z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>';
  var VIEWS = ['front', 'back', 'fabric'];
  var VIEW_LABEL = { front: 'Front', back: 'Back', fabric: 'Fabric detail' };

  var $ = function (id) { return document.getElementById(id); };

  /* ───────────────────────── state ───────────────────────── */
  var S = {
    catalogue: [], byId: {}, scenarios: {}, boot: null, byTitle: {}, byBase: {}, photos: null,
    scenario: null, words: [], injected: {}, mutated: false,
    mode: 'idle',               // idle | ready | playing | paused | finished
    finishing: false, busy: false, timer: null, speedIdx: 0, epoch: 0,
    pos: 0, session: null, steps: [], last: null,
    wordMeta: [], runs: {}, prevNegated: {}, prevInCorrection: false,
    commitStep: null, winnerId: null, finish: null, view: 'ours',
    thumb: 0, shownId: null, moreKey: null, prevApplied: {},
    wish: {}, cart: 0, customSeq: 0, cacheTimer: null, cacheHit: false
  };

  /* ───────────────────────── helpers ───────────────────────── */
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function cap(s) { s = String(s); return s.charAt(0).toUpperCase() + s.slice(1); }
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

  /* Real photographs (photos/manifest.json, or image_url on a catalogue row) win over generated art. */
  function photoList(it) {
    if (it.image_url || it.image) return [it.image_url || it.image];
    var m = S.photos;
    if (!m) return null;
    var l = (m.by_product && m.by_product[it.product_id]) ||
      (m.by_category_colour && m.by_category_colour[it.category + '|' + it.colour]) ||
      (m.by_category && m.by_category[it.category]);
    return l && l.length ? l : null;
  }
  function viewCount(it) { var l = photoList(it); return l ? Math.min(l.length, 5) : VIEWS.length; }
  function viewLabel(it, i) { return photoList(it) ? 'Photo ' + (i + 1) : VIEW_LABEL[VIEWS[i]]; }
  function imgFor(it, i) {
    var box = document.createElement('div');
    box.style.cssText = 'width:100%;height:100%';
    var l = photoList(it);
    if (l && l[i]) {
      var img = document.createElement('img');
      img.src = l[i]; img.alt = it.title + ' — ' + (i + 1); img.loading = 'lazy';
      box.appendChild(img);
    } else {
      box.innerHTML = window.ProductArt.svg(it, VIEWS[i % VIEWS.length]);
    }
    return box;
  }

  /* ───────────────────────── boot ───────────────────────── */
  function boot() {
    var photos = fetch('photos/manifest.json').then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    Promise.all([api('/api/bootstrap'), api('/api/catalogue'), photos]).then(function (res) {
      S.boot = res[0];
      S.catalogue = res[1].items || [];
      S.photos = res[2];
      indexCatalogue();
      renderBenchmark();
      buildScenarios();
      wire();
      if (S.photos && S.photos.hero) {
        var hp = $('heroPhoto'), img = document.createElement('img');
        img.src = S.photos.hero; img.alt = ''; hp.appendChild(img); hp.hidden = false;
      }
      $('countFrom').textContent = S.catalogue.length.toLocaleString('en-IN');
      fullRender();
      $('queryInput').focus();
    }).catch(function (e) {
      setBanner('bad', 'Offline', 'Could not reach the demo server: ' + e.message);
    });
  }

  function indexCatalogue() {
    S.catalogue.forEach(function (it) {
      S.byId[it.product_id] = it;
      (S.byTitle[it.title] = S.byTitle[it.title] || []).push(it);
      var base = baseOf(it);
      (S.byBase[base] = S.byBase[base] || []).push(it);
    });
  }
  function baseOf(it) { return it.brand + '|' + it.category + '|' + String(it.title).replace(/,\s*[^,]+$/, ''); }

  function renderBenchmark() {
    var o = S.boot.scoreboard.ours, b = S.boot.scoreboard.baseline;
    $('benchScore').textContent = o.score.toFixed(1);
    $('benchAcc').textContent = (o.accuracy * 100).toFixed(0) + '%';
    $('benchWrong').textContent = String(o.wrong_commits);
    $('benchSearches').textContent = o.searches.toFixed(2);
    $('benchBaseScore').textContent = b.score.toFixed(1);
    $('benchBaseAcc').textContent = (b.accuracy * 100).toFixed(1) + '%';
  }

  function buildScenarios() {
    var wrap = $('presets');
    var n = 0;
    (S.boot.heroes || []).forEach(function (h) {
      n += 1;
      S.scenarios['hero:' + h.key] = scenarioFrom(h, h.key);
      var b = el('button', 'scene');
      b.type = 'button'; b.dataset.key = h.key; b.title = h.subtitle || '';
      b.appendChild(el('span', 'n', String(n)));
      b.appendChild(document.createTextNode(HERO_NAMES[h.key] || h.label));
      b.addEventListener('click', function () { loadScenario(S.scenarios['hero:' + h.key], true); });
      wrap.appendChild(b);
    });
    var pick = el('label', 'scene-pick');
    pick.appendChild(el('span', 'n', '5'));
    pick.firstChild.style.cssText = 'color:#6f6f6f;margin-right:6px;font-size:13.5px';
    var sel = document.createElement('select');
    sel.id = 'requestPicker';
    sel.setAttribute('aria-label', 'Any request from dev.jsonl or trap_test.py');
    var first = document.createElement('option');
    first.value = ''; first.textContent = 'Any request…';
    sel.appendChild(first);
    (S.boot.groups || []).forEach(function (g) {
      if (!g.scenarios || !g.scenarios.length) return;
      var og = document.createElement('optgroup');
      og.label = g.label;
      g.scenarios.forEach(function (sc, i) {
        var key = g.key + ':' + i;
        S.scenarios[key] = scenarioFrom(sc, null);
        var op = document.createElement('option');
        op.value = key; op.textContent = sc.label;
        og.appendChild(op);
      });
      sel.appendChild(og);
    });
    pick.appendChild(sel);
    wrap.appendChild(pick);
  }

  function scenarioFrom(raw, heroKey) {
    return { id: raw.id, text: raw.text, words: raw.words.slice(), target: raw.target || null, source: raw.source, tags: raw.tags || [], heroKey: heroKey };
  }

  /* ───────────────────────── wiring ───────────────────────── */
  function wire() {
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
      if (sc) loadScenario(sc, true);
    });
    $('maxWasted').addEventListener('change', function () {
      if (S.scenario) { resetSession(); S.mode = 'ready'; fullRender(); } else renderIntel(null);
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-inject]'), function (b) {
      b.addEventListener('click', function () { injectWords(b.getAttribute('data-inject')); });
    });
    $('traceToggle').addEventListener('click', function () { toggleDrawer(); });
    $('drawerClose').addEventListener('click', function () { toggleDrawer(false); });
    $('tabOurs').addEventListener('click', function () { setView('ours'); });
    $('tabBase').addEventListener('click', function () { setView('base'); });
    $('navSearch').addEventListener('click', function () {
      if (S.mode === 'ready' || S.mode === 'finished') enterEditMode();
      else if (S.mode === 'idle') $('queryInput').focus();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    $('navWish').addEventListener('click', function () { $('moreTrack').scrollIntoView({ behavior: 'smooth', block: 'center' }); });
    $('navCart').addEventListener('click', function () { $('productStage').scrollIntoView({ behavior: 'smooth', block: 'start' }); });
    $('moreLeft').addEventListener('click', function () { $('moreTrack').scrollBy({ left: -520, behavior: 'smooth' }); });
    $('moreRight').addEventListener('click', function () { $('moreTrack').scrollBy({ left: 520, behavior: 'smooth' }); });
  }

  function toggleDrawer(force) {
    var d = $('drawer');
    var open = force === undefined ? d.hidden : force;
    d.hidden = !open;
    $('traceToggle').textContent = open ? 'Hide raw trace' : 'Show raw trace';
    $('traceToggle').classList.toggle('is-active', open);
    $('traceToggle').setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function setView(v) {
    if (v === 'base' && !S.finish) return;
    S.view = v; S.thumb = 0;
    updateTabs();
    renderCenter(S.last);
    renderIntel(S.last);
    renderMore();
  }

  /* ───────────────────────── scenario loading ───────────────────────── */
  function maxWasted() { return parseInt($('maxWasted').value, 10) || 0; }

  function resetSession() {
    S.epoch += 1;
    clearTimeout(S.timer); S.timer = null;
    S.session = null; S.pos = 0; S.steps = []; S.last = null;
    S.wordMeta = []; S.runs = {}; S.prevNegated = {}; S.prevInCorrection = false;
    S.commitStep = null; S.winnerId = null; S.finish = null; S.view = 'ours';
    S.finishing = false; S.busy = false; S.mutated = false; S.injected = {};
    S.thumb = 0; S.shownId = null; S.cacheHit = false; S.prevApplied = {};
    S.words = S.scenario ? S.scenario.words.slice() : [];
    clear($('traceBody'));
    $('trapNote').textContent = '';
    var dl = $('downloadLog');
    dl.classList.add('is-disabled'); dl.setAttribute('href', '#');
  }

  function loadScenario(sc, autoplay) {
    S.scenario = sc;
    resetSession();
    S.mode = 'ready';
    $('queryInput').value = sc.text;
    if (sc.heroKey) $('requestPicker').value = '';
    Array.prototype.forEach.call(document.querySelectorAll('.scene'), function (b) {
      b.classList.toggle('is-active', !!sc.heroKey && b.dataset.key === sc.heroKey);
    });
    fullRender();
    if (autoplay) play();
  }

  function startCustomFromInput() {
    var text = $('queryInput').value.trim();
    if (!text) { setBanner('listening', 'Listening', 'Type a request first, e.g. “black running shoes size 9 under 3000 please”.'); return; }
    S.customSeq += 1;
    S.scenario = { id: 'custom-' + String(S.customSeq).padStart(4, '0'), text: text, words: text.split(/\s+/), target: null, source: 'custom', tags: [], heroKey: null };
    Array.prototype.forEach.call(document.querySelectorAll('.scene'), function (b) { b.classList.remove('is-active'); });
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
    renderStage();
    renderApplied(null);
    renderCenter(null);
    renderIntel(null);
    renderMore();
    syncControls();
    updateTabs();
    if (S.mode === 'ready' && S.scenario) setBanner('listening', 'Ready', 'Press Play to stream this request one word at a time.');
    else if (S.mode === 'idle') setBanner('listening', 'Listening', 'Pick an example or describe what you want, then press Play.');
  }

  /* ───────────────────────── playback ───────────────────────── */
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
    return api('/api/session/start', { request_id: S.scenario.id, max_wasted_searches: maxWasted(), target_id: S.scenario.target }).then(function (r) {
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
    var epoch = S.epoch;
    var idx = S.pos;
    var word = S.words[idx];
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
      S.winnerId = f.final_id || S.winnerId;
      S.view = 'ours'; S.thumb = 0;
      renderFinish(f);
      syncControls();
    }).catch(function (e) {
      if (epoch !== S.epoch) return;
      S.finishing = false; S.mode = 'paused'; syncControls();
      setBanner('bad', 'Error', e.message);
    });
  }

  /* ───────────────────────── mid-stream injection ───────────────────────── */
  function injectWords(text) {
    if (!S.scenario || S.finishing || (S.mode !== 'playing' && S.mode !== 'paused')) return;
    var ws = text.split(/\s+/);
    var shifted = {};
    Object.keys(S.injected).forEach(function (k) {
      var i = parseInt(k, 10);
      shifted[i >= S.pos ? i + ws.length : i] = true;
    });
    S.injected = shifted;
    ws.forEach(function (w, i) { S.injected[S.pos + i] = true; });
    Array.prototype.splice.apply(S.words, [S.pos, 0].concat(ws));
    S.mutated = true;
    $('trapNote').textContent = 'Added “' + text + '” after word ' + S.pos + ' — this run is now scored against the catalogue.';
    renderStage();
    syncControls();
  }

  /* ───────────────────────── per-step handling ───────────────────────── */
  function isValueish(tok, slot, val) {
    if (!tok) return false;
    if (slot === 'size') return tok === 'size' || tok === 'uk' || tok === 'waist' || /^\d+$/.test(tok) || tok === String(val).toLowerCase();
    if (slot === 'max_price') return /^[\d,.₹k]+$/.test(tok) || tok === 'rs' || tok === 'rupees';
    return false;
  }

  function applyStep(p, idx) {
    var word = S.words[idx];
    var meta = { text: word, cue: false, struck: false, injected: !!S.injected[idx], commit: false };
    S.wordMeta[idx] = meta;
    var f = p.fuse || {};
    var tok = cleanTok(word);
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
      if (val === null || val === undefined) { delete S.runs[k]; return; }
      var run = [];
      var vtxt = String(val).toLowerCase();
      if (k === 'size' || k === 'max_price') {
        var j = isValueish(tok, k, val) ? idx : idx - 1;
        var guard = 0;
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
    });
    if (p.commit) { meta.commit = true; S.commitStep = p.step; S.winnerId = p.commit; }

    S.cacheHit = !!p.cache_hit_this_step;
    clearTimeout(S.cacheTimer);
    if (S.cacheHit) S.cacheTimer = setTimeout(function () { S.cacheHit = false; renderIntel(S.last); }, 1600);

    renderStage(idx);
    renderApplied(p);
    renderCenter(p);
    renderIntel(p);
    renderMore();
    renderBannerFor(p);
    appendTraceRow(p);
  }

  /* ───────────────────────── search bar stage ───────────────────────── */
  function renderStage(freshIdx) {
    var inp = $('queryInput'), stage = $('queryStage');
    if (S.mode === 'idle' || !S.scenario) { inp.hidden = false; stage.hidden = true; return; }
    inp.hidden = true; stage.hidden = false;
    clear(stage);
    if (S.pos === 0) {
      var ph = el('span', 'qplaceholder');
      ph.appendChild(document.createTextNode('Press Play to stream '));
      ph.appendChild(el('span', 'mono', S.scenario.id));
      ph.appendChild(document.createTextNode(' word by word'));
      stage.appendChild(ph);
      stage.appendChild(el('span', 'qcursor'));
      return;
    }
    for (var i = 0; i < S.pos; i += 1) {
      var m = S.wordMeta[i];
      if (!m) continue;
      var cls = 'qw' + (m.cue ? ' is-cue' : '') + (m.struck ? ' is-struck' : '') + (m.injected ? ' is-injected' : '') + (m.commit ? ' is-commit' : '') + (i === freshIdx ? ' fresh' : '');
      var w = el('span', cls, m.text);
      if (m.injected) w.title = 'Added mid-stream';
      stage.appendChild(w);
    }
    stage.appendChild(el('span', 'qcursor' + (S.mode === 'finished' ? ' is-done' : '')));
  }

  /* ───────────────────────── status line ───────────────────────── */
  function setBanner(kind, badge, text) {
    $('banner').className = 'status is-' + kind;
    $('bannerBadge').textContent = badge;
    $('bannerText').textContent = text;
  }
  function wordsLeft(step) { return Math.max(0, S.words.length - step); }

  function renderBannerFor(p) {
    var f = p.fuse || {};
    var id = p.committed_id;
    if (id) {
      var left = wordsLeft(S.commitStep || p.step);
      if (p.gate_status === 'REVISED / HOLDING') setBanner('holding', 'Holding — revision after lock', 'A change arrived after the lock; the final answer will be re-checked at the last word.');
      else setBanner('locked', 'Locked early — saved ' + plural(left, 'word'), 'Committed ' + id + ' ' + plural(left, 'word') + ' before the end with 0 wrong commits.');
      return;
    }
    if (f.in_correction || f.lexical_reversal_cue) {
      var cue = f.lexical_reversal_cue ? stripCue(p.word) : null;
      setBanner('holding', 'Holding — change of mind', cue ? 'Heard “' + cue + '” — waiting for the replacement value.' : 'Correction in progress — waiting for the new value.');
    } else if (f.pending_negation) setBanner('holding', 'Holding — exclusion', '“not…” heard — excluding that value before any commit.');
    else if (f.price_pending) setBanner('holding', 'Holding — price open', 'Budget phrase still open — waiting for the number to finish.');
    else if (f.in_unfinished_modifier) setBanner('holding', 'Holding — phrase open', 'Multi-word phrase still open' + (f.slot_hint ? ' (' + f.slot_hint + ')' : '') + ' — waiting for the next word.');
    else if (p.candidate_count === 1 && !p.truncated) setBanner('holding', 'Holding — awaiting closing phrase', 'One product left (' + p.candidate_ids[0] + ') — waiting for “for my dad”, “please” or similar before locking.');
    else if (p.candidate_count > 1) setBanner('listening', 'Listening', plural(p.candidate_count, 'product') + ' still match — listening for the next filter.');
    else setBanner('listening', 'Listening', 'Collecting category, colour and size before spending a search.');
  }

  /* ───────────────────────── matching helpers ───────────────────────── */
  function matches(item, slots, negated) {
    var checks = ['category', 'colour', 'size', 'brand'];
    for (var i = 0; i < checks.length; i += 1) {
      var k = checks[i], iv = String(item[k]).toLowerCase();
      if (slots[k] !== null && slots[k] !== undefined && iv !== String(slots[k]).toLowerCase()) return false;
      var ng = (negated && negated[k]) || [];
      for (var j = 0; j < ng.length; j += 1) if (iv === String(ng[j]).toLowerCase()) return false;
    }
    if (slots.max_price !== null && slots.max_price !== undefined && item.price > slots.max_price) return false;
    return true;
  }
  function currentSlots(p) { return S.finish ? (S.finish.final_slots || {}) : (p ? p.slots : {}); }
  function currentNegated(p) { return p ? (p.negated || {}) : {}; }
  function lastOverride(p, slot) {
    var ovs = (p && p.overrides_by_slot && p.overrides_by_slot[slot]) || [];
    return ovs.length ? ovs[ovs.length - 1] : null;
  }

  /* ───────────────────────── applied filters (what the agent understood) ───────────────────────── */
  function slotText(slot, v) {
    if (slot === 'size') return 'Size ' + v;
    if (slot === 'max_price') return '≤ ' + fmtPrice(v);
    return cap(v);
  }

  function renderApplied(p) {
    var host = $('applied');
    clear(host);
    var slots = currentSlots(p), neg = currentNegated(p);
    var any = false;
    SLOTS.forEach(function (slot) {
      var val = slots[slot];
      var has = val !== null && val !== undefined;
      var ov = lastOverride(p, slot);
      var oldVal = ov && ov.old_val !== null && ov.old_val !== undefined ? ov.old_val : null;
      if (has || oldVal !== null) {
        any = true;
        var changed = has && S.prevApplied[slot] !== undefined && S.prevApplied[slot] !== val && !S.finish;
        var c = el('span', 'chip' + (changed ? ' is-changed' : ''));
        if (oldVal !== null) { c.appendChild(el('s', '', slotText(slot, oldVal))); c.appendChild(el('span', 'arrow-s', '→')); }
        if (slot === 'colour' && has) { var sw = el('span', 'sw'); sw.style.background = window.ProductArt.hex(val); c.appendChild(sw); }
        c.appendChild(document.createTextNode(has ? slotText(slot, val) : '…'));
        host.appendChild(c);
      }
      S.prevApplied[slot] = p ? val : undefined;
    });
    ['category', 'colour', 'brand', 'size'].forEach(function (k) {
      (neg[k] || []).forEach(function (n) { any = true; host.appendChild(el('span', 'chip is-not', 'Not ' + n)); });
    });
    if (!any) host.appendChild(el('span', 'applied-empty', 'Filters appear here as the request is understood.'));
  }

  /* ───────────────────────── product detail ───────────────────────── */
  function candidatesFirst(M, p) {
    if (!p || !p.candidate_ids || !p.candidate_ids.length) return M;
    var set = {};
    p.candidate_ids.forEach(function (id) { set[id] = true; });
    var first = M.filter(function (x) { return set[x.product_id]; });
    return first.length ? first.concat(M.filter(function (x) { return !set[x.product_id]; })) : M;
  }

  /* Which product is on show, and why. */
  function lead(p) {
    var f = S.finish;
    if (f) {
      if (S.view === 'base') {
        var bid = f.baseline && f.baseline.final_id;
        return { item: bid ? S.byId[bid] : null, status: 'baseline', ok: f.baseline.correct };
      }
      var it = f.final_id ? S.byId[f.final_id] : null;
      if (f.noExact) return { item: it, status: 'noexact' };
      if (!f.correct) return { item: it, status: 'miss' };
      if (f.wrong_commits) return { item: it, status: 'wrongcommit', n: f.wrong_commits };
      if (f.commits && f.commits.length) return { item: it, status: 'locked', early: f.early_words };
      return { item: it, status: 'final' };
    }
    if (S.winnerId && S.byId[S.winnerId]) {
      return { item: S.byId[S.winnerId], status: (p && p.gate_status === 'REVISED / HOLDING') ? 'revised' : 'lockedlive', left: wordsLeft(S.commitStep || (p ? p.step : 0)) };
    }
    if (p) {
      var M = S.catalogue.filter(function (it2) { return matches(it2, p.slots, p.negated); });
      if (M.length && M.length < S.catalogue.length) return { item: candidatesFirst(M, p)[0], status: 'live', n: M.length };
    }
    return { item: null, status: 'none' };
  }

  function lockline(L) {
    var f = S.finish, cls = '', text = '';
    switch (L.status) {
      case 'locked': cls = 'is-green'; text = (L.early > 0 ? 'Locked by AgentX ' + plural(L.early, 'word') + ' before the end' : 'Locked by AgentX at the last word') + ' · 0 wrong commits'; break;
      case 'lockedlive': cls = 'is-green'; text = 'Locked by AgentX · ' + plural(L.left, 'word') + ' still to come'; break;
      case 'revised': text = 'Locked — a revision arrived afterwards'; break;
      case 'final': text = 'Answered at the last word · no early commit was safe · 0 wrong commits'; break;
      case 'noexact': text = 'Closest match — no product fits every filter'; break;
      case 'miss': cls = 'is-red'; text = 'The final answer did not match the target' + (f && f.wrong_commits ? ' · ' + plural(f.wrong_commits, 'wrong commit') : ''); break;
      case 'wrongcommit': cls = 'is-red'; text = plural(L.n, 'wrong commit') + ' before the final answer'; break;
      case 'baseline': cls = L.ok ? '' : 'is-red'; text = 'Baseline answer · ' + (L.ok ? 'right' : 'wrong') + ' · never commits early'; break;
      case 'live': cls = 'is-purple'; text = 'Best match so far · ' + plural(L.n, 'product') + ' still match · not committed yet'; break;
      default: return null;
    }
    var row = el('div', 'lockline ' + cls);
    row.appendChild(el('span', 'dot'));
    row.appendChild(el('span', '', text));
    return row;
  }

  function variantsOf(it) {
    var list = S.byBase[baseOf(it)] || [it];
    var colours = [], sizes = [];
    list.forEach(function (v) { if (colours.indexOf(v.colour) === -1) colours.push(v.colour); });
    (S.byTitle[it.title] || [it]).forEach(function (v) { if (v.size && sizes.indexOf(v.size) === -1) sizes.push(v.size); });
    var order = ['XS', 'S', 'M', 'L', 'XL', 'XXL'];
    sizes.sort(function (a, b) {
      var ia = order.indexOf(a), ib = order.indexOf(b);
      return (ia !== -1 && ib !== -1) ? ia - ib : parseInt(a, 10) - parseInt(b, 10);
    });
    return { colours: colours, sizes: sizes };
  }

  function toggleWish(id) {
    if (S.wish[id]) delete S.wish[id]; else S.wish[id] = true;
    var n = Object.keys(S.wish).length;
    var dot = $('wishCount');
    dot.hidden = n === 0; dot.textContent = String(n);
    Array.prototype.forEach.call(document.querySelectorAll('[data-wish="' + id + '"]'), function (b) { b.classList.toggle('is-on', !!S.wish[id]); });
  }

  function renderCenter(p) {
    var slots = currentSlots(p);
    var M = S.catalogue.filter(function (it) { return matches(it, slots, currentNegated(p)); });
    $('countTo').textContent = M.length.toLocaleString('en-IN');
    var tag = $('sourceTag');
    if (!p) { tag.textContent = 'Local search'; tag.className = 'source'; }
    else if (p.searched_this_step) { tag.textContent = 'Local search · just ran'; tag.className = 'source is-search'; }
    else if (p.searches_used > 0) { tag.textContent = 'Cached results'; tag.className = 'source is-cache'; }
    else { tag.textContent = 'Local search · not yet needed'; tag.className = 'source'; }

    var stage = $('productStage');
    clear(stage);
    var L = lead(p);
    if (!L.item) { stage.appendChild(emptyState(L)); S.shownId = null; return; }

    var it = L.item;
    if (S.shownId !== it.product_id) { S.thumb = 0; S.shownId = it.product_id; }
    var nViews = viewCount(it);
    if (S.thumb >= nViews) S.thumb = 0;
    var v = variantsOf(it);

    var gal = el('div', 'gallery');
    var thumbs = el('div', 'thumbs');
    for (var i = 0; i < nViews; i += 1) {
      (function (i2) {
        var t = el('button', 'thumb' + (S.thumb === i2 ? ' is-on' : ''));
        t.type = 'button'; t.title = viewLabel(it, i2); t.setAttribute('aria-label', viewLabel(it, i2));
        t.appendChild(imgFor(it, i2));
        t.addEventListener('click', function () { S.thumb = i2; renderCenter(S.last); });
        thumbs.appendChild(t);
      })(i);
    }
    gal.appendChild(thumbs);
    var main = el('div', 'stage-img');
    main.appendChild(imgFor(it, S.thumb));
    main.title = viewLabel(it, S.thumb);
    gal.appendChild(main);
    stage.appendChild(gal);

    var d = el('div', 'info');
    var ll = lockline(L);
    if (ll) d.appendChild(ll);
    d.appendChild(el('div', 'brandline', it.brand + ' · ' + cap(it.category)));
    d.appendChild(el('h2', 'ptitle', it.title));
    d.appendChild(el('div', 'sku', it.product_id));
    d.appendChild(el('div', 'price', fmtPrice(it.price)));

    var cl = el('div', 'opt-label');
    cl.appendChild(el('span', '', 'Colour'));
    cl.appendChild(el('b', '', cap(it.colour)));
    d.appendChild(cl);
    var cr = el('div', 'vrow');
    v.colours.forEach(function (c) {
      var s = el('span', 'vsw' + (c === it.colour ? ' is-on' : ''));
      s.style.background = window.ProductArt.hex(c); s.title = cap(c);
      cr.appendChild(s);
    });
    d.appendChild(cr);

    if (v.sizes.length) {
      var sl = el('div', 'opt-label');
      sl.appendChild(el('span', '', 'Size'));
      sl.appendChild(el('b', '', it.size || ''));
      d.appendChild(sl);
      var sr = el('div', 'vrow');
      v.sizes.forEach(function (s) { sr.appendChild(el('span', 'vsize' + (s === it.size ? ' is-on' : ''), s)); });
      d.appendChild(sr);
    }

    if (it.description) d.appendChild(el('p', 'pdesc', it.description));

    var cta = el('div', 'cta');
    var add = el('button', 'btn-bag', 'Add to bag');
    add.type = 'button';
    add.addEventListener('click', function () {
      S.cart += 1;
      var dot = $('cartCount'); dot.hidden = false; dot.textContent = String(S.cart);
      add.textContent = 'Added';
      setTimeout(function () { add.textContent = 'Add to bag'; }, 1200);
    });
    cta.appendChild(add);
    var heart = el('button', 'btn-heart' + (S.wish[it.product_id] ? ' is-on' : ''));
    heart.type = 'button'; heart.setAttribute('aria-label', 'Add to wishlist'); heart.dataset.wish = it.product_id;
    heart.innerHTML = HEART;
    heart.addEventListener('click', function () { toggleWish(it.product_id); });
    cta.appendChild(heart);
    d.appendChild(cta);

    if (L.status === 'live') d.appendChild(el('div', 'pnote', 'Still listening — this is the closest match to what has been said so far, not AgentX’s answer yet.'));
    if (L.status === 'baseline') d.appendChild(el('div', 'pnote', 'The baseline waits for the whole request, then runs one search. It cannot commit early.'));
    stage.appendChild(d);
  }

  function emptyState(L) {
    var wrap = el('div', 'empty');
    var t = el('div', '');
    if (S.finish && L.status === 'baseline') {
      t.appendChild(el('h3', '', 'The baseline found nothing'));
      t.appendChild(el('p', '', 'It ran one search over the whole request and returned no product.'));
    } else if (S.finish) {
      t.appendChild(el('h3', '', 'No product found'));
      t.appendChild(el('p', '', 'The agent could not find a catalogue product for these filters.'));
    } else {
      t.appendChild(el('h3', '', 'Say what you’re looking for'));
      t.appendChild(el('p', '', 'Choose an example above or type your own request. The closest match appears here as the sentence unfolds and locks the moment AgentX is sure.'));
    }
    wrap.appendChild(t);
    return wrap;
  }

  /* ───────────────────────── intelligence section ───────────────────────── */
  function why(p, it) {
    var wrap = el('div', '');
    wrap.appendChild(el('h3', '', 'Why this was selected'));
    if (!it) { wrap.appendChild(el('div', 'na-note', 'An explanation appears as soon as a product is on show.')); return wrap; }
    var slots = currentSlots(p), neg = currentNegated(p);
    var ul = el('ul', 'why-list');
    function li(kind, label, value, sub) {
      var r = el('li', '');
      r.appendChild(el('span', 'mk ' + kind, kind === 'ok' ? '✓' : (kind === 'no' ? '✕' : '–')));
      var t = el('div', '');
      var line = el('div', '');
      line.appendChild(el('span', 'lbl', label));
      if (value) { line.appendChild(document.createTextNode(' ')); line.appendChild(el('span', '', value)); }
      t.appendChild(line);
      if (sub) t.appendChild(el('small', '', sub));
      r.appendChild(t);
      ul.appendChild(r);
    }
    var rev = function (slot) { return lastOverride(p, slot) ? ' (after revision)' : ''; };
    if (slots.category) { var a = String(it.category).toLowerCase() === String(slots.category).toLowerCase(); li(a ? 'ok' : 'no', 'Category', cap(slots.category) + rev('category'), a ? null : 'Product is ' + it.category); } else li('na', 'Category', 'not specified');
    if (slots.colour) { var b = String(it.colour).toLowerCase() === String(slots.colour).toLowerCase(); li(b ? 'ok' : 'no', 'Final colour', cap(slots.colour) + rev('colour'), b ? null : 'Product is ' + it.colour); } else li('na', 'Colour', 'not specified');
    if (slots.size) { var c = String(it.size).toLowerCase() === String(slots.size).toLowerCase(); li(c ? 'ok' : 'no', 'Size', String(slots.size) + rev('size'), c ? null : 'Product is size ' + (it.size || 'n/a')); } else li('na', 'Size', 'not specified');
    if (slots.max_price !== null && slots.max_price !== undefined) { var d = it.price <= slots.max_price; li(d ? 'ok' : 'no', d ? 'Within budget' : 'Over budget', fmtPrice(it.price) + (d ? ' ≤ ' : ' > ') + fmtPrice(slots.max_price) + (lastOverride(p, 'max_price') ? ' (revised)' : '')); } else li('na', 'Budget', 'not specified');
    if (slots.brand) { var e = String(it.brand).toLowerCase() === String(slots.brand).toLowerCase(); li(e ? 'ok' : 'no', 'Brand', slots.brand + rev('brand'), e ? null : 'Product is ' + it.brand); } else li('na', 'Brand', 'not specified');
    ['colour', 'brand', 'category'].forEach(function (k) {
      (neg[k] || []).forEach(function (n) { li(String(it[k]).toLowerCase() === String(n).toLowerCase() ? 'no' : 'ok', 'Excludes ' + k, n); });
    });
    wrap.appendChild(ul);
    return wrap;
  }

  /* ---------- AgentX vs Baseline: live values straight from the session/finish payloads ---------- */
  function agentPanel(kind, d) {
    var ours = kind === 'ours';
    var art = el('article', 'agent ' + (ours ? 'agent-ours' : 'agent-base'));
    var head = el('div', 'agent-head');
    head.appendChild(el('h3', '', ours ? 'Our Agent' : 'Baseline Agent'));
    head.appendChild(el('span', 'agent-sub', ours ? 'AgentX \u00B7 streams and commits early' : 'Waits for the full request'));
    art.appendChild(head);

    var big = el('div', 'agent-score');
    big.appendChild(el('b', 'mono', d.bench));
    big.appendChild(el('span', '', (ours ? 'AgentX' : 'Baseline') + ' score \u00B7 dev.jsonl'));
    art.appendChild(big);

    var dl = el('dl', 'rows');
    function row(label, value, cls) {
      var r = el('div', 'r');
      r.appendChild(el('dt', '', label));
      r.appendChild(el('dd', cls || '', value));
      dl.appendChild(r);
    }
    row('Predicted SKU', d.sku || '\u2014', 'mono');
    row('Correct / wrong', d.status[0], d.status[1]);
    row('Words saved early', d.saved, 'mono');
    row('Searches used', d.searches, 'mono');
    row('Request score', d.score, 'mono strong');
    art.appendChild(dl);
    return art;
  }

  function renderCompare(p) {
    var host = $('compare');
    clear(host);
    var f = S.finish;
    var sb = S.boot ? S.boot.scoreboard : null;
    var benchO = sb ? sb.ours.score.toFixed(1) : '\u2013';
    var benchB = sb ? sb.baseline.score.toFixed(1) : '\u2013';
    var panels = el('div', 'panels');
    var outcome = { cls: 'is-pending', text: 'Comparison completes when the request ends' };

    if (f) {
      var st = function (ok) { return f.noExact ? ['No exact match', 'na'] : (ok ? ['\u2713 Correct', 'ok'] : ['\u2715 Wrong', 'bad']); };
      var sc = function (n) { return f.noExact ? '\u2014' : Number(n).toFixed(1); };
      panels.appendChild(agentPanel('ours', { bench: benchO, sku: f.final_id, status: (f.wrong_commits && !f.noExact) ? [(f.correct ? '\u2713 Final correct' : '\u2715 Wrong') + ' \u00B7 ' + plural(f.wrong_commits, 'wrong commit'), 'bad'] : st(f.correct), saved: f.early_words + ' of ' + f.words_total + ' words', searches: String(f.searches_used), score: sc(f.score) }));
      panels.appendChild(agentPanel('base', { bench: benchB, sku: f.baseline.final_id, status: st(f.baseline.correct), saved: '0 of ' + f.words_total + ' words', searches: String(f.baseline.searches), score: sc(f.baseline.score) }));
      if (f.noExact) outcome = { cls: 'is-pending', text: 'No product fits every filter \u2014 this request is not scored' };
      else if (f.score > f.baseline.score) outcome = { cls: 'is-win', text: 'AgentX outperformed baseline', sub: Number(f.score).toFixed(1) + ' vs ' + Number(f.baseline.score).toFixed(1) + ' on this request' };
      else if (f.score < f.baseline.score) outcome = { cls: 'is-loss', text: 'Baseline outperformed AgentX', sub: Number(f.baseline.score).toFixed(1) + ' vs ' + Number(f.score).toFixed(1) + ' on this request' };
      else outcome = { cls: 'is-pending', text: 'AgentX and baseline scored the same', sub: Number(f.score).toFixed(1) + ' each on this request' };
    } else {
      var L = lead(p);
      var live = S.winnerId || (L.item ? L.item.product_id : null);
      panels.appendChild(agentPanel('ours', { bench: benchO, sku: live ? live + (S.winnerId ? '' : ' (live)') : null, status: [S.pos ? 'Decided at the end' : 'Ready', 'na'], saved: S.commitStep ? wordsLeft(S.commitStep) + ' of ' + S.words.length + ' words' : '\u2014', searches: p ? String(p.searches_used) : '0', score: '\u2014' }));
      panels.appendChild(agentPanel('base', { bench: benchB, sku: null, status: ['Runs at the end', 'na'], saved: '\u2014', searches: '\u2014', score: '\u2014' }));
    }
    host.appendChild(panels);

    var o = el('div', 'outcome ' + outcome.cls);
    o.appendChild(el('span', 'outcome-text', outcome.text));
    if (outcome.sub) o.appendChild(el('span', 'outcome-sub', outcome.sub));
    if (sb && !f) o.appendChild(el('span', 'outcome-sub', 'Across all 300 dev requests: AgentX ' + benchO + ' vs baseline ' + benchB));
    host.appendChild(o);
  }

  function renderIntel(p) {
    renderCompare(p);
    var host = $('intel');
    clear(host);
    var f = S.finish;
    var L = lead(p);
    host.appendChild(why(p || S.last, L.item));

    var max = p ? p.max_total_searches : (S.session ? S.session.maxTotal : 1 + maxWasted());
    var used = f ? f.searches_used : (p ? p.searches_used : 0);
    var c3 = el('div', '');
    var h = el('h3', '', 'Search budget');
    if (S.cacheHit && !f) h.appendChild(el('span', 'cache-hit', 'CACHE HIT'));
    c3.appendChild(h);
    var top = el('div', 'budget-top');
    top.appendChild(el('b', 'mono', String(used)));
    top.appendChild(el('span', 'mono', 'of ' + max));
    c3.appendChild(top);
    var bar = el('div', 'bar');
    for (var i = 0; i < max; i += 1) bar.appendChild(el('span', 'seg' + (i < used ? (i === 0 ? ' is-used' : ' is-wasted') : '')));
    c3.appendChild(bar);
    var foot = 'No search spent yet \u2014 waiting for selective filters.';
    if (f && f.finish_searched) foot = 'A final search was spent at the last word.';
    else if (p && p.searched_this_step) foot = 'Spent a search on \u201C' + stripCue(p.word) + '\u201D.';
    else if (p && p.cache_hit_this_step) foot = 'Reused earlier results \u2014 no search spent.';
    else if (used > 0) foot = 'Reusing earlier results \u2014 no new search needed.';
    c3.appendChild(el('div', 'budget-foot', foot));
    host.appendChild(c3);
  }

  function updateTabs() {
    var f = S.finish;
    $('tabBase').disabled = !f;
    $('tabOursScore').textContent = f ? (f.noExact ? '' : Number(f.score).toFixed(1)) : '';
    $('tabBaseScore').textContent = f ? (f.noExact ? '' : Number(f.baseline.score).toFixed(1)) : '';
    $('tabOurs').classList.toggle('is-active', S.view === 'ours');
    $('tabBase').classList.toggle('is-active', S.view === 'base');
  }

  /* ───────────────────────── finish ───────────────────────── */
  function renderFinish(f) {
    var hadCommit = f.commits && f.commits.length;
    if (f.noExact) setBanner('answered', 'No exact match', 'No product in the catalogue matches every filter — the agent answered ' + (f.final_id || 'nothing') + ', its closest candidate.');
    else if (!f.correct) setBanner('bad', 'Finished — missed target', 'The final answer ' + (f.final_id || 'none') + ' did not match the target.');
    else if (f.wrong_commits) setBanner('bad', 'Finished — ' + plural(f.wrong_commits, 'wrong commit'), 'A committed product turned out wrong; the final answer is still correct.');
    else if (hadCommit && f.early_words > 0) setBanner('locked', 'Locked early — saved ' + plural(f.early_words, 'word'), 'Committed ' + f.final_id + ' ' + plural(f.early_words, 'word') + ' before the end with 0 wrong commits.');
    else setBanner('answered', 'Answered at the end', 'No early commit was safe — answered ' + (f.final_id || 'nothing') + ' once the request was complete.');
    updateTabs();
    renderApplied(S.last);
    renderCenter(S.last);
    renderIntel(S.last);
    renderMore();
    appendFinishTraceRow(f);
  }

  /* ───────────────────────── more products ───────────────────────── */
  function renderMore() {
    var L = lead(S.last);
    var it = L.item;
    var key = it ? it.product_id : '-';
    if (S.moreKey === key && $('moreTrack').children.length) return;
    S.moreKey = key;
    var track = $('moreTrack');
    clear(track);
    var list = [], seen = {};
    function add(x) { if (!seen[x.title] && x.product_id !== (it && it.product_id)) { seen[x.title] = true; list.push(x); } }
    if (it) {
      $('moreTitle').textContent = 'More from ' + it.brand;
      S.catalogue.forEach(function (x) { if (x.brand === it.brand && x.category === it.category) add(x); });
      S.catalogue.forEach(function (x) { if (x.brand === it.brand) add(x); });
    } else {
      $('moreTitle').textContent = 'New arrivals';
      var hoodies = S.catalogue.filter(function (x) { return x.category === 'hoodies'; });
      for (var i = 0; i < hoodies.length; i += 1) add(hoodies[(i * 7) % hoodies.length]);
    }
    list.slice(0, 14).forEach(function (x) {
      var c = el('article', 'pc');
      var img = el('div', 'pc-img');
      img.appendChild(imgFor(x, 0));
      c.appendChild(img);
      var h = el('button', 'heart-sm' + (S.wish[x.product_id] ? ' is-on' : ''));
      h.type = 'button'; h.setAttribute('aria-label', 'Add ' + x.title + ' to wishlist'); h.dataset.wish = x.product_id;
      h.innerHTML = HEART.replace('width="20" height="20"', 'width="18" height="18"');
      h.addEventListener('click', function () { toggleWish(x.product_id); });
      c.appendChild(h);
      c.appendChild(el('div', 'pc-title', x.title));
      c.appendChild(el('div', 'pc-price', fmtPrice(x.price)));
      track.appendChild(c);
    });
    track.scrollLeft = 0;
  }

  /* ───────────────────────── raw trace ───────────────────────── */
  function chip(text, cls) { return el('span', 'flag' + (cls ? ' ' + cls : ''), text); }

  function appendTraceRow(p) {
    var tr = el('tr', p.commit ? 'is-commit' : '');
    tr.appendChild(el('td', 'mono', String(p.step)));
    tr.appendChild(el('td', 'w', p.word));
    tr.appendChild(el('td', 'mono', p.latency_ms.toFixed(2) + ' ms'));
    var filt = SLOTS.filter(function (k) { return p.slots[k] !== null && p.slots[k] !== undefined; }).map(function (k) { return k + '=' + p.slots[k]; }).join('  ');
    tr.appendChild(el('td', 'mono', filt || '—'));
    var flags = el('td', '');
    var f = p.fuse || {};
    if (f.lexical_reversal_cue) flags.appendChild(chip('cue'));
    if (f.in_correction) flags.appendChild(chip('correction'));
    if (f.pending_negation) flags.appendChild(chip('negation'));
    if (f.price_pending) flags.appendChild(chip('price open'));
    if (f.in_unfinished_modifier) flags.appendChild(chip('phrase open'));
    if (f.in_closing_tail) flags.appendChild(chip('closing tail', 'green'));
    if (p.commit) flags.appendChild(chip('COMMIT ' + p.commit, 'green'));
    tr.appendChild(flags);
    var sc = el('td', '');
    if (p.searched_this_step) sc.appendChild(chip('search ' + p.searches_used + '/' + p.max_total_searches, 'blue'));
    else if (p.cache_hit_this_step) sc.appendChild(chip('cache hit', 'green'));
    tr.appendChild(sc);
    tr.appendChild(el('td', 'mono', p.truncated ? p.candidate_count + '+' : String(p.candidate_count)));
    var body = $('traceBody');
    body.appendChild(tr);
    var scroller = body.closest('.drawer-scroll');
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }

  function appendFinishTraceRow(f) {
    var tr = el('tr', '');
    tr.appendChild(el('td', 'mono', '—'));
    tr.appendChild(el('td', 'w', 'finish()'));
    tr.appendChild(el('td', 'mono', f.finish_ms.toFixed(2) + ' ms'));
    tr.appendChild(el('td', 'mono', 'final=' + (f.final_id || 'none')));
    var flags = el('td', '');
    flags.appendChild(chip(f.correct ? 'correct' : 'incorrect', f.correct ? 'green' : ''));
    flags.appendChild(chip(f.wrong_commits + ' wrong commits', f.wrong_commits ? '' : 'green'));
    tr.appendChild(flags);
    var sc = el('td', '');
    if (f.finish_searched) sc.appendChild(chip('final search', 'blue'));
    tr.appendChild(sc);
    tr.appendChild(el('td', 'mono', 'score ' + Number(f.score).toFixed(1)));
    $('traceBody').appendChild(tr);
  }

  /* ───────────────────────── controls state ───────────────────────── */
  function syncControls() {
    $('btnPlayLabel').textContent = S.mode === 'playing' ? 'Pause' : (S.mode === 'finished' ? 'Replay' : 'Play');
    $('btnGlyph').textContent = S.mode === 'playing' ? '❚❚' : (S.mode === 'finished' ? '↺' : '▶');
    var hasText = !!$('queryInput').value.trim();
    var canStart = S.mode === 'idle' ? hasText : !!S.scenario;
    $('btnPlay').disabled = !canStart || S.finishing;
    $('btnStep').disabled = S.mode === 'playing' || S.mode === 'finished' || S.finishing || S.busy || (S.mode === 'idle' && !hasText);
    $('btnReset').disabled = S.mode === 'idle' && !hasText;
    var live = !S.finishing && (S.mode === 'playing' || S.mode === 'paused');
    Array.prototype.forEach.call(document.querySelectorAll('[data-inject]'), function (b) { b.disabled = !live; });
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
