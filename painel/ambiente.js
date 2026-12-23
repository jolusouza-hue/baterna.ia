// Som ambiente da bateria 3D: um "fundo" de som que combina com o cenário e com o clima escolhido.
// Tudo é gerado aqui (ruído filtrado e osciladores), sem arquivos de áudio: vento, chuva, trovão, mar,
// trânsito, conversa de bar, passarinhos e grilos. Só toca enquanto a bateria 3D está na tela.
//
//   Ambiente.set(cena, clima)   troca o fundo (com transição suave)
//   Ambiente.volume(0..100) / Ambiente.ligado(true|false)
(() => {
  // o que cada cenário tem de som (camadas contínuas + eventos que aparecem de vez em quando)
  const SCENES = {
    bar:      { desc: 'Bar cheio: conversa e copos', room: 0.5, murmur: 0.9, clink: 1 },
    pub:      { desc: 'Pub: conversa e copos', room: 0.5, murmur: 0.8, clink: 1 },
    sinuca:   { desc: 'Salão de sinuca: conversa baixa', room: 0.5, murmur: 0.5, clink: 0.5 },
    salao:    { desc: 'Salão grande e vazio', room: 0.9, murmur: 0.2 },
    colegio:  { desc: 'Auditório do colégio', room: 0.8, murmur: 0.25 },
    neon:     { desc: 'Estúdio: silêncio de sala tratada', room: 0.25, air: 1 },
    tv:       { desc: 'Estúdio de TV: ar-condicionado', room: 0.3, air: 1.2 },
    clipe:    { desc: 'Estúdio: silêncio de sala tratada', room: 0.25, air: 1 },
    led:      { desc: 'Estúdio: silêncio de sala tratada', room: 0.25, air: 1 },
    lounge:   { desc: 'Estúdio: silêncio de sala tratada', room: 0.25, air: 1 },
    loft:     { desc: 'Loft: cidade lá fora', room: 0.5, traffic: 0.35 },
    garagem:  { desc: 'Garagem: rua lá fora', room: 0.6, traffic: 0.5 },
    galpao:   { desc: 'Galpão: eco grande e vento lá fora', room: 1, wind: 0.35 },
    grafite:  { desc: 'Galpão: eco grande e rua lá fora', room: 0.9, traffic: 0.3 },
    sotao:    { desc: 'Sótão: vento no telhado', room: 0.6, wind: 0.5 },
    terraco:  { desc: 'Terraço: cidade à noite lá embaixo', traffic: 0.8, wind: 0.4 },
    cidade:   { desc: 'Cidade: trânsito e vento', traffic: 1, wind: 0.4 },
    rua:      { desc: 'Rua à noite: vento e grilos', traffic: 0.25, wind: 0.4, crickets: 0.4 },
    estrelas: { desc: 'Campo à noite: grilos e brisa', wind: 0.3, crickets: 1 },
    praia:    { desc: 'Praia: ondas e gaivotas', waves: 1, wind: 0.4, gulls: 1 },
    floresta: { desc: 'Floresta: vento nos pinheiros e pássaros', wind: 0.8, birds: 1 },
    neve:     { desc: 'Neve: vento abafado', wind: 0.6, snowy: 1 },
    campo:    { desc: 'Campo: brisa e pássaros', wind: 0.5, birds: 0.8, crickets: 0.2 },
  };
  // o que o clima acrescenta por cima
  const WEATHER = {
    chuva: { rain: 0.8, birds: 0, gulls: 0, crickets: 0 },
    tempestade: { rain: 1.4, thunder: 1, wind: 0.9, birds: 0, gulls: 0, crickets: 0 },
    neve: { wind: 0.6, snowy: 1, birds: 0, crickets: 0 },
    vagalumes: { crickets: 1 },
    festa: { murmur: 1, clink: 1 },
    sol: { birds: 0.8 },
  };

  let ctx = null, out = null, cur = null, timer = null;
  let want = { scene: 'galpao', weather: 'off' };
  const pref = (() => { try { return JSON.parse(localStorage.getItem('amb3d') || '{}'); } catch (e) { return {}; } })();
  const st = { on: pref.on !== false, vol: pref.vol ?? 40, visible: false };
  const save = () => localStorage.setItem('amb3d', JSON.stringify({ on: st.on, vol: st.vol }));

  function start() {
    if (ctx) return;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    ctx = new AC();
    out = ctx.createGain();
    out.gain.value = 0;
    out.connect(ctx.destination);
    NOISE.white = noise('white'); NOISE.pink = noise('pink'); NOISE.brown = noise('brown');
    timer = setInterval(tick, 120);
    build();
    level();
  }

  // ruídos de 10 s em loop (estéreo, cada lado diferente)
  const NOISE = {};
  function noise(kind) {
    const sr = ctx.sampleRate, n = sr * 10, buf = ctx.createBuffer(2, n, sr);
    for (let c = 0; c < 2; c++) {
      const d = buf.getChannelData(c);
      let b0 = 0, b1 = 0, b2 = 0, last = 0;
      for (let i = 0; i < n; i++) {
        const w = Math.random() * 2 - 1;
        if (kind === 'white') d[i] = w * 0.5;
        else if (kind === 'pink') { b0 = 0.997 * b0 + 0.029 * w; b1 = 0.985 * b1 + 0.032 * w; b2 = 0.95 * b2 + 0.048 * w; d[i] = (b0 + b1 + b2 + w * 0.05) * 1.6; }
        else { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.2; }
      }
      // emenda sem estalo: os últimos 50 ms se misturam com o começo
      const f = Math.floor(sr * 0.05);
      for (let i = 0; i < f; i++) { const k = i / f; d[n - f + i] = d[n - f + i] * (1 - k) + d[i] * k; }
    }
    return buf;
  }

  function src(kind, rate = 1) {
    const s = ctx.createBufferSource();
    s.buffer = NOISE[kind]; s.loop = true; s.playbackRate.value = rate;
    s.start(0, Math.random() * 9);
    return s;
  }
  function filt(type, freq, q = 0.7) { const f = ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq; f.Q.value = q; return f; }
  function chain(...nodes) { for (let i = 0; i < nodes.length - 1; i++) nodes[i].connect(nodes[i + 1]); return nodes[nodes.length - 1]; }
  function gain(v) { const g = ctx.createGain(); g.gain.value = v; return g; }

  // monta as camadas contínuas do perfil atual; as anteriores somem em 1,5 s
  function build() {
    if (!ctx) return;
    const p = { ...(SCENES[want.scene] || SCENES.galpao) };
    for (const [k, v] of Object.entries(WEATHER[want.weather] || {})) p[k] = v === 0 ? 0 : Math.max(p[k] || 0, v);
    const t = ctx.currentTime;
    if (cur) {
      const old = cur;
      old.bus.gain.setTargetAtTime(0, t, 0.5);
      setTimeout(() => { old.stops.forEach((s) => { try { s.stop(); } catch (e) { /* já parou */ } }); old.bus.disconnect(); }, 2500);
    }
    const bus = gain(0); bus.connect(out);
    bus.gain.setTargetAtTime(1, t, 0.6);
    const L = { bus, p, stops: [], mods: [], next: {} };
    const add = (s, ...rest) => { L.stops.push(s); chain(s, ...rest, bus); };

    if (p.room) add(src('brown', 0.8), filt('lowpass', 320), gain(0.22 * p.room));
    if (p.air) add(src('pink'), filt('bandpass', 1800, 0.4), gain(0.05 * p.air));
    if (p.murmur) {   // vozes: duas faixas de ruído com volume que sobe e desce como frases
      for (const [f, q, sp] of [[520, 1.2, 0.5], [1250, 2.2, 0.32], [2600, 3, 0.25]]) {
        const g = gain(0); add(src('pink', 0.9 + Math.random() * 0.2), filt('bandpass', f, q), g);
        L.mods.push({ g, lo: 0.06 * p.murmur, hi: 0.32 * p.murmur * (f > 2000 ? 0.4 : 1), every: sp });
      }
    }
    if (p.traffic) {
      const g = gain(0); add(src('brown', 0.6), filt('lowpass', 220), g);
      L.mods.push({ g, lo: 0.15 * p.traffic, hi: 0.6 * p.traffic, every: 3.5 });
    }
    if (p.wind) {
      const f = filt('bandpass', 500, p.snowy ? 0.9 : 0.6), g = gain(0);
      add(src('pink'), p.snowy ? filt('lowpass', 900) : gain(1), f, g);
      L.mods.push({ g, lo: 0.05 * p.wind, hi: 0.32 * p.wind, every: 2.6, f, flo: p.snowy ? 220 : 280, fhi: p.snowy ? 600 : 1100 });
    }
    if (p.waves) {
      const f = filt('lowpass', 600), g = gain(0);
      add(src('pink'), f, g);
      L.waves = { f, g, k: p.waves, t0: t };
    }
    if (p.rain) {
      add(src('white'), filt('highpass', 900), filt('lowpass', 8500), gain(0.18 * p.rain));
      add(src('pink', 1.4), filt('bandpass', 3200, 0.8), gain(0.08 * p.rain));
    }
    cur = L;
  }

  // eventos curtos: pássaro, grilo, gaivota, copo, trovão
  function pan(v) { if (!ctx.createStereoPanner) return gain(1); const p = ctx.createStereoPanner(); p.pan.value = v; return p; }
  function blip(t, f0, f1, dur, vol, type = 'sine', pv = 0) {
    const o = ctx.createOscillator(), g = gain(0);
    o.type = type;
    o.frequency.setValueAtTime(f0, t);
    o.frequency.exponentialRampToValueAtTime(f1, t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + Math.min(0.02, dur / 3));
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    chain(o, g, pan(pv), cur.bus);
    o.start(t); o.stop(t + dur + 0.05);
  }
  const R = (a, b) => a + Math.random() * (b - a);
  function events(now) {
    const p = cur.p, N = cur.next, t = ctx.currentTime + 0.05;
    const due = (k, a, b) => { if (N[k] === undefined) N[k] = now + R(0, b) * 1000; if (now < N[k]) return false; N[k] = now + R(a, b) * 1000; return true; };
    if (p.birds && due('birds', 1.2, 5 / p.birds)) {
      const pv = R(-0.8, 0.8), base = R(2400, 4200), n = Math.floor(R(2, 6));
      for (let i = 0; i < n; i++) blip(t + i * R(0.08, 0.16), base * R(0.9, 1.1), base * R(1.1, 1.5), R(0.05, 0.11), 0.05 * p.birds, 'sine', pv);
    }
    if (p.crickets && due('crickets', 0.5, 1.4)) {
      const pv = R(-0.7, 0.7), f = R(4200, 4900);
      for (let i = 0; i < 4; i++) blip(t + i * 0.045, f, f * 1.01, 0.03, 0.022 * p.crickets, 'sine', pv);
    }
    if (p.gulls && due('gulls', 6, 16)) {
      const pv = R(-0.8, 0.8);
      for (let i = 0; i < 3; i++) blip(t + i * 0.32, 1400, 900, 0.26, 0.02 * p.gulls, 'triangle', pv);
    }
    if (p.clink && due('clink', 2.5, 9 / p.clink)) blip(t, R(3000, 5200), R(2900, 5000), R(0.25, 0.5), 0.015 * p.clink, 'sine', R(-0.6, 0.6));
    if (p.thunder && due('thunder', 12, 30)) {
      const s = ctx.createBufferSource(); s.buffer = NOISE.brown;
      const f = filt('lowpass', 260), g = gain(0), d = R(3, 6);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(R(0.6, 1.1), t + R(0.08, 0.4));
      g.gain.exponentialRampToValueAtTime(0.0001, t + d);
      f.frequency.setValueAtTime(600, t); f.frequency.exponentialRampToValueAtTime(120, t + d);
      chain(s, f, g, pan(R(-0.5, 0.5)), cur.bus);
      s.start(t, Math.random() * 3); s.stop(t + d + 0.1);
    }
  }

  function tick() {
    if (!ctx || !cur || ctx.state !== 'running' || out.gain.value < 0.001) return;
    const now = performance.now(), t = ctx.currentTime;
    for (const m of cur.mods) {   // cada camada "respira": volume (e filtro) vão para um alvo novo de tempos em tempos
      if (m.at && now < m.at) continue;
      m.at = now + m.every * R(0.6, 1.4) * 1000;
      m.g.gain.setTargetAtTime(R(m.lo, m.hi), t, m.every / 3);
      if (m.f) m.f.frequency.setTargetAtTime(R(m.flo, m.fhi), t, m.every / 2);
    }
    if (cur.waves) {   // onda: cresce, quebra e recua a cada ~8 s
      const w = cur.waves, ph = ((t - w.t0) % 8.5) / 8.5;
      const k = ph < 0.55 ? Math.pow(ph / 0.55, 2) : Math.exp(-(ph - 0.55) * 7);
      w.g.gain.setTargetAtTime(0.06 + 0.5 * k * w.k, t, 0.15);
      w.f.frequency.setTargetAtTime(350 + 2600 * k, t, 0.2);
    }
    events(now);
  }

  function level() {
    if (!ctx) return;
    const on = st.on && st.visible && !document.hidden;
    out.gain.setTargetAtTime(on ? (st.vol / 100) * 0.7 : 0, ctx.currentTime, 0.4);
    if (on && ctx.state === 'suspended') ctx.resume().catch(() => {});
  }

  // o navegador só deixa tocar som depois de um toque/clique
  const kick = () => { start(); if (ctx && ctx.state === 'suspended') ctx.resume().catch(() => {}); level(); };
  ['pointerdown', 'keydown', 'touchend'].forEach((e) => window.addEventListener(e, kick, { passive: true }));
  document.addEventListener('visibilitychange', level);

  function watch() {
    const el = document.getElementById('view-3d') || document.querySelector('.k3wrap');
    if (!el || !window.IntersectionObserver) { st.visible = true; return; }
    new IntersectionObserver((es) => { st.visible = es[0].isIntersecting && es[0].intersectionRatio > 0.15; level(); }, { threshold: [0, 0.15, 0.5] }).observe(el);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', watch); else watch();

  window.Ambiente = {
    set(scene, weather) {
      const s = SCENES[scene] ? scene : 'galpao', w = weather || 'off';
      if (s === want.scene && w === want.weather) return;
      want = { scene: s, weather: w };
      build();
    },
    volume(v) { st.vol = Math.max(0, Math.min(100, +v)); save(); level(); },
    ligado(on) { st.on = !!on; save(); if (on) kick(); else level(); },
    get estado() { return { on: st.on, vol: st.vol }; },
    descricao(scene) { return (SCENES[scene] || SCENES.galpao).desc; },
  };
})();
