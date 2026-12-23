// baterna.ia sem o PC.
// Dentro do app do iPhone (ou no navegador com ?app=1) este arquivo faz o papel do server.py:
//   - guarda os ajustes no aparelho (localStorage);
//   - toca o som da bateria (Web Audio, mesmas regras do servidor: camadas de força, alternância,
//     curva de volume, limite de vozes, chimbal aberto/fechado);
//   - recebe as batidas do Arduino por MIDI (Web MIDI no Chrome; no iPhone, a ponte nativa do app);
//   - manda os ajustes de volta ao Arduino por MIDI SysEx (F0 7D "SET ..." F7).
// O painel continua chamando fetch('/api/...') e EventSource('/events'): os dois são atendidos aqui.
(function () {
  'use strict';
  const qs = new URLSearchParams(location.search);
  if (!window.BADRUMS_APP && !qs.has('app')) return;
  window.BADRUMS_APP = true;

  // Ajustes de tela do app (celular e tablet). O painel do PC não é afetado.
  // No celular deitado a bateria 3D ocupa a tela e os cartões (última batida, kit) ficam embaixo.
  // Na tela cheia com música (bateria + pista): a pista fica numa coluna à direita (ou em cima, em pé),
  // e o painel da música fica compacto embaixo, sem cobrir a pista. "Mais" abre volumes e chimbal.
  const css = document.createElement('style');
  css.textContent = `
    html #k3Scope { display: none !important; }   /* sinal ao vivo: precisa da serial do PC */
    html .k3m-more { display: none; }
    @media (max-height: 560px) and (orientation: landscape) {
      html body[data-mode="play"] .bento { order: 5; }
      html body[data-mode="play"] .stage > .ph { padding: 0 0 6px; min-height: 0; }
      html body[data-mode="play"] .stage > .ph h2, html body[data-mode="play"] .stage .skin { display: none; }
      html body[data-mode="play"] .kit3d, html body[data-mode="play"] .real {
        width: 100%; aspect-ratio: auto; height: calc(100dvh - var(--head-h) - 64px); border-radius: 14px; }
      html body[data-mode="play"] .workspace { padding-top: 6px; }
      /* música: a barra de cima rola junto (não fica presa cobrindo a pista), os controles da música
         saem de cima das notas e viram uma faixa acima da pista, e a pista ocupa a altura da tela */
      html .titlebar, html .module { position: static; }
      html .hw:not(.hw-mini) { display: flex; flex-direction: column; }
      html .hw:not(.hw-mini) .hwdock { position: static; align-self: center; margin: 6px 0 2px; padding: 3px; }
      html .hw:not(.hw-mini) .hwdock button { width: 36px; height: 36px; }
      html .hw:not(.hw-mini) .hwdock .play { width: 44px; height: 44px; }
      html body[data-mode="train"] .hw:not(.hw-mini) canvas#highway { height: calc(100dvh - 66px) !important; }
      /* tela cheia + música */
      html body.k3full .hw.hw-mini { top: 58px; bottom: 8px; right: 8px; height: auto; width: min(320px, 31vw); border-radius: 14px; }
      html body.k3full .k3mus:not([hidden]) { left: 8px; right: auto; bottom: 52px; width: calc(100vw - min(320px, 31vw) - 28px);
        padding: 6px 8px; gap: 5px; border-radius: 14px; }
      html body.k3full .k3fbar { left: 8px; right: auto; bottom: 8px; padding: 4px; gap: 4px; max-width: calc(100vw - min(320px, 31vw) - 28px); }
      html .k3fbar button { height: 30px; padding: 0 10px; font-size: 12px; }
      html .k3fbar .k3f-kit b { display: inline-block; max-width: 64px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: middle; font-size: 12px; }
      html .k3cam { top: 8px; left: 8px; }
      html .k3look-btn { top: 8px; right: 8px; }
      html .k3full-btn, html body.k3full .k3full-btn { top: 8px; }
    }
    /* tela cheia + música, em telas pequenas (celular deitado ou em pé): painel compacto */
    @media (max-height: 560px) and (orientation: landscape), (max-width: 720px) {
      html body.k3full .k3mus .k3m-line { gap: 5px; flex-wrap: wrap; }
      html body.k3full .k3mus .k3m-lv button { height: 24px; padding: 0 7px; font-size: 11px; }
      html body.k3full .k3mus .k3m-ctl button, html body.k3full .k3mus .k3m-sk, html body.k3full .k3mus .k3m-metro { height: 28px; min-width: 30px; padding: 0 7px; }
      html body.k3full .k3mus select { max-width: 150px; font-size: 12px; }
      html body.k3full .k3mus:not(.k3m-open) .k3m-vol, html body.k3full .k3mus:not(.k3m-open) .k3m-hhline,
      html body.k3full .k3mus:not(.k3m-open) .hwSpeed { display: none; }
      html .k3m-more { display: inline-block; height: 28px; padding: 0 10px; border: 0; border-radius: 999px; background: rgba(255,255,255,.12); color: #fff; font: 700 12px var(--font); }
      html .k3mus.k3m-open .k3m-more { background: #fff; color: #111; }
    }
    /* em pé (celular ou tablet): pista em cima, painel e botões embaixo ocupando a largura */
    @media (orientation: portrait) and (max-width: 1100px) {
      html body.k3full .hw.hw-mini { top: 58px; right: 8px; left: auto; width: min(560px, calc(100vw - 16px)); height: 42dvh; border-radius: 14px; }
      html body.k3full .k3mus:not([hidden]) { left: 8px; right: 8px; width: auto; bottom: 60px; }
      html body.k3full .k3fbar { left: 8px; right: 8px; bottom: 8px; overflow-x: auto; scrollbar-width: none; }
      html body.k3full .k3fbar > * { flex: none; }
      html .k3cam { max-width: calc(100% - 16px); overflow-x: auto; top: 8px; left: 8px; scrollbar-width: none; }
      html .k3look-btn, html .k3full-btn, html body.k3full .k3full-btn { top: 52px; }
      html body.k3full .hw.hw-mini { top: 96px; }
    }
    /* música tocando na tela cheia: só uma pílula com pausar/recomeçar/voltar/avançar; pausou, volta o painel todo */
    html #k3mini { display: none; }
    html body.k3full.k3play #k3mini { display: flex; position: fixed; left: 50%; bottom: 14px; transform: translateX(-50%); z-index: 904;
      align-items: center; gap: 4px; padding: 5px; border-radius: 999px; background: rgba(14, 13, 12, 0.72);
      -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); color: #fff; box-shadow: 0 10px 30px rgba(0,0,0,.3); }
    html #k3mini button { height: 40px; min-width: 40px; padding: 0 12px; border: 0; border-radius: 999px; background: rgba(255,255,255,.12);
      color: #fff; font: 700 14px var(--font); cursor: pointer; }
    html #k3mini button.pause { background: var(--accent); color: var(--accent-ink); }
    html #k3mini span { font: 600 12px var(--mono); color: rgba(255,255,255,.8); padding: 0 8px; white-space: nowrap; }
    html body.k3full.k3play .k3mus, html body.k3full.k3play .k3fbar, html body.k3full.k3play #camSeg,
    html body.k3full.k3play .k3look-btn, html body.k3full.k3play .k3full-btn, html body.k3full.k3play .k3look { display: none !important; }
    @media (max-height: 560px) and (orientation: landscape) {
      html body.k3full.k3play .hw.hw-mini { top: 8px; }
      html body.k3full.k3play #k3mini { left: calc((100vw - min(320px, 31vw) - 8px) / 2); bottom: 10px; }
    }
    @media (orientation: portrait) and (max-width: 1100px) {
      html body.k3full.k3play .hw.hw-mini { top: 8px; }
    }
    @media (max-width: 720px) and (orientation: portrait) {
      html .titlebar, html .module { position: static; }
      html .hw:not(.hw-mini) { display: flex; flex-direction: column; }
      html .hw:not(.hw-mini) .hwdock { position: static; align-self: center; margin: 8px 0 2px; }
      html body[data-mode="train"] .songhead.has-art { padding-right: 14px; }
      html .songhead .sh-main { flex: 1; }
      html body[data-mode="train"] .hw:not(.hw-mini) canvas#highway { height: min(62dvh, 560px) !important; }
    }`;
  (document.head || document.documentElement).appendChild(css);
  // botão "Mais" no painel da música (telas pequenas): mostra/esconde volumes, chimbal e velocidade da pista
  function addMore() {
    const mus = document.getElementById('k3Mus');
    if (!mus || mus.querySelector('.k3m-more')) return !!mus;
    const hh = document.getElementById('k3mHh'); if (hh && hh.parentElement) hh.parentElement.classList.add('k3m-hhline');
    const b = document.createElement('button'); b.className = 'k3m-more'; b.type = 'button'; b.textContent = 'Mais';
    b.onclick = () => mus.classList.toggle('k3m-open');
    const ctl = mus.querySelectorAll('.k3m-line')[1]; (ctl || mus).appendChild(b);
    return true;
  }
  if (!addMore()) document.addEventListener('DOMContentLoaded', addMore);
  // pílula de controles enquanto a música toca na tela cheia
  function addMini() {
    const view = document.getElementById('view-3d');
    if (!view || document.getElementById('k3mini')) return !!view;
    const d = document.createElement('div'); d.id = 'k3mini'; d.setAttribute('role', 'group'); d.setAttribute('aria-label', 'Controles da música');
    d.innerHTML = '<button class="pause" data-a="pause" aria-label="Pausar">❚❚ Pausar</button><button data-a="restart" aria-label="Recomeçar">↺</button>'
      + '<button data-a="back" aria-label="Voltar 10 s">−10s</button><button data-a="fwd" aria-label="Avançar 10 s">+10s</button>'
      + '<span id="k3miniTime"></span><button data-a="stop" aria-label="Parar">■</button>';
    const click = (id) => { const b = document.getElementById(id); if (b) b.click(); };
    d.onclick = (e) => {
      const a = e.target.closest('button')?.dataset.a; if (!a) return;
      if (a === 'pause') click('k3mPause');
      else if (a === 'back') click('k3mBack');
      else if (a === 'fwd') click('k3mFwd');
      else if (a === 'stop') click('k3mStop');
      else if (a === 'restart') { const demo = typeof train !== 'undefined' && train.demo; click('k3mStop'); click(demo ? 'k3mListen' : 'k3mPlay'); }
      setTimeout(tick, 30);
    };
    view.appendChild(d);
    return true;
  }
  function tick() {
    if (typeof train === 'undefined' || !document.body) return;
    const on = document.body.classList.contains('k3full') && !!(train.running || train.waiting);
    document.body.classList.toggle('k3play', on);
    if (on) { const t = document.getElementById('k3mTime'), m = document.getElementById('k3miniTime'); if (t && m && m.textContent !== t.textContent) m.textContent = t.textContent; }
  }
  if (!addMini()) document.addEventListener('DOMContentLoaded', addMini);
  setInterval(tick, 250);
  // ao começar a música no celular, a pista vem para a tela inteira (ela fica no meio de uma página comprida)
  document.addEventListener('click', (e) => {
    if (!e.target.closest || !e.target.closest('#trainStart, #trainDemo')) return;
    if (!matchMedia('(max-height: 560px), (max-width: 720px)').matches) return;
    setTimeout(() => { const hw = document.querySelector('.hw:not(.hw-mini)'); if (hw) hw.scrollIntoView({ block: 'start', behavior: 'smooth' }); }, 60);
  }, true);

  /* ---------- constantes (iguais ao server.py) ---------- */
  const NUM_PADS = 8, KICK_PAD = 7, HIHAT_PAD = 4;
  const PAD_KEYS = ['en', 'thr', 'peak', 'mask', 'decay', 'max', 'vel', 'inv', 'vol', 'con', 'rel'];
  const SOUND_KEYS = ['vol', 'con'];
  const KICK_KEYS = ['vel', 'mask', 'inv', 'rel'];
  const GLOBAL_DEFAULTS = { master: 0.8, gamma: 0.8, sens: 100, gain: 0, fast: 0, rise: 8, late: 0, latek: 300, xtalk: 35, xwin: 40, xhold: 3, ref: -1,
    studio: 0, reverb: 30, room: 50, ambvol: 30, bass: 0, treble: 0, hhinv: 0, hhopen: 0, vary: 1, hpf: 0, auto: 2.0, midi: 1 };
  const FIRMWARE_GLOBALS = ['xtalk', 'xwin', 'xhold', 'ref', 'gain', 'fast', 'rise', 'late', 'latek', 'hpf', 'auto', 'hhinv', 'hhopen'];
  const AMBIENTS = ['none', 'sala', 'chuva', 'vinil', 'drone'];
  const PRESET_GLOBALS = ['master', 'gamma', 'sens', 'xtalk', 'xwin', 'xhold', 'studio', 'reverb', 'room', 'ambvol', 'ambient', 'kit'];
  const PIECES = ['0', '1', '2', '3', '4', '5', '6', '7', 'hh_open', 'hh_pedal'];
  // humanize.py
  const LAYER_EDGES = [48, 92];
  const PITCH = [1.0, 0.989, 1.010, 0.996];
  const CUTOFF = [[2300, 2000, 2700, 2500], [6000, 5200, 7000, 6500], [null, 15000, 11000, 18000]];
  // notas que chegam por MIDI -> peça (o firmware manda as primeiras de cada linha; as outras são de módulos comuns)
  const NOTE_PAD = {};
  [[0, 38, 40, 37], [1, 48, 50], [2, 45, 47], [3, 43, 41], [4, 42, 46], [5, 49, 57, 52, 55], [6, 51, 59, 53], [7, 36, 35]]
    .forEach(([pad, ...notes]) => notes.forEach((n) => { NOTE_PAD[n] = pad; }));

  const defaultPad = (i) => i === KICK_PAD
    ? { en: 1, vel: 100, mask: 40, inv: 0, rel: 20, vol: 100, con: 100 }
    : { en: i === 0 ? 1 : 0, thr: 40, peak: 4000, mask: 20, decay: 5, max: 900, vol: 100, con: 100 };
  const defaultCfg = () => ({ pads: Array.from({ length: NUM_PADS }, (_, i) => defaultPad(i)), kitmap: {}, pins: [3, 5, 9, 4, 2, 0, 7],
    kickpins: [6, 2], hhpins: [8, 10], ambient: 'sala', kit: 'acustica', xm: {}, xk: {}, ...GLOBAL_DEFAULTS });

  /* ---------- guardar no aparelho ---------- */
  const store = {
    get(k, d) { try { const v = localStorage.getItem('badrums.' + k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem('badrums.' + k, JSON.stringify(v)); } catch (e) { /* cheio */ } },
  };
  let cfg = defaultCfg(), presets = {}, progress = {}, kits = [];
  const status = { connected: false, port: null };
  const power = { on: true };
  const hihat = { used: false, closed: true, raw: null, auto: false, shut: false, voice: null };

  const realFetch = window.fetch.bind(window);
  // app-config.json: ajustes, presets e progresso copiados do PC quando o app foi montado (tools/montar_app.py)
  const ready = realFetch('/app-config.json').then((r) => (r.ok ? r.json() : {})).catch(() => ({})).then((pc) => {
    kits = (pc.kits || [{ id: 'acustica', name: 'Acústica', desc: '' }]).filter((k) => k.id !== 'padrao');
    const base = defaultCfg();
    const saved = store.get('cfg', null) || pc.cfg || {};
    for (const k of Object.keys(base)) if (k !== 'pads' && saved[k] !== undefined) base[k] = saved[k];
    (saved.pads || []).slice(0, NUM_PADS).forEach((p, i) => Object.assign(base.pads[i], pick(p, PAD_KEYS)));
    if (!kits.some((k) => k.id === base.kit)) base.kit = kits[0].id;
    if (!AMBIENTS.includes(base.ambient)) base.ambient = 'sala';
    cfg = base;
    presets = store.get('presets', null) || pc.presets || {};
    progress = store.get('progress', null) || pc.progress || {};
    window.BADRUMS_SONG_EXT = pc.songExt || 'ogg';
    loadKit(cfg.kit);
  });
  const saveCfg = () => store.set('cfg', cfg);
  function pick(o, keys) { const out = {}; for (const k of keys) if (o && o[k] !== undefined) out[k] = o[k]; return out; }

  /* ---------- eventos para o painel (substitui o /events do servidor) ---------- */
  const listeners = new Set();
  function broadcast(msg) {
    const ev = { data: JSON.stringify(msg) };
    for (const es of listeners) { try { if (es.onmessage) es.onmessage(ev); } catch (e) { console.error(e); } }
  }
  const RealES = window.EventSource;
  window.EventSource = function (url, opts) {
    if (String(url).replace(location.origin, '') !== '/events') return new RealES(url, opts);
    const es = { onmessage: null, onerror: null, readyState: 1, close() { listeners.delete(es); es.readyState = 2; }, addEventListener() {} };
    listeners.add(es);
    return es;
  };

  /* ---------- som ---------- */
  const AC = window.AudioContext || window.webkitAudioContext;
  const ctx = new AC({ latencyHint: 'interactive' });
  const unlock = () => { if (ctx.state !== 'running') ctx.resume(); };
  ['pointerdown', 'touchend', 'keydown'].forEach((t) => window.addEventListener(t, unlock, { capture: true, passive: true }));
  const out = ctx.createDynamicsCompressor();     // segura os picos de muitas batidas juntas
  out.threshold.value = -3; out.knee.value = 6; out.ratio.value = 8; out.attack.value = 0.002; out.release.value = 0.12;
  out.connect(ctx.destination);
  const drive = ctx.createWaveShaper();           // volume geral acima de 100%: saturação suave (tanh), como o servidor
  drive.connect(out);
  const bus = ctx.createGain();                   // todas as batidas passam aqui
  const dryG = ctx.createGain(), wetG = ctx.createGain(), verb = ctx.createConvolver();
  // graves e agudos (aba Som): prateleiras antes do reverb
  const loSh = ctx.createBiquadFilter(), hiSh = ctx.createBiquadFilter();
  loSh.type = 'lowshelf'; loSh.frequency.value = 180; hiSh.type = 'highshelf'; hiSh.frequency.value = 4000;
  bus.connect(loSh); loSh.connect(hiSh);
  hiSh.connect(dryG); dryG.connect(drive);
  hiSh.connect(verb); verb.connect(wetG); wetG.connect(drive);
  const applyTone = () => { loSh.gain.value = +cfg.bass || 0; hiSh.gain.value = +cfg.treble || 0; };
  const ambG = ctx.createGain(); ambG.connect(out);
  let ambSrc = null, ambKind = null, verbRoom = null;

  function applyMaster() {
    const d = Math.max(1, Number(cfg.master) || 0);
    if (d > 1) {
      const n = 1024, curve = new Float32Array(n);
      for (let i = 0; i < n; i++) { const x = i / (n - 1) * 2 - 1; curve[i] = Math.tanh(x * d) / Math.tanh(d); }
      drive.curve = curve;
    } else drive.curve = null;
  }
  // resposta ao impulso da sala (make_ir do servidor): ruído que decai, com as primeiras reflexões
  function makeIr(room) {
    const sr = ctx.sampleRate, len = 0.25 + room / 100 * 2.0, n = Math.floor(sr * len);
    const buf = ctx.createBuffer(2, n, sr);
    for (let c = 0; c < 2; c++) {
      const d = buf.getChannelData(c);
      let seed = 11 + c, a = 0, b = 0, cc = 0, dd = 0, ee = 0;
      const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 * 2 - 1; };
      for (let i = 0; i < n; i++) {
        const x = rnd(); ee = dd; dd = cc; cc = b; b = a; a = x;   // média de 6 suaviza o chiado
        d[i] = (a + b + cc + dd + ee + x) / 6 * Math.exp(-(i / sr) / (len / 3.2));
      }
      for (const [ms, g] of [[11, 0.7], [17, 0.5], [23, 0.4]]) d[Math.floor(sr * ms / 1000 * (1 + 0.1 * (c + 1)))] += g * 0.6;
    }
    return buf;
  }
  function applyStudio() {
    const on = !!cfg.studio && cfg.reverb > 0, mix = on ? cfg.reverb / 100 : 0;
    if (on && verbRoom !== cfg.room) { verb.buffer = makeIr(cfg.room); verbRoom = cfg.room; }
    dryG.gain.value = 1 - 0.45 * mix;
    wetG.gain.value = on ? 2.6 * mix : 0;
    updateAmbient();
  }
  // fundo do modo estúdio: loops de ruído gerados aqui (versão simples dos do servidor)
  function ambientBuffer(kind) {
    const sr = ctx.sampleRate, n = sr * 8, buf = ctx.createBuffer(2, n, sr);
    for (let c = 0; c < 2; c++) {
      const d = buf.getChannelData(c);
      let s = 31 + c, lp = 0, lp2 = 0;
      const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647 * 2 - 1; };
      for (let i = 0; i < n; i++) {
        const x = rnd();
        if (kind === 'sala') { lp += (x - lp) * 0.05; d[i] = lp * 2.2; }
        else if (kind === 'chuva') { lp = x - lp2 * 0.6; lp2 = x; d[i] = lp * 0.25 + (Math.random() < 0.0015 ? rnd() * 0.8 : 0); }
        else if (kind === 'vinil') { lp += (x - lp) * 0.3; d[i] = lp * 0.06 + (Math.random() < 0.0004 ? rnd() : 0); }
        else {
          const t = i / sr, lfo = 0.75 + 0.25 * Math.sin(2 * Math.PI * 0.25 * t), det = c * 0.125;
          d[i] = lfo * [[110, 1], [164.81, 0.7], [220, 0.5], [277.18, 0.35], [329.63, 0.25]]
            .reduce((acc, [f, a]) => acc + a * Math.sin(2 * Math.PI * (Math.round(f * 8) / 8 + det) * t), 0) / 2.8;
        }
      }
    }
    return buf;
  }
  function updateAmbient() {
    const kind = cfg.studio && cfg.ambient !== 'none' ? cfg.ambient : null;
    ambG.gain.value = cfg.ambvol / 100 * 0.6 * 0.5;
    if (kind === ambKind) return;
    if (ambSrc) { try { ambSrc.stop(); } catch (e) { /* já parou */ } ambSrc = null; }
    ambKind = kind;
    if (!kind) return;
    ambSrc = ctx.createBufferSource();
    ambSrc.buffer = ambientBuffer(kind);
    ambSrc.loop = true;
    ambSrc.connect(ambG);
    ambSrc.start();
  }

  const samples = {};   // peça -> { buf, gain (normaliza o pico em 0,9) }
  let kitLoading = null;
  function loadKit(name) {
    const job = Promise.all(PIECES.map((p) => realFetch(`/kits/${name}/${p}.wav`)
      .then((r) => { if (!r.ok) throw new Error(r.status); return r.arrayBuffer(); })
      .then((a) => new Promise((ok, bad) => ctx.decodeAudioData(a, ok, bad)))
      .then((buf) => {
        let peak = 0;
        for (let c = 0; c < buf.numberOfChannels; c++) { const d = buf.getChannelData(c); for (let i = 0; i < d.length; i++) { const v = Math.abs(d[i]); if (v > peak) peak = v; } }
        return [p, { buf, gain: 0.9 / (peak || 1) }];
      }).catch(() => null)))
      .then((list) => { if (kitLoading === job) list.forEach((x) => { if (x) samples[x[0]] = x[1]; }); });
    kitLoading = job;
    return job;
  }

  const lastVariant = {};
  function pickVariant(key) {
    const choices = [0, 1, 2, 3].filter((v) => v !== lastVariant[key]);
    const v = choices[Math.floor(Math.random() * choices.length)];
    lastVariant[key] = v;
    return v;
  }
  const layerOf = (vel) => (vel < LAYER_EDGES[0] ? 0 : vel < LAYER_EDGES[1] ? 1 : 2);
  const VOICES = {};
  const voiceLimit = (group) => (group === 'hh' ? [3, 150] : group === 5 || group === 6 ? [8, 300] : [4, 100]);
  function fadeOut(v, ms) {
    if (!v || v.done) return;
    const t = ctx.currentTime;
    v.g.gain.cancelScheduledValues(t);
    v.g.gain.setValueAtTime(v.g.gain.value, t);
    v.g.gain.setTargetAtTime(0, t, ms / 1000 / 3);
    try { v.src.stop(t + ms / 1000 * 1.5); } catch (e) { /* já parou */ }
    v.done = true;
  }
  function play(pad, vel, key) {
    if (key == null && pad === HIHAT_PAD && !hihat.shut && (cfg.hhopen || hihat.auto || (hihat.used && !hihat.closed))) key = 'hh_open';
    const name = key == null ? String(pad) : key;
    const s = samples[name];
    if (!s) return;
    unlock();
    const vary = cfg.vary === undefined ? 1 : cfg.vary;
    const layer = vary ? layerOf(vel) : 2, variant = vary ? pickVariant(name) : 0;
    const src = ctx.createBufferSource();
    src.buffer = s.buf;
    src.playbackRate.value = PITCH[variant];
    let node = src;
    const fc = CUTOFF[layer][variant];
    if (fc && fc < ctx.sampleRate / 2) {
      const f = ctx.createBiquadFilter();
      f.type = 'lowpass'; f.frequency.value = fc; f.Q.value = Math.SQRT1_2;
      node.connect(f); node = f;
    }
    const p = cfg.pads[pad] || {};
    const curve = cfg.gamma * (p.con ?? 100) / 100;
    const vol = Math.min(1, Math.pow(vel / 127, curve) * (p.vol ?? 100) / 100 * Math.min(1, cfg.master));
    const g = ctx.createGain();
    g.gain.value = vol * s.gain;
    node.connect(g); g.connect(bus);
    const group = pad === HIHAT_PAD ? 'hh' : pad;
    const alive = (VOICES[group] || []).filter((v) => !v.done);
    const [voices, fadeMs] = voiceLimit(group);
    while (alive.length > voices - 1) fadeOut(alive.shift(), fadeMs);
    const v = { src, g, done: false };
    src.onended = () => { v.done = true; };
    src.start();
    alive.push(v);
    VOICES[group] = alive;
    if (key === 'hh_open') hihat.voice = v;
  }
  const hhChoke = (ms) => { if (hihat.voice && !hihat.voice.done) fadeOut(hihat.voice, ms); };
  function hihatUpdate(closed) {
    hihat.raw = closed;
    if (closed && !hihat.closed && power.on) {
      hhChoke(110);
      if (hihat.used) play(HIHAT_PAD, 70, 'hh_pedal');
    }
    if (closed) hihat.used = true;
    hihat.closed = closed;
    broadcast({ type: 'hh', closed, used: hihat.used });
  }

  /* ---------- MIDI ---------- */
  function onMidi(data) {
    const st = data[0] & 0xF0;
    if (st === 0x90 && data[2] > 0) {
      const pad = NOTE_PAD[data[1]];
      if (pad === undefined || !power.on) return;
      play(pad, data[2]);
      broadcast({ type: 'hit', pad, vel: data[2], peak: 0, t: Date.now() / 1000 });
    } else if (st === 0xB0 && data[1] === 4) {
      // CC4 = pedal do chimbal (o firmware manda 127 fechado, 0 aberto; já com o "invertido" aplicado)
      const closed = data[2] >= 64;
      if (closed !== hihat.raw) hihatUpdate(closed);
    }
  }
  function setConnected(on, name) {
    status.connected = !!on;
    status.port = on ? (name || 'MIDI') : null;
    broadcast({ type: 'status', ...status });
  }
  // ponte nativa do app do iPhone: o Swift chama estas funções
  window.badrumsMidi = (bytes) => onMidi(bytes);
  window.badrumsMidiStatus = (on, name) => setConnected(on, name);
  const native = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.badrums;

  let midiOut = [];
  if (!native && navigator.requestMIDIAccess) {
    const want = (p) => !qs.get('midi') || p.name.toLowerCase().includes(qs.get('midi').toLowerCase());
    navigator.requestMIDIAccess({ sysex: true }).catch(() => navigator.requestMIDIAccess()).then((acc) => {
      const scan = () => {
        const ins = [...acc.inputs.values()].filter(want);
        ins.forEach((i) => { i.onmidimessage = (e) => onMidi(e.data); });
        midiOut = [...acc.outputs.values()].filter(want);
        setConnected(ins.length > 0, ins.map((i) => i.name).join(', '));
      };
      acc.onstatechange = scan;
      scan();
    }).catch(() => setConnected(false));
  }
  if (native) native.postMessage({ type: 'ready' });

  // ajustes para o Arduino: um SysEx por comando, com um respiro entre eles (como o push_config do servidor)
  const sendQ = [];
  let sending = false;
  function sendCmd(cmd) {
    sendQ.push(cmd);
    if (!sending) pump();
  }
  function pump() {
    const cmd = sendQ.shift();
    if (!cmd) { sending = false; return; }
    sending = true;
    const bytes = [0xF0, 0x7D, ...[...cmd].map((c) => c.charCodeAt(0) & 0x7F), 0xF7];
    if (window.badrumsApp) { window.badrumsApp.sent.push(cmd); if (window.badrumsApp.sent.length > 50) window.badrumsApp.sent.shift(); }
    if (native) native.postMessage({ type: 'sysex', bytes });
    else midiOut.forEach((o) => { try { o.send(bytes); } catch (e) { /* sem permissão de SysEx */ } });
    setTimeout(pump, 15);
  }
  function fwValue(i, key) {
    let value = cfg.pads[i][key];
    if (key === 'thr') value = Math.max(5, Math.min(600, Math.round(value * cfg.sens / 100)));
    else if (key === 'max') value = Math.min(1023, Math.max(value, fwValue(i, 'thr') + 15));
    return Math.round(value);
  }
  const fwGlobal = (key) => (key === 'auto' ? Math.round(Number(cfg[key]) * 10) : Math.round(Number(cfg[key])));
  function pushThresholds() {
    for (let i = 0; i < NUM_PADS; i++) if (i !== KICK_PAD) { sendCmd(`SET ${i} thr ${fwValue(i, 'thr')}`); sendCmd(`SET ${i} max ${fwValue(i, 'max')}`); }
  }
  function pushConfig() {
    sendCmd(`SET pedalpins ${cfg.kickpins[0]} ${cfg.kickpins[1]}`);
    sendCmd(`SET hhpins ${cfg.hhpins[0]} ${cfg.hhpins[1]}`);
    cfg.pins.forEach((n, i) => sendCmd(`SET ${i} pin ${n}`));
    cfg.pads.forEach((p, i) => {
      sendCmd(`SET ${i} en ${p.en ? 1 : 0}`);
      for (const k of (i === KICK_PAD ? KICK_KEYS : ['thr', 'peak', 'mask', 'decay', 'max'])) sendCmd(`SET ${i} ${k} ${fwValue(i, k)}`);
    });
    for (const k of FIRMWARE_GLOBALS) sendCmd(`SET ${k} ${fwGlobal(k)}`);
    sendCmd('SET xm clear');
    for (const [pair, pct] of Object.entries(cfg.xm)) { const [s, d] = pair.split(':'); sendCmd(`SET xm ${+s} ${+d} ${+pct}`); }
    sendCmd('SET kick clear');
    for (const [pad, amp] of Object.entries(cfg.xk)) sendCmd(`SET kick ${+pad} ${+amp}`);
  }

  /* ---------- /api ---------- */
  const json = (obj, code) => new Response(JSON.stringify(obj), { status: code || 200, headers: { 'Content-Type': 'application/json' } });
  const presetList = () => Object.entries(presets).map(([name, p]) => ({ name, saved: p.saved || '' }));
  function snapshot() {
    const d = new Date(), z = (n) => String(n).padStart(2, '0');
    return { pads: cfg.pads.map((p) => ({ ...p })), ...pick(cfg, PRESET_GLOBALS),
      saved: `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}` };
  }
  function applySnapshot(snap) {
    (snap.pads || []).slice(0, NUM_PADS).forEach((p, i) => Object.assign(cfg.pads[i], pick(p, PAD_KEYS)));
    for (const k of PRESET_GLOBALS) {
      if (snap[k] === undefined) continue;
      if (k === 'ambient' && !AMBIENTS.includes(snap[k])) continue;
      if (k === 'kit' && !kits.some((x) => x.id === snap[k])) continue;
      cfg[k] = snap[k];
    }
    saveCfg(); pushConfig(); loadKit(cfg.kit); applyMaster(); applyStudio(); applyTone();
    broadcast({ type: 'cfg', cfg });
  }
  function swapParts(i, j) {
    [cfg.pads[i], cfg.pads[j]] = [cfg.pads[j], cfg.pads[i]];
    [cfg.pins[i], cfg.pins[j]] = [cfg.pins[j], cfg.pins[i]];
  }
  const validPair = (v) => Array.isArray(v) && v.length === 2 && v.every((n) => n >= 0 && n <= 13) && +v[0] !== +v[1];

  function postConfig(body) {
    const pad = body.pad;
    for (const [key, value] of Object.entries(body)) {
      if ((key === 'kickpins' || key === 'hhpins') && validPair(value)) {
        cfg[key] = value.map(Number);
        sendCmd(`SET ${key === 'kickpins' ? 'pedalpins' : 'hhpins'} ${cfg[key][0]} ${cfg[key][1]}`);
      } else if (key === 'swap') {
        const [i, j] = value.map(Number);
        if (i >= 0 && i < 7 && j >= 0 && j < 7 && i !== j) { swapParts(i, j); pushConfig(); broadcast({ type: 'cfg', cfg }); }
      } else if (key === 'pins' && Array.isArray(value) && value.length === 7) {
        value.map(Number).forEach((n, i) => { if (cfg.pins[i] !== n) { cfg.pins[i] = n; sendCmd(`SET ${i} pin ${n}`); } });
      } else if (key === 'kit') {
        if (kits.some((k) => k.id === String(value)) && cfg.kit !== String(value)) {
          cfg.kit = String(value);
          loadKit(cfg.kit).then(() => broadcast({ type: 'cfg', cfg }));
        }
      } else if (key === 'ambient' && AMBIENTS.includes(String(value))) {
        cfg.ambient = String(value); updateAmbient();
      } else if (key in GLOBAL_DEFAULTS) {
        const old = Number(cfg[key] || 0);
        cfg[key] = Number(value);
        if (key === 'gain' && !!old !== !!cfg[key]) {
          const f = cfg[key] ? 2 : 0.5;
          cfg.pads.forEach((p, i) => {
            if (i === KICK_PAD) return;
            p.thr = Math.max(5, Math.min(300, Math.round(p.thr * f)));
            p.max = Math.max(20, Math.min(1023, Math.round(p.max * f)));
            sendCmd(`SET ${i} thr ${fwValue(i, 'thr')}`); sendCmd(`SET ${i} max ${fwValue(i, 'max')}`);
          });
          for (const k of Object.keys(cfg.xk)) { cfg.xk[k] = Math.max(1, Math.min(1023, Math.round(cfg.xk[k] * f))); sendCmd(`SET kick ${k} ${cfg.xk[k]}`); }
        }
        if (key === 'master') applyMaster();
        if (FIRMWARE_GLOBALS.includes(key)) sendCmd(`SET ${key} ${fwGlobal(key)}`);
        if (['studio', 'reverb', 'room', 'ambvol'].includes(key)) applyStudio();
        if (key === 'bass' || key === 'treble') applyTone();
        if (key === 'sens') pushThresholds();
      } else if (PAD_KEYS.includes(key) && pad != null && +pad >= 0 && +pad < NUM_PADS) {
        cfg.pads[+pad][key] = Math.round(Number(value));
        if (!SOUND_KEYS.includes(key)) sendCmd(`SET ${+pad} ${key} ${fwValue(+pad, key)}`);
        if (key === 'thr' && +pad !== KICK_PAD) sendCmd(`SET ${+pad} max ${fwValue(+pad, 'max')}`);
      }
      // pedalscan, learn, tail: dependem de ler a serial do Arduino, que o celular não abre (só no PC)
    }
    saveCfg();
    return { cfg };
  }

  async function api(method, path, body) {
    await ready;
    const url = new URL(path, location.origin);
    const p = url.pathname;
    if (method === 'GET') {
      if (p === '/api/state') {
        return json({ cfg, status, on: power.on, image: !!store.get('kitImage', null), hh: { closed: hihat.closed, raw: hihat.raw }, kits });
      }
      if (p === '/api/presets') return json({ presets: presetList() });
      if (p === '/api/progress') return json(progress);
      if (p === '/api/playlog') return json({ log: [], sounds: {}, num: 0, master: cfg.master });
      throw new TypeError('só no PC');   // /api/diag, /api/levels: o painel desiste em silêncio
    }
    if (p === '/api/config') return json(postConfig(body || {}));
    if (p === '/api/kitmap') {
      const clean = {};
      for (const [k, s] of Object.entries((body && body.map) || {})) if (/^\d+$/.test(k) && +k < NUM_PADS) clean[k] = { x: +s.x, y: +s.y, d: +s.d };
      cfg.kitmap = clean; saveCfg();
      return json({ kitmap: clean });
    }
    if (p === '/api/test') { play(+(body.pad || 0), +(body.vel || 100)); return json({ ok: true }); }
    if (p === '/api/power') { power.on = body.on !== false; broadcast({ type: 'power', on: power.on }); return json({ on: power.on }); }
    if (p === '/api/hhauto') {
      const was = hihat.auto;
      hihat.auto = !!body.open;
      hihat.shut = !!body.shut && !hihat.auto;
      if (was && !hihat.auto) hhChoke(130);
      return json({ open: hihat.auto });
    }
    if (p === '/api/progress') { progress = body || {}; store.set('progress', progress); return json({ ok: true }); }
    if (p === '/api/presets') {
      const action = body.action, name = String(body.name || '').trim().slice(0, 40);
      if (action === 'save' && name) { presets[name] = snapshot(); store.set('presets', presets); }
      else if (action === 'load' && presets[name]) applySnapshot(presets[name]);
      else if (action === 'delete' && presets[name]) { delete presets[name]; store.set('presets', presets); }
      else return json({ error: 'pedido inválido' }, 400);
      return json({ presets: presetList() });
    }
    if (p === '/api/xm') {
      if (body.clear) { cfg.xm = {}; cfg.xk = {}; sendCmd('SET xm clear'); sendCmd('SET kick clear'); }
      for (const [pad, amp] of Object.entries(body.kick || {})) {
        if (+pad >= 0 && +pad < 7) { cfg.xk[String(+pad)] = Math.max(1, Math.min(1023, Math.round(amp))); sendCmd(`SET kick ${+pad} ${cfg.xk[String(+pad)]}`); }
      }
      for (const [pair, pct] of Object.entries(body.set || {})) {
        const [s, d] = pair.split(':').map(Number);
        if (s >= 0 && s < 7 && d >= 0 && d < 7 && s !== d) { const v = Math.max(1, Math.min(250, Math.round(pct))); cfg.xm[`${s}:${d}`] = v; sendCmd(`SET xm ${s} ${d} ${v}`); }
      }
      saveCfg(); broadcast({ type: 'cfg', cfg });
      return json({ xm: cfg.xm });
    }
    if (p === '/api/diag') return json({ ok: true });
    if (p === '/api/suas' || p === '/api/suas-link' || p === '/api/suas-rename') {
      return json({ error: 'Separar música nova só funciona no PC (o iPhone não roda o separador). Faça lá e monte o app de novo.' }, 400);
    }
    if (p === '/api/kit-image') return json({ error: 'Foto do kit: troque pelo PC.' }, 400);
    return json({ error: 'não existe no app' }, 404);
  }

  window.fetch = function (input, init) {
    const url = typeof input === 'string' ? input : input && input.url;
    const path = url ? url.replace(location.origin, '') : '';
    if (path.startsWith('/api/')) {
      const method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
      let body = null;
      if (method === 'POST' && init && typeof init.body === 'string') { try { body = JSON.parse(init.body); } catch (e) { body = {}; } }
      return api(method, path, body || {});
    }
    // músicas: no app elas vão em .m4a (o iPhone não toca .ogg em todas as versões)
    if (window.BADRUMS_SONG_EXT && window.BADRUMS_SONG_EXT !== 'ogg' && /\.ogg(\?|$)/.test(path)) {
      return realFetch(path.replace(/\.ogg(?=\?|$)/, '.' + window.BADRUMS_SONG_EXT), init);
    }
    return realFetch(input, init);
  };
  const RealAudio = window.Audio;
  window.Audio = function (src) {
    const ext = window.BADRUMS_SONG_EXT;
    return new RealAudio(src && ext && ext !== 'ogg' ? String(src).replace(/\.ogg(?=\?|$)/, '.' + ext) : src);
  };
  window.Audio.prototype = RealAudio.prototype;

  ready.then(() => { applyMaster(); applyStudio(); applyTone(); });
  window.badrumsApp = { play, cfg: () => cfg, sendCmd, pushConfig, midi: onMidi, loaded: () => Object.keys(samples), audio: () => ctx.state, sent: [] };
})();
