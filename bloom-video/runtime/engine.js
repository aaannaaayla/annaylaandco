/* Bloom Seville video engine.
 *
 * A scene is one HTML page: a world of panels (each on its own ground colour) that a camera
 * travels through. Everything is a pure function of time t, so the renderer can seek to any
 * frame and get the same picture. Never use CSS transitions or animations in a scene.
 *
 * Timing comes from the voice: BV.at('refused') is the moment that word is said, so when the
 * voice is re-recorded or re-cut the animation, captions, sound effects and music follow it.
 *
 *   <script src="out/words.js"></script>          (written by `bv voice` or `bv animatic`)
 *   <script src="../../runtime/engine.js"></script>
 *   <script> ... BV.panel(...); BV.camera([...]); BV.onFrame(t => ...); BV.start(); </script>
 */
(function () {
  const W = 1080, H = 1920;
  const qs = new URLSearchParams(location.search);
  const DATA = window.BV_WORDS || null;

  const norm = s => s.toLowerCase().normalize('NFC').replace(/[^\p{L}\p{N}']+/gu, ' ').trim();
  const words = DATA ? DATA.words.map(w => ({ ...w, n: norm(w.w) })) : [];

  // ---------- easing and tweening ----------
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const ease = {
    linear: p => p,
    in: p => p * p * p,
    out: p => 1 - Math.pow(1 - p, 3),
    inOut: p => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2),
    sine: p => -(Math.cos(Math.PI * p) - 1) / 2,
    back: p => { const c1 = 1.7, c3 = c1 + 1; return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2); },
    // a soft spring that settles: things land, they don't just appear
    spring: p => (p >= 1 ? 1 : 1 - Math.cos(p * Math.PI * 2.4) * Math.exp(-6 * p)),
    // drop and land with a small bounce (stamps, coins)
    drop: p => { if (p < .6) return Math.pow(p / .6, 2); const q = (p - .6) / .4; return 1 - Math.sin(q * Math.PI) * .08 * (1 - q); },
  };
  const lerp = (a, b, p) => a + (b - a) * p;
  /** progress 0..1 of a move that starts at t0 and lasts d seconds */
  const p = (t, t0, d = .6, e = 'out') => (ease[e] || e)(clamp((t - t0) / d));
  /** value moving from a to b over [t0, t0+d] */
  const tw = (t, t0, d, a, b, e = 'out') => lerp(a, b, p(t, t0, d, e));

  /** apply a transform to an element: x, y (px), s (scale), sx, sy, r (deg), o (opacity) */
  function tf(el, o) {
    const s = o.s ?? 1, sx = o.sx ?? s, sy = o.sy ?? s;
    el.style.transform = `translate(${(o.x || 0).toFixed(2)}px,${(o.y || 0).toFixed(2)}px) rotate(${(o.r || 0).toFixed(3)}deg) scale(${sx.toFixed(4)},${sy.toFixed(4)})`;
    if (o.o !== undefined) el.style.opacity = clamp(o.o).toFixed(3);
  }

  // ---------- words ----------
  function need() {
    if (!DATA) throw new Error('No words yet. Run `bv animatic <piece>` (from the script) or `bv voice <piece> <memo>` first.');
  }
  /** start time of a word or phrase. opts: {n: which occurrence (1-based), after: seconds} */
  function find(phrase, opts = {}) {
    need();
    const target = norm(phrase).split(' ');
    const after = opts.after ?? -1; let n = opts.n ?? 1;
    for (let i = 0; i + target.length <= words.length; i++) {
      if (words[i].s < after) continue;
      let ok = true;
      for (let j = 0; j < target.length; j++) if (words[i + j].n !== target[j]) { ok = false; break; }
      if (ok && --n === 0) return { i, j: i + target.length - 1 };
    }
    throw new Error(`"${phrase}" is not in the voice transcript${opts.after ? ' after ' + opts.after.toFixed(2) + 's' : ''}. Check out/transcript.txt.`);
  }
  const at = (phrase, opts) => words[find(phrase, opts).i].s;
  const endOf = (phrase, opts) => words[find(phrase, opts).j].e;
  const voiceEnd = () => (need(), words[words.length - 1].e);

  // ---------- panels and camera ----------
  const panels = {};
  const stage = document.getElementById('stage');
  const world = document.getElementById('world');
  /** register a panel: el placed at world (x, y), ground colour */
  function panel(id, x, y, ground) {
    const el = document.getElementById(id);
    if (!el) throw new Error('No panel #' + id);
    el.classList.add('panel');
    el.style.left = x + 'px'; el.style.top = y + 'px';
    let g = el.querySelector(':scope > .ground');
    if (!g) { g = document.createElement('div'); g.className = 'ground'; el.prepend(g); }
    g.style.background = ground;
    panels[id] = { el, x, y, ground, cx: x + W / 2, cy: y + H / 2 };
    return el;
  }
  let keys = [];
  /** camera keyframes: [{t, panel|x,y, z=1.03, d=.9 (travel time ending at t), e='inOut'}] */
  function camera(k) {
    keys = k.map(o => {
      const pn = o.panel ? panels[o.panel] : null;
      if (o.panel && !pn) throw new Error('camera: no panel ' + o.panel);
      return { t: o.t, x: pn ? pn.cx + (o.dx || 0) : o.x, y: pn ? pn.cy + (o.dy || 0) : o.y, z: o.z ?? 1.03, d: o.d ?? .9, e: o.e || 'inOut' };
    }).sort((a, b) => a.t - b.t);
  }
  function camAt(t) {
    if (!keys.length) return { x: W / 2, y: H / 2, z: 1.03 };
    let c = { ...keys[0] };
    for (let i = 1; i < keys.length; i++) {
      // a move never starts before the previous keyframe is reached
      const k = keys[i], s = Math.min(k.t - .05, Math.max(k.t - k.d, keys[i - 1].t));
      if (t <= s) break;
      const q = ease[k.e](clamp((t - s) / (k.t - s)));
      c = { x: lerp(c.x, k.x, q), y: lerp(c.y, k.y, q), z: lerp(c.z, k.z, q) };
      if (t < k.t) break;
    }
    // something is always moving: a slow drift and breathing zoom under every scene
    c.x += Math.sin(t * .42) * 7 + Math.sin(t * 1.13) * 2;
    c.y += Math.cos(t * .37) * 9;
    c.z *= 1 + Math.sin(t * .29) * .006;
    return c;
  }
  function groundAt(t) {
    const c = camAt(t); let best = null, bd = Infinity;
    for (const id in panels) { const pn = panels[id]; const d = Math.hypot(pn.cx - c.x, pn.cy - c.y); if (d < bd) { bd = d; best = pn; } }
    return best ? best.ground : '#F7F4EC';
  }
  function isDark(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex).trim()); if (!m) return false;
    const v = parseInt(m[1], 16), r = (v >> 16) / 255, g = ((v >> 8) & 255) / 255, b = (v & 255) / 255;
    const lin = c => (c <= .03928 ? c / 12.92 : Math.pow((c + .055) / 1.055, 2.4));
    return .2126 * lin(r) + .7152 * lin(g) + .0722 * lin(b) < .35;
  }

  // ---------- hook title and captions ----------
  let hookCfg = null;
  const hookEl = document.createElement('div'); hookEl.id = 'bv-hook';
  const capEl = document.createElement('div'); capEl.id = 'bv-cap';
  stage.appendChild(hookEl); stage.appendChild(capEl);
  /** one big Lora hook title. {html, until, y=380, from=0} */
  function hook(cfg) { hookCfg = { from: 0, y: 380, ...cfg }; hookEl.innerHTML = cfg.html; hookEl.style.top = hookCfg.y + 'px'; }

  const WEAK = new Set(['the', 'a', 'an', 'to', 'of', 'and', 'at', 'in', 'on', 'if', 'so', 'but', 'or', 'we', 'you', 'your', "you're", 'is', 'are', 'it', 'have', 'for', 'with', 'like', 'that', 'this', 'our', 'my']);
  let groups = [], capCfg = { y: 1330, from: null, hide: [] };
  function buildCaptions() {
    if (!DATA) return;
    groups = []; let g = [];
    const flush = () => { if (g.length) groups.push(g); g = []; };
    for (let i = 0; i < words.length; i++) {
      const w = words[i], prev = words[i - 1];
      if (g.length) {
        const gap = w.s - prev.e, text = g.map(x => x.w).join(' ');
        const punct = /[.,;:!?]$/.test(prev.w);
        const full = g.length >= 4 || (g.length >= 2 && (text + ' ' + w.w).length > 22);
        const glued = /^seville,?$/i.test(prev.w) && /^spain/i.test(w.w); // always "Seville, Spain" together
        if (!glued && (gap > .32 || (punct && g.length >= 2) || prev.cut)) flush();
        else if (full) {
          // never end a caption on a small word ("the", "to", "and"): carry it to the next line
          const carry = g.length > 2 && WEAK.has(norm(g[g.length - 1].w)) ? g.pop() : null;
          flush(); if (carry) g.push(carry);
        }
      }
      g.push(w);
    }
    flush();
    // each caption stays up until the next one starts (or a beat after its last word)
    groups = groups.map((g, k) => ({
      s: g[0].s,
      e: k + 1 < groups.length ? Math.min(groups[k + 1][0].s, g[g.length - 1].e + .6) : g[g.length - 1].e + .6,
      text: g.map(x => x.w).join(' ').replace(/[,;:]$/, '').replace(/\s+([,.!?])/g, '$1'),
    }));
  }
  /** caption options: {y, from (seconds, default = when the hook title ends), hide: [[t0,t1], ...]} */
  function captions(cfg) { Object.assign(capCfg, cfg); }

  // ---------- sound cues (read by `bv sound`) ----------
  const cues = { sfx: [], music: null, duration: null };
  /** a sound effect at time t: stamp, paper, pop, ding, whoosh, swoosh, tick, coins, tear, click, chime, thud */
  function sfx(type, t, opts = {}) { cues.sfx.push({ type, t: +t.toFixed(4), gain: opts.gain ?? 0, seed: opts.seed ?? cues.sfx.length }); }
  /** music made from scratch: {mood: cute|nostalgic|warm, sections: [{t, energy: bare|quiet|full}], endChord: t} */
  function music(cfg) { cues.music = cfg; }

  // ---------- frame loop ----------
  const frameFns = [];
  const onFrame = fn => frameFns.push(fn);
  let duration = null;
  function setDuration(d) { duration = d; cues.duration = +d.toFixed(3); }

  function seek(t) {
    for (const fn of frameFns) fn(t);
    const c = camAt(t);
    world.style.transform = `translate(${(W / 2 - c.x * c.z).toFixed(2)}px,${(H / 2 - c.y * c.z).toFixed(2)}px) scale(${c.z.toFixed(5)})`;
    const dark = isDark(groundAt(t));
    // hook title: lands in the first frames, holds, then lifts away
    if (hookCfg) {
      const inP = p(t, hookCfg.from, .45, 'back'), outP = p(t, hookCfg.until - .35, .35, 'in');
      const vis = t < hookCfg.until + .01;
      hookEl.style.display = vis ? 'block' : 'none';
      hookEl.className = dark ? 'on-dark' : 'on-light';
      tf(hookEl, { y: (1 - inP) * 40 - outP * 30, s: .94 + .06 * inP, o: Math.min(p(t, hookCfg.from, .2, 'linear'), 1 - outP) });
    }
    // captions
    const from = capCfg.from ?? (hookCfg ? hookCfg.until : 0);
    const hidden = t < from || capCfg.hide.some(([a, b]) => t >= a && t < b);
    const g = hidden ? null : groups.find(g => t >= g.s && t < g.e);
    if (g) {
      if (capEl.textContent !== g.text) capEl.textContent = g.text;
      capEl.className = dark ? 'on-dark' : 'on-light';
      capEl.style.display = 'block';
      capEl.style.top = capCfg.y + 'px';
      const q = p(t, g.s, .12, 'out');
      tf(capEl, { y: (1 - q) * 10, o: q });
    } else capEl.style.display = 'none';
    BV.t = t;
  }

  function safeOverlay() {
    const o = document.createElement('div'); o.id = 'bv-safe';
    const box = (css, bg) => { const d = document.createElement('div'); Object.assign(d.style, css, { background: bg }); o.appendChild(d); };
    const red = 'rgba(255,0,0,.38)';
    box({ left: 0, top: 0, width: '1080px', height: '280px' }, red);          // IG header
    box({ left: 0, top: '1440px', width: '1080px', height: '480px' }, red);   // caption / username block (TikTok runs higher)
    box({ left: 0, top: '280px', width: '90px', height: '1160px' }, red);
    box({ left: '990px', top: '280px', width: '90px', height: '1160px' }, red);
    box({ left: '900px', top: '800px', width: '90px', height: '640px' }, red); // like/comment/share column
    box({ left: 0, top: '240px', width: '1080px', height: '1440px', outline: '3px dashed rgba(0,0,255,.8)', outlineOffset: '-3px' }, 'transparent'); // grid 3:4 crop
    stage.appendChild(o);
  }

  // ---------- start ----------
  async function start() {
    buildCaptions();
    if (duration == null) setDuration(DATA ? voiceEnd() + 2.5 : 10);
    if (qs.get('safe') === '1') safeOverlay();
    await document.fonts.ready;
    // make sure every face the page uses is really loaded (never a faked bold or italic)
    await Promise.all(['400 60px Poppins', '600 60px Poppins', '400 110px Lora', 'italic 400 110px Lora'].map(f => document.fonts.load(f)));
    seek(+(qs.get('t') || 0));
    BV.ready = true;
    if (!qs.has('render') && !qs.has('t')) livePreview();
  }

  // live preview in a browser: plays in real time with out/mix.wav if it exists; space = play/pause, click = scrub
  function livePreview() {
    const audio = new Audio('out/mix.wav'); let playing = false, t0 = 0, base = 0;
    const bar = document.createElement('div');
    Object.assign(bar.style, { position: 'fixed', left: 0, bottom: 0, height: '18px', width: '1080px', background: 'rgba(0,0,0,.25)', zIndex: 100, cursor: 'pointer' });
    const fill = document.createElement('div'); Object.assign(fill.style, { height: '100%', width: '0', background: '#0000FF' }); bar.appendChild(fill);
    document.body.appendChild(bar);
    const now = () => (playing ? base + (performance.now() - t0) / 1000 : base);
    const loop = () => { const t = now(); if (t >= duration) { playing = false; base = 0; audio.pause(); } seek(Math.min(t, duration)); fill.style.width = (t / duration * 100) + '%'; requestAnimationFrame(loop); };
    const toggle = () => { if (playing) { base = now(); playing = false; audio.pause(); } else { t0 = performance.now(); playing = true; audio.currentTime = base; audio.play().catch(() => {}); } };
    addEventListener('keydown', e => { if (e.code === 'Space') { e.preventDefault(); toggle(); } });
    bar.addEventListener('click', e => { base = e.offsetX / 1080 * duration; t0 = performance.now(); audio.currentTime = base; });
    stage.addEventListener('click', toggle);
    requestAnimationFrame(loop);
  }

  const exportCues = () => ({ ...cues, duration, words: DATA ? DATA.words.length : 0, captions: groups.map(g => ({ s: +g.s.toFixed(3), text: g.text })) });

  window.BV = { W, H, words, ease, clamp, lerp, p, tw, tf, at, endOf, voiceEnd, panel, camera, camAt, groundAt, isDark, hook, captions,
    sfx, music, onFrame, setDuration, get duration() { return duration; }, seek, start, exportCues, ready: false, t: 0 };
})();
