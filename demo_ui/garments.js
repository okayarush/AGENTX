/* AgentX storefront · local product imagery.
   catalogue.csv ships no photographs and no image URLs, so every product picture is
   drawn here from the product's REAL category, colour and brand. If a catalogue row ever
   carries `image_url` / `image`, the UI uses that photograph instead (see app.js productImg). */
(function () {
  'use strict';

  var HEX = {
    beige: '#D8C5A0', black: '#1B1D24', blue: '#2F6BE0', brown: '#7A4A2B', gold: '#D6A722',
    green: '#1F9D55', grey: '#8D93A1', gray: '#8D93A1', maroon: '#7A1F2B', navy: '#1B2F6B',
    olive: '#6C7A2C', pink: '#E985B0', red: '#D93636', silver: '#C3CAD6', tan: '#C49A6C',
    white: '#F1F3F8', yellow: '#F2C318'
  };
  var uid = 0;

  function clamp(v) { return Math.max(0, Math.min(255, Math.round(v))); }
  function rgb(h) { h = h.replace('#', ''); return [parseInt(h.substr(0, 2), 16), parseInt(h.substr(2, 2), 16), parseInt(h.substr(4, 2), 16)]; }
  function toHex(c) { return '#' + c.map(function (v) { var s = clamp(v).toString(16); return s.length < 2 ? '0' + s : s; }).join(''); }
  function mix(h, t, amt) { var a = rgb(h), b = rgb(t); return toHex([a[0] + (b[0] - a[0]) * amt, a[1] + (b[1] - a[1]) * amt, a[2] + (b[2] - a[2]) * amt]); }
  function lighten(h, a) { return mix(h, '#ffffff', a); }
  function darken(h, a) { return mix(h, '#000000', a); }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function isLight(h) { var c = rgb(h); return (c[0] * 299 + c[1] * 587 + c[2] * 114) / 1000 > 165; }

  /* ---------- garment drawers: return svg markup in a 400x400 box ---------- */
  var D = {};

  function sleeves(g, dk, topY, long) {
    var endY = long ? 330 : 190;
    return '<path d="M140 ' + topY + ' C104 ' + (topY + 12) + ' 84 ' + (topY + 52) + ' ' + (long ? 70 : 92) + ' ' + endY + ' L' + (long ? 106 : 124) + ' ' + (endY + 8) + ' C' + (long ? 116 : 128) + ' ' + (endY - 60) + ' 128 ' + (topY + 70) + ' 142 ' + (topY + 62) + ' Z" fill="' + g + '"/>' +
      '<path d="M260 ' + topY + ' C296 ' + (topY + 12) + ' 316 ' + (topY + 52) + ' ' + (long ? 330 : 308) + ' ' + endY + ' L' + (long ? 294 : 276) + ' ' + (endY + 8) + ' C' + (long ? 284 : 272) + ' ' + (endY - 60) + ' 272 ' + (topY + 70) + ' 258 ' + (topY + 62) + ' Z" fill="' + g + '"/>';
  }

  D.hoodies = function (c, g, dk, lt, o) {
    var back = o.view === 'back';
    return sleeves(g, dk, 140, true) +
      '<path d="M138 140 L262 140 L270 350 L130 350 Z" fill="' + g + '"/>' +
      '<path d="M130 342 L270 342 L270 356 L130 356 Z" fill="' + dk + '"/>' +
      '<path d="M70 322 L106 330 L108 340 L68 332 Z M330 322 L294 330 L292 340 L332 332 Z" fill="' + dk + '"/>' +
      '<path d="M150 146 C144 80 256 80 250 146 C238 128 162 128 150 146 Z" fill="' + (back ? g : dk) + '"/>' +
      (back ? '<path d="M164 130 C176 112 224 112 236 130" fill="none" stroke="' + dk + '" stroke-width="3"/>'
        : '<path d="M164 138 C172 116 228 116 236 138 C226 152 174 152 164 138Z" fill="' + darken(dk, 0.35) + '"/>' +
        '<path d="M186 146 L183 202" stroke="' + lt + '" stroke-width="4" stroke-linecap="round"/><path d="M214 146 L217 202" stroke="' + lt + '" stroke-width="4" stroke-linecap="round"/>' +
        '<path d="M150 268 L250 268 L264 322 L136 322 Z" fill="' + darken(c, 0.12) + '" stroke="' + dk + '" stroke-width="2"/>' +
        '<text x="200" y="222" font-size="12" font-weight="700" text-anchor="middle" fill="' + o.ink + '" opacity=".85" font-family="Inter,Segoe UI,sans-serif">' + esc(o.brand) + '</text>');
  };
  D.jackets = function (c, g, dk, lt, o) {
    var back = o.view === 'back';
    return sleeves(g, dk, 138, true) +
      '<path d="M136 140 L264 140 L270 352 L130 352 Z" fill="' + g + '"/>' +
      '<path d="M70 322 L106 330 L108 342 L68 334 Z M330 322 L294 330 L292 342 L332 334 Z" fill="' + dk + '"/>' +
      '<path d="M150 140 L176 112 L200 134 L224 112 L250 140 L226 166 L200 150 L174 166 Z" fill="' + dk + '"/>' +
      (back ? '' : '<path d="M200 150 L200 352" stroke="' + lt + '" stroke-width="3"/><path d="M148 258 L184 258 L184 300 L148 300Z M252 258 L216 258 L216 300 L252 300Z" fill="none" stroke="' + dk + '" stroke-width="3"/>' +
        '<text x="228" y="198" font-size="10" font-weight="700" fill="' + o.ink + '" opacity=".8" font-family="Inter,Segoe UI,sans-serif">' + esc(o.brand) + '</text>');
  };
  D['t-shirts'] = function (c, g, dk, lt, o) {
    return '<path d="M140 120 L92 152 L118 202 L146 184 L142 350 L258 350 L254 184 L282 202 L308 152 L260 120 C240 140 160 140 140 120Z" fill="' + g + '"/>' +
      '<path d="M158 124 C176 148 224 148 242 124 C230 112 170 112 158 124Z" fill="' + dk + '"/>' +
      '<path d="M142 340 L258 340 L258 352 L142 352Z" fill="' + darken(c, 0.1) + '"/>' +
      (o.view === 'back' ? '' : '<text x="200" y="214" font-size="13" font-weight="800" text-anchor="middle" fill="' + o.ink + '" opacity=".85" font-family="Inter,Segoe UI,sans-serif" letter-spacing="1">' + esc(o.brand.toUpperCase()) + '</text>');
  };
  D.shirts = function (c, g, dk, lt, o) {
    var back = o.view === 'back', s = '';
    s += sleeves(g, dk, 128, true);
    s += '<path d="M138 126 L262 126 L268 352 L132 352 Z" fill="' + g + '"/>';
    s += '<path d="M150 124 L176 120 L200 150 L224 120 L250 124 L232 156 L200 176 L168 156Z" fill="' + dk + '"/>';
    if (!back) {
      s += '<path d="M200 150 L200 352" stroke="' + lt + '" stroke-width="2.5"/>';
      for (var i = 0; i < 6; i += 1) s += '<circle cx="200" cy="' + (186 + i * 28) + '" r="3.2" fill="' + lt + '"/>';
      s += '<rect x="226" y="218" width="30" height="34" rx="3" fill="none" stroke="' + dk + '" stroke-width="2"/>';
    }
    s += '<path d="M70 322 L106 330 L108 342 L68 334 Z M330 322 L294 330 L292 342 L332 334 Z" fill="' + dk + '"/>';
    return s;
  };
  D.kurtas = function (c, g, dk, lt, o) {
    var s = sleeves(g, dk, 108, false);
    s += '<path d="M140 108 L260 108 L276 368 L246 368 L240 300 L160 300 L154 368 L124 368 Z" fill="' + g + '"/>';
    s += '<path d="M176 106 C186 130 214 130 224 106 L214 100 C206 116 194 116 186 100Z" fill="' + dk + '"/>';
    if (o.view !== 'back') {
      s += '<path d="M200 124 L200 250" stroke="' + lt + '" stroke-width="3"/>';
      for (var i = 0; i < 4; i += 1) s += '<circle cx="200" cy="' + (140 + i * 28) + '" r="3.4" fill="' + lt + '"/>';
      s += '<path d="M142 360 L258 360" stroke="' + lt + '" stroke-width="3" stroke-dasharray="6 5" opacity=".8"/>';
    }
    return s;
  };
  D.dresses = function (c, g, dk, lt, o) {
    return '<path d="M168 70 L178 120 L158 150 L146 200 C120 260 96 320 84 368 L316 368 C304 320 280 260 254 200 L242 150 L222 120 L232 70 L216 70 L206 112 L194 112 L184 70Z" fill="' + g + '"/>' +
      '<path d="M146 200 L254 200 L258 212 L142 212Z" fill="' + dk + '"/>' +
      '<path d="M158 150 C180 168 220 168 242 150" fill="none" stroke="' + dk + '" stroke-width="3"/>' +
      '<path d="M170 372 C150 300 140 260 150 214 M230 372 C250 300 260 260 250 214 M200 372 L200 214" stroke="' + dk + '" stroke-width="2" opacity=".35" fill="none"/>';
  };
  function legs(c, g, dk, lt, o, track) {
    var s = '<path d="M138 106 L262 106 L272 366 L214 366 L200 190 L186 366 L128 366 Z" fill="' + g + '"/>';
    s += '<rect x="138" y="100" width="124" height="20" rx="4" fill="' + dk + '"/>';
    if (track) {
      s += '<path d="M150 124 L134 364 M250 124 L266 364" stroke="' + lt + '" stroke-width="5"/><path d="M130 352 L188 352 M212 352 L270 352" stroke="' + dk + '" stroke-width="12"/>';
      s += '<path d="M186 104 L184 130 M214 104 L216 130" stroke="' + lt + '" stroke-width="3" stroke-linecap="round"/>';
    } else {
      s += '<path d="M200 120 L200 190" stroke="' + dk + '" stroke-width="2.5"/><path d="M150 122 C160 150 180 152 186 140 M250 122 C240 150 220 152 214 140" fill="none" stroke="' + dk + '" stroke-width="2.5"/>';
      s += '<path d="M156 130 L158 360 M244 130 L242 360" stroke="' + darken(c, 0.2) + '" stroke-width="1.5" stroke-dasharray="5 4" opacity=".6"/>';
      s += '<rect x="228" y="140" width="22" height="26" rx="3" fill="none" stroke="' + dk + '" stroke-width="2"/>';
    }
    return s;
  }
  D.jeans = function (c, g, dk, lt, o) { return legs(c, g, dk, lt, o, false); };
  D['track pants'] = function (c, g, dk, lt, o) { return legs(c, g, dk, lt, o, true); };

  D.caps = function (c, g, dk, lt, o) {
    return '<path d="M104 246 C100 130 300 130 296 246 Z" fill="' + g + '"/>' +
      '<path d="M104 246 C96 262 180 270 300 262 C340 262 356 254 350 248 C330 238 300 240 296 246Z" fill="' + dk + '"/>' +
      '<path d="M200 142 L200 246 M150 160 C160 190 164 220 160 246 M250 160 C240 190 236 220 240 246" stroke="' + darken(c, 0.25) + '" stroke-width="2.5" fill="none"/>' +
      '<circle cx="200" cy="140" r="8" fill="' + dk + '"/>' +
      (o.view === 'back' ? '' : '<text x="200" y="214" font-size="12" font-weight="800" text-anchor="middle" fill="' + o.ink + '" opacity=".85" font-family="Inter,Segoe UI,sans-serif">' + esc(o.brand.toUpperCase()) + '</text>');
  };
  D.backpacks = function (c, g, dk, lt, o) {
    return '<path d="M168 84 C168 58 232 58 232 84" fill="none" stroke="' + dk + '" stroke-width="12" stroke-linecap="round"/>' +
      '<rect x="118" y="84" width="164" height="276" rx="56" fill="' + g + '"/>' +
      '<rect x="140" y="226" width="120" height="104" rx="22" fill="' + darken(c, 0.12) + '" stroke="' + dk + '" stroke-width="2.5"/>' +
      '<path d="M150 242 L250 242" stroke="' + lt + '" stroke-width="3.5" stroke-linecap="round"/>' +
      '<path d="M150 150 C190 170 210 170 250 150" fill="none" stroke="' + dk + '" stroke-width="3"/>' +
      '<rect x="100" y="150" width="20" height="150" rx="10" fill="' + dk + '"/><rect x="280" y="150" width="20" height="150" rx="10" fill="' + dk + '"/>' +
      '<text x="200" y="196" font-size="12" font-weight="700" text-anchor="middle" fill="' + o.ink + '" opacity=".85" font-family="Inter,Segoe UI,sans-serif">' + esc(o.brand) + '</text>';
  };
  D.wallets = function (c, g, dk, lt, o) {
    return '<rect x="86" y="140" width="228" height="156" rx="20" fill="' + g + '"/>' +
      '<path d="M86 190 C86 168 106 164 126 164 L314 164 L314 150" fill="none" stroke="' + dk + '" stroke-width="3"/>' +
      '<rect x="250" y="206" width="76" height="54" rx="16" fill="' + dk + '"/><circle cx="278" cy="233" r="7" fill="' + lt + '"/>' +
      '<rect x="98" y="152" width="204" height="132" rx="14" fill="none" stroke="' + lt + '" stroke-width="2" stroke-dasharray="7 6" opacity=".6"/>' +
      '<text x="150" y="246" font-size="12" font-weight="700" text-anchor="middle" fill="' + o.ink + '" opacity=".85" font-family="Inter,Segoe UI,sans-serif">' + esc(o.brand) + '</text>';
  };
  D.watches = function (c, g, dk, lt, o) {
    var s = '<rect x="164" y="34" width="72" height="332" rx="22" fill="' + darken(c, 0.35) + '"/>';
    for (var i = 0; i < 5; i += 1) s += '<circle cx="200" cy="' + (292 + i * 14) + '" r="3" fill="' + darken(c, 0.6) + '"/>';
    s += '<circle cx="200" cy="200" r="76" fill="' + g + '"/><circle cx="200" cy="200" r="62" fill="' + (isLight(c) ? '#10131f' : '#0c0f1c') + '"/>';
    for (var k = 0; k < 12; k += 1) { var a = k * Math.PI / 6; s += '<line x1="' + (200 + Math.sin(a) * 52) + '" y1="' + (200 - Math.cos(a) * 52) + '" x2="' + (200 + Math.sin(a) * 58) + '" y2="' + (200 - Math.cos(a) * 58) + '" stroke="' + lt + '" stroke-width="3"/>'; }
    s += '<path d="M200 200 L200 158 M200 200 L226 214" stroke="' + lt + '" stroke-width="4" stroke-linecap="round"/><circle cx="200" cy="200" r="5" fill="' + lt + '"/>';
    s += '<rect x="276" y="190" width="14" height="20" rx="4" fill="' + dk + '"/>';
    return s;
  };
  D.headphones = function (c, g, dk, lt, o) {
    return '<path d="M106 252 C92 70 308 70 294 252" fill="none" stroke="' + dk + '" stroke-width="20" stroke-linecap="round"/>' +
      '<path d="M106 252 C92 78 308 78 294 252" fill="none" stroke="' + g + '" stroke-width="10" stroke-linecap="round"/>' +
      '<rect x="78" y="226" width="64" height="112" rx="30" fill="' + g + '"/><rect x="258" y="226" width="64" height="112" rx="30" fill="' + g + '"/>' +
      '<rect x="120" y="238" width="26" height="88" rx="13" fill="' + dk + '"/><rect x="254" y="238" width="26" height="88" rx="13" fill="' + dk + '"/>' +
      '<circle cx="104" cy="282" r="12" fill="' + lt + '" opacity=".35"/><circle cx="296" cy="282" r="12" fill="' + lt + '" opacity=".35"/>';
  };
  function shoe(c, g, dk, lt, o, chunky) {
    var soleY = chunky ? 280 : 290;
    return '<path d="M52 ' + soleY + ' L346 ' + soleY + ' C358 ' + soleY + ' 360 ' + (soleY + 28) + ' 344 ' + (soleY + 32) + ' L66 ' + (soleY + 32) + ' C48 ' + (soleY + 32) + ' 44 ' + (soleY + 4) + ' 52 ' + soleY + 'Z" fill="' + (isLight(c) ? lt : '#ECEFF6') + '"/>' +
      '<path d="M60 ' + soleY + ' C62 232 84 196 120 184 L152 192 C172 164 206 166 220 196 L256 222 C306 232 342 254 346 ' + soleY + ' Z" fill="' + g + '"/>' +
      '<path d="M120 184 L152 192 L160 240 L110 248 C108 220 112 198 120 184Z" fill="' + darken(c, 0.18) + '"/>' +
      '<path d="M168 196 L186 224 M182 190 L200 220 M196 192 L214 222 M210 200 L226 226" stroke="' + lt + '" stroke-width="4" stroke-linecap="round"/>' +
      '<path d="M258 224 C290 232 322 248 336 272" fill="none" stroke="' + dk + '" stroke-width="5"/>' +
      '<path d="M132 258 C170 252 230 256 300 262" fill="none" stroke="' + lt + '" stroke-width="6" stroke-linecap="round" opacity=".9"/>' +
      (chunky ? '<path d="M70 ' + (soleY + 14) + ' L338 ' + (soleY + 14) + '" stroke="' + dk + '" stroke-width="3" opacity=".25"/>' : '');
  }
  D.sneakers = function (c, g, dk, lt, o) { return shoe(c, g, dk, lt, o, false); };
  D['running shoes'] = function (c, g, dk, lt, o) { return shoe(c, g, dk, lt, o, true); };
  D.sandals = function (c, g, dk, lt, o) {
    return '<path d="M96 316 C78 270 100 206 200 202 C300 206 322 270 304 316 C292 338 108 338 96 316Z" fill="' + darken(c, 0.4) + '"/>' +
      '<path d="M108 308 C92 268 112 214 200 210 C288 214 308 268 292 308 C282 326 118 326 108 308Z" fill="' + dk + '"/>' +
      '<path d="M112 262 C170 236 230 236 288 262" fill="none" stroke="' + g + '" stroke-width="30" stroke-linecap="round"/>' +
      '<path d="M130 296 C176 276 224 276 270 296" fill="none" stroke="' + g + '" stroke-width="26" stroke-linecap="round"/>' +
      '<circle cx="200" cy="262" r="8" fill="' + lt + '" opacity=".8"/>';
  };

  var VIEWBOXES = { watches: 1, headphones: 1 };

  function fabricView(g, dk, lt, id) {
    return '<defs><pattern id="wv' + id + '" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(32)">' +
      '<rect width="14" height="14" fill="' + g + '"/><rect width="14" height="3.4" fill="' + dk + '" opacity=".4"/><rect y="7" width="14" height="1.6" fill="' + lt + '" opacity=".22"/></pattern></defs>' +
      '<rect x="40" y="40" width="320" height="320" rx="22" fill="url(#wv' + id + ')"/>' +
      '<path d="M40 280 C140 240 240 320 360 250 L360 338 Q360 360 338 360 L62 360 Q40 360 40 338Z" fill="' + dk + '" opacity=".35"/>' +
      '<path d="M250 40 L360 40 L360 150 C320 120 290 90 250 40Z" fill="' + lt + '" opacity=".12"/>';
  }

  function svg(item, view) {
    view = view || 'front';
    var id = (uid += 1);
    var base = HEX[String(item.colour || '').toLowerCase()] || '#6B7280';
    var g = 'url(#g' + id + ')';
    var dk = darken(base, 0.32), lt = lighten(base, 0.38);
    var o = { view: view, brand: item.brand || '', ink: isLight(base) ? '#1B1D24' : '#F1F3F8' };
    var drawer = D[item.category] || D.hoodies;
    var mirror = view === 'back' && !VIEWBOXES[item.category];
    var body = '', fx = '', maskShape = '';
    if (view === 'fabric') {
      body = fabricView(base, dk, lt, id);
    } else {
      body = drawer(base, g, dk, lt, o);
      maskShape = drawer('#fff', '#fff', '#fff', '#fff', { view: view, brand: '', ink: '#fff' });
      fx = '<g mask="url(#mk' + id + ')">' +
        '<rect x="-40" y="-40" width="480" height="480" fill="#808080" filter="url(#nz' + id + ')" opacity=".17" style="mix-blend-mode:multiply"/>' +
        '<g style="mix-blend-mode:multiply" opacity=".34" filter="url(#bl' + id + ')">' +
        '<ellipse cx="150" cy="250" rx="16" ry="90" fill="#000" transform="rotate(14 150 250)"/>' +
        '<ellipse cx="248" cy="262" rx="14" ry="84" fill="#000" transform="rotate(-12 248 262)"/>' +
        '<ellipse cx="200" cy="330" rx="70" ry="12" fill="#000"/></g>' +
        '<ellipse cx="170" cy="190" rx="46" ry="110" fill="#fff" opacity=".2" filter="url(#bl' + id + ')" transform="rotate(18 170 190)"/>' +
        '</g>';
      if (mirror) { body = '<g transform="translate(400 0) scale(-1 1)">' + body + fx + '</g>'; fx = ''; }
    }
    var stage = view === 'fabric' ? '<g>' + body + '</g>'
      : '<g transform="translate(200 215) scale(1.16) translate(-200 -215)">' + body + fx + '</g>';
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -45 400 500" role="img" aria-label="' + esc((item.title || 'Product') + ' - ' + view + ' view') + '" preserveAspectRatio="xMidYMid slice">' +
      '<defs>' +
      '<radialGradient id="bg' + id + '" cx="50%" cy="38%" r="75%"><stop offset="0" stop-color="#EEEAE2"/><stop offset=".65" stop-color="#D8D3C9"/><stop offset="1" stop-color="#BFBAAF"/></radialGradient>' +
      '<linearGradient id="fl' + id + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#B9B4A9" stop-opacity="0"/><stop offset="1" stop-color="#A39E93" stop-opacity=".7"/></linearGradient>' +
      '<linearGradient id="g' + id + '" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="' + lighten(base, 0.16) + '"/><stop offset=".5" stop-color="' + base + '"/><stop offset="1" stop-color="' + darken(base, 0.28) + '"/></linearGradient>' +
      '<filter id="nz' + id + '" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="4"/><feColorMatrix type="saturate" values="0"/></filter>' +
      '<filter id="bl' + id + '" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="9"/></filter>' +
      '<filter id="sd' + id + '" x="-30%" y="-80%" width="160%" height="260%"><feGaussianBlur stdDeviation="7"/></filter>' +
      '<mask id="mk' + id + '" maskUnits="userSpaceOnUse" x="-100" y="-100" width="600" height="600"><g>' + maskShape + '</g></mask>' +
      '</defs>' +
      '<rect x="0" y="-45" width="400" height="500" fill="url(#bg' + id + ')"/>' +
      '<rect x="0" y="300" width="400" height="155" fill="url(#fl' + id + ')"/>' +
      (view === 'fabric' ? '' : '<ellipse cx="200" cy="384" rx="126" ry="12" fill="#000" opacity=".3" filter="url(#sd' + id + ')"/>') +
      stage + '</svg>';
  }

  /* Abstract violet fabric-fold hero backdrop (decorative). */
  function heroSvg() {
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 620" preserveAspectRatio="xMidYMid slice" aria-hidden="true">' +
      '<defs><radialGradient id="hg1" cx="30%" cy="60%" r="70%"><stop offset="0" stop-color="#6B2FD0" stop-opacity=".85"/><stop offset=".6" stop-color="#2A1466" stop-opacity=".55"/><stop offset="1" stop-color="#090A12" stop-opacity="0"/></radialGradient>' +
      '<linearGradient id="hg2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#B58AFF" stop-opacity=".9"/><stop offset="1" stop-color="#4A1FA8" stop-opacity=".25"/></linearGradient>' +
      '<linearGradient id="hg3" x1="1" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9147FF" stop-opacity=".7"/><stop offset="1" stop-color="#1D1450" stop-opacity=".1"/></linearGradient></defs>' +
      '<rect width="900" height="620" fill="url(#hg1)"/>' +
      '<path d="M420 40 C640 60 760 200 700 380 C660 500 520 560 380 600 C440 470 420 330 300 250 C380 200 420 130 420 40Z" fill="url(#hg2)" opacity=".55"/>' +
      '<path d="M520 140 C690 170 800 290 740 450 C700 540 600 590 500 610 C540 500 520 400 440 330 C500 290 530 220 520 140Z" fill="url(#hg3)" opacity=".7"/>' +
      '<path d="M300 250 C420 320 440 470 380 600 L200 620 C250 520 260 380 180 300Z" fill="#14093A" opacity=".55"/>' +
      '<path d="M420 40 C470 120 440 200 360 250 M520 140 C580 230 560 330 480 400" fill="none" stroke="#D6BEFF" stroke-opacity=".35" stroke-width="2"/>' +
      '</svg>';
  }

  window.ProductArt = { svg: svg, heroSvg: heroSvg, hex: function (c) { return HEX[String(c || '').toLowerCase()] || '#6B7280'; } };
})();
