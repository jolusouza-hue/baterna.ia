// Bateria 3D (three.js): kit montado com materiais de verdade (laca, cromado, pele porosa, bronze),
// luz de estúdio e duas baquetas que batem no pad certo a cada batida.
// Uso pelo painel: window.Kit3D.mount(elemento, { onPick }) e depois hit(pad, vel), hh(fechado),
// select(pad), enabled(pad, ligado), cue(pad, 0..1, agora), camera('banco' | 'frente' | 'palco'),
// weather(modo) e weathers() para o clima de cada cenário.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';

// pads: 0 caixa, 1 tom 1, 2 tom 2, 3 surdo, 4 chimbal, 5 crash, 6 ride, 7 bumbo
const PAD_COLORS = ['#e8a33d', '#4aa3df', '#5b7fe0', '#9577e0', '#3fbf94', '#e0679b', '#e0864a', '#c4c9d1'];
const RIGHT_HAND = new Set([4, 6, 3, 2]);

/* ---------- texturas feitas na hora (sem baixar imagem nenhuma) ---------- */
function canvasTex(w, h, draw, srgb = true) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

function grain(g, w, h, amount) {
  const img = g.getImageData(0, 0, w, h);
  for (let i = 0; i < img.data.length; i += 4) {
    const n = (Math.random() - 0.5) * amount;
    img.data[i] += n; img.data[i + 1] += n; img.data[i + 2] += n;
  }
  g.putImageData(img, 0, 0);
}

// pele porosa branca (coated), com marcas de uso no centro
function coatedTex(worn) {
  return canvasTex(512, 512, (g) => {
    const grd = g.createRadialGradient(256, 256, 0, 256, 256, 256);
    grd.addColorStop(0, '#f6f3ec'); grd.addColorStop(0.82, '#ece7dc'); grd.addColorStop(1, '#cfc8b8');
    g.fillStyle = grd; g.fillRect(0, 0, 512, 512);
    if (worn) {
      for (let k = 0; k < 260; k++) {
        const a = Math.random() * 6.28, r = Math.random() * 70;
        g.fillStyle = `rgba(110, 98, 80, ${0.04 + Math.random() * 0.08})`;
        g.beginPath(); g.arc(256 + Math.cos(a) * r, 262 + Math.sin(a) * r * 0.8, 2 + Math.random() * 5, 0, 6.28); g.fill();
      }
    }
    g.strokeStyle = 'rgba(0, 0, 0, 0.12)'; g.lineWidth = 14;
    g.beginPath(); g.arc(256, 256, 236, 0, 6.28); g.stroke();
    grain(g, 512, 512, 16);
  });
}

// pele de resposta preta do bumbo com o logo
function frontHeadTex() {
  return canvasTex(1024, 1024, (g) => {
    const grd = g.createRadialGradient(512, 512, 0, 512, 512, 512);
    grd.addColorStop(0, '#1c1c1e'); grd.addColorStop(1, '#070708');
    g.fillStyle = grd; g.fillRect(0, 0, 1024, 1024);
    // marca (logo 5C): quadrado laranja com a caixa vista de lado e duas baquetas, no grid de 72
    const u = 4.2, ox = 512 - 36 * u, oy = 420 - 36 * u, P = (x, y) => [ox + x * u, oy + y * u];
    g.fillStyle = '#ff5a1f'; g.beginPath(); g.roundRect(ox, oy, 72 * u, 72 * u, 18 * u); g.fill();
    g.fillStyle = '#ffb59a'; g.beginPath(); g.moveTo(...P(12, 48)); g.lineTo(...P(12, 56)); g.ellipse(...P(36, 56), 24 * u, 9 * u, 0, Math.PI, 0, true); g.lineTo(...P(60, 48)); g.fill();
    g.fillStyle = '#ffffff'; g.beginPath(); g.ellipse(...P(36, 48), 24 * u, 9 * u, 0, 0, 6.29); g.fill();
    g.strokeStyle = '#111'; g.lineWidth = 4.5 * u; g.lineCap = 'round';
    g.beginPath(); g.moveTo(...P(20, 10)); g.lineTo(...P(33, 45)); g.moveTo(...P(52, 10)); g.lineTo(...P(39, 45)); g.stroke();
    g.fillStyle = '#f2f2ee'; g.font = '800 96px "Mona Sans", Arial, sans-serif'; g.textAlign = 'center';
    { // "baterna.ia" com o ponto laranja, centralizado pela largura de verdade
      g.textAlign = 'left';
      const parts = [['baterna', '#f2f2ee'], ['.', '#ff5a1f'], ['ia', '#f2f2ee']];
      let x = 512 - parts.reduce((w, [t]) => w + g.measureText(t).width, 0) / 2;
      for (const [t, c] of parts) { g.fillStyle = c; g.fillText(t, x, 700); x += g.measureText(t).width; }
    }
    grain(g, 1024, 1024, 10);
  });
}

// anéis de torno do prato (no sentido v da geometria de revolução)
function cymbalTex() {
  return canvasTex(8, 1024, (g) => {
    for (let y = 0; y < 1024; y++) {
      const bell = y < 150;
      const v = 0.78 + 0.13 * Math.sin(y * 1.9) + 0.07 * Math.sin(y * 0.37) + (Math.random() - 0.5) * 0.08 + (bell ? 0.06 : 0);
      const r = Math.min(255, 215 * v), gg = Math.min(255, 168 * v), b = Math.min(255, 82 * v);
      g.fillStyle = `rgb(${r | 0}, ${gg | 0}, ${b | 0})`;
      g.fillRect(0, y, 8, 1);
    }
  });
}

// relevo dos sulcos de torno: listras finas no sentido do perfil (vira círculos na peça)
function grooveTex() {
  const t = canvasTex(4, 2048, (g) => {
    for (let y = 0; y < 2048; y++) {
      const v = 128 + 90 * Math.sin(y * 2.4) * (0.7 + 0.3 * Math.sin(y * 0.05)) + (Math.random() - 0.5) * 30;
      g.fillStyle = `rgb(${v | 0},${v | 0},${v | 0})`;
      g.fillRect(0, y, 4, 1);
    }
  }, false);
  return t;
}

function woodFloorTex() {
  const t = canvasTex(1024, 1024, (g) => {
    const plank = 128;
    for (let x = 0; x < 1024; x += plank) {
      const base = 80 + Math.random() * 30;
      g.fillStyle = `rgb(${base + 40 | 0}, ${base | 0}, ${base * 0.55 | 0})`;
      g.fillRect(x, 0, plank, 1024);
      for (let k = 0; k < 40; k++) {
        g.strokeStyle = `rgba(40, 22, 10, ${0.08 + Math.random() * 0.12})`;
        g.lineWidth = 1 + Math.random() * 2;
        const xx = x + Math.random() * plank;
        g.beginPath(); g.moveTo(xx, 0); g.bezierCurveTo(xx + 6, 300, xx - 6, 700, xx + 3, 1024); g.stroke();
      }
      g.fillStyle = 'rgba(0, 0, 0, 0.55)'; g.fillRect(x, 0, 3, 1024);
      const cut = Math.random() * 1024;
      g.fillRect(x, cut, plank, 3);
    }
    grain(g, 1024, 1024, 12);
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(4, 4);
  return t;
}

function rugTex() {
  return canvasTex(1024, 1024, (g) => {
    g.fillStyle = '#3a2422'; g.fillRect(0, 0, 1024, 1024);
    g.strokeStyle = 'rgba(205, 160, 100, 0.35)'; g.lineWidth = 18;
    g.strokeRect(60, 60, 904, 904);
    g.strokeStyle = 'rgba(205, 160, 100, 0.18)'; g.lineWidth = 6;
    g.strokeRect(110, 110, 804, 804);
    for (let k = 0; k < 12; k++) {
      g.strokeStyle = `rgba(120, 60, 50, ${0.25 + Math.random() * 0.2})`; g.lineWidth = 8;
      g.beginPath(); g.arc(512, 512, 120 + k * 30, 0, 6.28); g.stroke();
    }
    grain(g, 1024, 1024, 26);
  });
}

/* ---------- materiais ---------- */
let MAT;
function materials() {
  MAT = {
    lacquer: new THREE.MeshPhysicalMaterial({ color: 0x7c111c, roughness: 0.32, metalness: 0.05, clearcoat: 1, clearcoatRoughness: 0.06 }),
    chrome: new THREE.MeshStandardMaterial({ color: 0xf2f4f6, metalness: 1, roughness: 0.12 }),
    darkMetal: new THREE.MeshStandardMaterial({ color: 0x2a2c30, metalness: 0.8, roughness: 0.35 }),
    rubber: new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 0.9 }),
    reso: new THREE.MeshStandardMaterial({ color: 0x1a1a1c, roughness: 0.55, side: THREE.DoubleSide }),
    stick: new THREE.MeshStandardMaterial({ color: 0xd8b07a, roughness: 0.55 }),
    cymbal: (() => {
      const t = cymbalTex();
      return new THREE.MeshPhysicalMaterial({ map: t, bumpMap: grooveTex(), bumpScale: 0.06, color: 0xffffff, metalness: 0.95, roughness: 0.34,
        anisotropy: 0.12, anisotropyRotation: 0, envMapIntensity: 1.6, side: THREE.DoubleSide });
    })(),
    felt: new THREE.MeshStandardMaterial({ color: 0x8e1b22, roughness: 1 }),
    feltW: new THREE.MeshStandardMaterial({ color: 0xe9e4da, roughness: 1 }),
  };
}

function headMat(worn) {
  return new THREE.MeshStandardMaterial({ map: coatedTex(worn), roughness: 0.88, metalness: 0, emissive: 0xffffff, emissiveIntensity: 0 });
}

function rod(a, b, radius, mat) {
  const d = new THREE.Vector3().subVectors(b, a);
  const m = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, d.length(), 12), mat);
  m.position.copy(a).addScaledVector(d, 0.5);
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize());
  m.castShadow = true;
  return m;
}

function tripod(root, base, height, spread) {
  const collar = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.016, 0.03, 16), MAT.chrome);
  collar.position.set(base.x, height, base.z); root.add(collar);
  const brace = new THREE.Mesh(new THREE.CylinderGeometry(0.013, 0.013, 0.022, 16), MAT.chrome);
  brace.position.set(base.x, height * 0.5, base.z); root.add(brace);
  for (let k = 0; k < 3; k++) {
    const a = (k / 3) * Math.PI * 2 + 0.5;
    const foot = new THREE.Vector3(base.x + Math.cos(a) * spread, 0.012, base.z + Math.sin(a) * spread);
    root.add(rod(new THREE.Vector3(base.x, height, base.z), foot, 0.0065, MAT.chrome));
    // reforço do meio da perna até o colar de baixo (pé de bateria de verdade é duplo)
    const mid = new THREE.Vector3().lerpVectors(new THREE.Vector3(base.x, height, base.z), foot, 0.55);
    root.add(rod(mid, new THREE.Vector3(base.x, height * 0.5, base.z), 0.004, MAT.chrome));
    const rubber = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.013, 0.022, 12), MAT.rubber);
    rubber.position.copy(foot).setY(0.011); rubber.castShadow = true; root.add(rubber);
  }
  // trava de altura (memory lock) no tubo
  const lock = new THREE.Mesh(new THREE.TorusGeometry(0.012, 0.004, 8, 18), MAT.chrome);
  lock.rotation.x = Math.PI / 2; lock.position.set(base.x, height + 0.16, base.z); root.add(lock);
  const knob = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.03, 8), MAT.darkMetal);
  knob.rotation.z = Math.PI / 2; knob.position.set(base.x + 0.02, height + 0.16, base.z); root.add(knob);
}

/* ---------- peças ---------- */
// tambor com o eixo em Y; a pele de cima (y = +depth/2) é a que se toca
function drum(pad, r, depth, { snare = false, kick = false, worn = false } = {}) {
  const g = new THREE.Group();
  const shellMat = snare ? MAT.chrome : MAT.lacquer;
  const shell = new THREE.Mesh(new THREE.CylinderGeometry(r, r, depth, 72, 1, true), shellMat);
  shell.castShadow = true; shell.receiveShadow = true;
  g.add(shell);
  const inner = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.995, r * 0.995, depth, 48, 1, true), new THREE.MeshStandardMaterial({ color: 0x6b4a2e, roughness: 0.8, side: THREE.BackSide }));
  g.add(inner);
  const hm = headMat(worn);
  const head = new THREE.Mesh(new THREE.CircleGeometry(r * 0.985, 72), hm);
  head.rotation.x = -Math.PI / 2;
  head.position.y = depth / 2 + 0.002;
  head.receiveShadow = true;
  g.add(head);
  const reso = new THREE.Mesh(new THREE.CircleGeometry(r * 0.985, 72), kick ? new THREE.MeshStandardMaterial({ map: frontHeadTex(), roughness: 0.5 }) : MAT.reso);
  reso.rotation.x = Math.PI / 2;
  if (kick) reso.rotation.z = Math.PI;
  reso.position.y = -depth / 2 - 0.002;
  g.add(reso);
  if (kick) {
    const port = new THREE.Mesh(new THREE.CircleGeometry(r * 0.2, 40), new THREE.MeshBasicMaterial({ color: 0x050505 }));
    port.position.set(r * 0.5, r * 0.46, 0.001); reso.add(port);   // canto de cima, longe do logo
    const portRing = new THREE.Mesh(new THREE.TorusGeometry(r * 0.2, 0.004, 8, 40), MAT.chrome);
    portRing.position.copy(port.position); reso.add(portRing);
  }
  const lugs = Math.round(r * 40) + (snare ? 2 : 0);
  for (const sgn of [1, -1]) {
    const y = sgn * (depth / 2 + (kick ? 0.004 : 0.006));
    if (kick) {
      // aro de madeira (com a cor do casco) e filete cromado
      const band = new THREE.Mesh(new THREE.CylinderGeometry(r + 0.012, r + 0.012, 0.026, 96, 1, true), MAT.lacquer);
      band.position.y = y; band.castShadow = true; g.add(band);
      const edge = new THREE.Mesh(new THREE.TorusGeometry(r + 0.012, 0.0028, 8, 96), MAT.chrome);
      edge.rotation.x = Math.PI / 2; edge.position.y = y + sgn * 0.004; g.add(edge);
    } else {
      // aro triple flange: borda redonda em cima e a aba descendo
      const hoop = new THREE.Mesh(new THREE.TorusGeometry(r + 0.003, 0.0055, 12, 96), MAT.chrome);
      hoop.rotation.x = Math.PI / 2; hoop.position.y = y; hoop.castShadow = true; g.add(hoop);
      const flange = new THREE.Mesh(new THREE.CylinderGeometry(r + 0.006, r + 0.006, 0.016, 96, 1, true), MAT.chrome);
      flange.position.y = y - sgn * 0.009; g.add(flange);
    }
  }
  const lugLen = kick ? Math.min(0.1, depth * 0.22) : Math.min(0.055, depth * 0.3);
  for (let k = 0; k < lugs; k++) {
    const a = (k / lugs) * Math.PI * 2;
    const ca = Math.cos(a), sa = Math.sin(a);
    // canopla arredondada (tubo) presa no casco
    const lug = new THREE.Mesh(new THREE.CapsuleGeometry(0.0062, lugLen, 4, 10), MAT.chrome);
    lug.position.set(ca * (r + 0.008), 0, sa * (r + 0.008));
    lug.scale.set(1, 1, 0.8);
    lug.rotation.y = -a;
    lug.castShadow = true;
    g.add(lug);
    for (const sgn of [1, -1]) {
      const hy = sgn * (depth / 2 + (kick ? 0.004 : 0.006));
      const ly = sgn * (lugLen / 2 + 0.004);
      if (kick) {
        // garra no aro e parafuso em T (só no lado do baterista, como de verdade)
        const claw = new THREE.Mesh(new THREE.BoxGeometry(0.012, 0.03, 0.014), MAT.chrome);
        claw.position.set(ca * (r + 0.02), hy - sgn * 0.004, sa * (r + 0.02)); claw.rotation.y = -a; g.add(claw);
        g.add(rod(new THREE.Vector3(ca * (r + 0.02), hy + sgn * 0.01, sa * (r + 0.02)), new THREE.Vector3(ca * (r + 0.009), ly, sa * (r + 0.009)), 0.0025, MAT.chrome));
        if (sgn > 0) {
          const tee = new THREE.Mesh(new THREE.CylinderGeometry(0.0035, 0.0035, 0.034, 8), MAT.chrome);
          tee.position.set(ca * (r + 0.021), hy + 0.016, sa * (r + 0.021)); tee.rotation.set(0, -a, Math.PI / 2); g.add(tee);
        }
      } else {
        // orelha do aro, arruela e parafuso de afinação até a canopla
        const ear = new THREE.Mesh(new THREE.BoxGeometry(0.012, 0.005, 0.01), MAT.chrome);
        ear.position.set(ca * (r + 0.01), hy, sa * (r + 0.01)); ear.rotation.y = -a; g.add(ear);
        const washer = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, 0.0018, 10), MAT.chrome);
        washer.position.set(ca * (r + 0.009), hy + sgn * 0.0035, sa * (r + 0.009)); g.add(washer);
        g.add(rod(new THREE.Vector3(ca * (r + 0.009), hy + sgn * 0.004, sa * (r + 0.009)), new THREE.Vector3(ca * (r + 0.009), ly, sa * (r + 0.009)), 0.0019, MAT.chrome));
      }
    }
  }
  if (!kick) {
    // plaquinha da marca e respiro no casco
    const badge = new THREE.Mesh(new RoundedBoxGeometry(0.022, 0.03, 0.003, 2, 0.002), new THREE.MeshStandardMaterial({ color: 0xd9b45a, metalness: 1, roughness: 0.3 }));
    const ba = 0.5 + Math.PI / lugs;
    badge.position.set(Math.cos(ba) * (r + 0.002), 0, Math.sin(ba) * (r + 0.002));
    badge.rotation.y = Math.PI / 2 - ba;
    g.add(badge);
  }
  if (snare) {
    // esteira: fios por baixo da pele de resposta, máquina de um lado e o "butt" do outro
    const wireMat = new THREE.MeshStandardMaterial({ color: 0xcfd3d8, metalness: 1, roughness: 0.25 });
    for (let k = 0; k < 14; k++) {
      const x = (k / 13 - 0.5) * r * 0.62;
      const w = new THREE.Mesh(new THREE.CylinderGeometry(0.0007, 0.0007, r * 1.55, 4), wireMat);
      w.rotation.x = Math.PI / 2; w.position.set(x, -depth / 2 - 0.0045, 0); g.add(w);
    }
    for (const sz of [1, -1]) {
      const end = new THREE.Mesh(new THREE.BoxGeometry(r * 0.66, 0.002, 0.012), wireMat);
      end.position.set(0, -depth / 2 - 0.0045, sz * r * 0.78); g.add(end);
    }
    const strainer = new THREE.Mesh(new RoundedBoxGeometry(0.03, 0.06, 0.022, 2, 0.004), MAT.chrome);
    strainer.position.set(0, -0.012, r + 0.016); g.add(strainer);
    const lever = new THREE.Mesh(new THREE.BoxGeometry(0.008, 0.045, 0.006), MAT.darkMetal);
    lever.position.set(0.012, 0.0, r + 0.03); lever.rotation.z = 0.35; g.add(lever);
    const butt = new THREE.Mesh(new RoundedBoxGeometry(0.026, 0.04, 0.018, 2, 0.003), MAT.chrome);
    butt.position.set(0, -0.02, -r - 0.014); g.add(butt);
  }
  for (const m of [shell, head, reso]) m.userData.pad = pad;
  g.userData = { pad, kind: 'drum', r, depth, head, headMat: hm };
  return g;
}

function cymbal(pad, R, { topHardware = true } = {}) {
  const s = R / 0.225;
  const prof = [[0.004, 0.034], [0.028, 0.033], [0.045, 0.028], [0.058, 0.017], [0.07, 0.012], [0.12, 0.0085], [0.17, 0.005], [0.215, 0.0015], [0.225, 0]]
    .map(([x, y]) => new THREE.Vector2(x * s, y * s));
  const geo = new THREE.LatheGeometry(prof, 96);
  const m = new THREE.Mesh(geo, MAT.cymbal);
  K.cymMeshes = K.cymMeshes || [];
  K.cymMeshes.push(m);
  m.castShadow = true;
  m.receiveShadow = true;
  m.userData.pad = pad;
  const g = new THREE.Group();
  g.add(m);
  if (topHardware) {
    const top = 0.034 * s;
    const sleeve = new THREE.Mesh(new THREE.CylinderGeometry(0.005, 0.005, 0.03, 10), MAT.rubber);
    sleeve.position.y = top; g.add(sleeve);
    const f1 = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.009, 20), MAT.felt);
    f1.position.y = top + 0.006; g.add(f1);
    const f0 = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.008, 20), MAT.feltW);
    f0.position.y = -0.004; g.add(f0);
    const wing = new THREE.Group();
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.007, 0.014, 10), MAT.chrome);
    wing.add(hub);
    for (const sx of [-1, 1]) {
      const w = new THREE.Mesh(new RoundedBoxGeometry(0.016, 0.014, 0.003, 2, 0.0012), MAT.chrome);
      w.position.set(sx * 0.011, 0.002, 0); w.rotation.z = -sx * 0.25; wing.add(w);
    }
    wing.position.y = top + 0.018; g.add(wing);
  }
  g.userData = { pad, kind: 'cymbal', r: R, mesh: m };
  return g;
}

function ring(r, color) {
  const m = new THREE.Mesh(new THREE.TorusGeometry(r, 0.006, 10, 96), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0, toneMapped: false, depthWrite: false }));
  m.rotation.x = Math.PI / 2;
  return m;
}


/* ---------- cenários ---------- */
function contactTex() {
  return canvasTex(256, 256, (g) => {
    const grd = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    grd.addColorStop(0, 'rgba(0,0,0,0.55)'); grd.addColorStop(0.6, 'rgba(0,0,0,0.25)'); grd.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = grd; g.fillRect(0, 0, 256, 256);
  });
}

function concreteTex() {
  const t = canvasTex(512, 512, (g) => {
    g.fillStyle = '#6d6b67'; g.fillRect(0, 0, 512, 512);
    for (let k = 0; k < 900; k++) { g.fillStyle = `rgba(${Math.random() < 0.5 ? '0,0,0' : '255,255,255'},${Math.random() * 0.06})`; g.beginPath(); g.arc(Math.random() * 512, Math.random() * 512, Math.random() * 18, 0, 6.28); g.fill(); }
    g.strokeStyle = 'rgba(0,0,0,0.25)'; g.lineWidth = 2; g.strokeRect(0, 0, 512, 512);
    grain(g, 512, 512, 30);
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(6, 6);
  return t;
}

function brickTex() {
  const t = canvasTex(512, 512, (g) => {
    g.fillStyle = '#4a4440'; g.fillRect(0, 0, 512, 512);
    const bw = 128, bh = 48;
    for (let y = 0, row = 0; y < 512; y += bh, row++) {
      for (let x = (row % 2) * -bw / 2; x < 512; x += bw) {
        const r = 120 + Math.random() * 40;
        g.fillStyle = `rgb(${r | 0},${(r * 0.45) | 0},${(r * 0.32) | 0})`;
        g.fillRect(x + 3, y + 3, bw - 6, bh - 6);
      }
    }
    grain(g, 512, 512, 34);
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(6, 3);
  return t;
}

function foamTex() {
  const t = canvasTex(512, 512, (g) => {
    g.fillStyle = '#26262a'; g.fillRect(0, 0, 512, 512);
    for (let y = 0; y < 512; y += 128) for (let x = 0; x < 512; x += 128) {
      const vertical = ((x + y) / 128) % 2;
      for (let k = 0; k < 8; k++) {
        g.fillStyle = k % 2 ? '#1c1c20' : '#303036';
        if (vertical) g.fillRect(x + k * 16, y + 4, 14, 120); else g.fillRect(x + 4, y + k * 16, 120, 14);
      }
    }
    grain(g, 512, 512, 18);
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(5, 2);
  return t;
}

function grilleTex() {
  return canvasTex(256, 256, (g) => {
    g.fillStyle = '#1a1a1a'; g.fillRect(0, 0, 256, 256);
    g.strokeStyle = 'rgba(200,190,170,0.18)'; g.lineWidth = 2;
    for (let k = -256; k < 256; k += 8) { g.beginPath(); g.moveTo(k, 0); g.lineTo(k + 256, 256); g.stroke(); }
    g.fillStyle = '#c9c1b0'; g.fillRect(96, 228, 64, 10);
  });
}

function glow(color, w, h, intensity = 3) {
  return new THREE.Mesh(new THREE.BoxGeometry(w, h, 0.02), new THREE.MeshStandardMaterial({ color: 0x111111, emissive: color, emissiveIntensity: intensity, toneMapped: false }));
}

// refletor com o facho de luz visível (cone aditivo) e luz de verdade apontada para o kit
function beamLight(env, pos, target, color, power, angle = 0.32, beam = 0.09) {
  const sp = new THREE.SpotLight(color, power, 14, angle, 0.5, 1.4);
  sp.position.copy(pos); sp.target.position.copy(target);
  env.add(sp); env.add(sp.target);
  const dir = new THREE.Vector3().subVectors(target, pos);
  const len = dir.length() * 1.15;
  const cone = new THREE.Mesh(new THREE.ConeGeometry(Math.tan(angle) * len, len, 40, 1, true),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: beam, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, toneMapped: false }));
  cone.position.copy(pos).addScaledVector(dir.normalize(), len / 2);
  cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), dir);
  env.add(cone);
  const can = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.12, 0.22, 20, 1, true), new THREE.MeshStandardMaterial({ color: 0x111111, metalness: 0.6, roughness: 0.4, side: THREE.DoubleSide }));
  can.position.copy(pos); can.quaternion.copy(cone.quaternion);
  env.add(can);
  const lens = new THREE.Mesh(new THREE.CircleGeometry(0.085, 20), new THREE.MeshBasicMaterial({ color, toneMapped: false }));
  lens.position.copy(pos).addScaledVector(dir, 0.11);
  lens.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir.clone().negate());
  env.add(lens);
  return sp;
}

function amp(env, x, z, rotY, label = true) {
  const g = new THREE.Group();
  const tolex = new THREE.MeshStandardMaterial({ color: 0x151515, roughness: 0.75 });
  const box = new THREE.Mesh(new THREE.BoxGeometry(0.75, 0.75, 0.36), tolex);
  box.position.y = 0.375; box.castShadow = true; box.receiveShadow = true;
  g.add(box);
  const front = new THREE.Mesh(new THREE.PlaneGeometry(0.68, 0.6), new THREE.MeshStandardMaterial({ map: grilleTex(), roughness: 0.9 }));
  front.position.set(0, 0.35, 0.181);
  g.add(front);
  if (label) {
    const head = new THREE.Mesh(new THREE.BoxGeometry(0.75, 0.26, 0.32), tolex);
    head.position.y = 0.88; head.castShadow = true;
    g.add(head);
    const panel = glow(0xff7a2e, 0.5, 0.02, 1.6);
    panel.position.set(0, 0.92, 0.165);
    g.add(panel);
  }
  g.position.set(x, 0, z); g.rotation.y = rotY;
  env.add(g);
}

function keyLight(env, color, power, pos) {
  const key = new THREE.SpotLight(color, power, 10, 0.8, 0.55, 1.5);
  key.position.copy(pos);
  key.target.position.set(0, 0.6, -0.3);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.0004;
  key.shadow.radius = 4;
  env.add(key); env.add(key.target);
  return key;
}

// cenários: fotos 360° reais (HDRI, Poly Haven, CC0) que iluminam a bateria e viram o chão e as paredes
// Cenários: fotos 360° reais (HDRI, Poly Haven, CC0). A mesma foto faz três coisas, como numa
// foto de produto: é o fundo (levemente desfocado, como lente de câmera), ilumina e reflete na
// bateria, e diz de onde vem a luz principal, para a sombra cair no lado certo.
const SCENES = {
  // fotos tiradas no meio das poltronas: com o chão projetado as poltronas "deitam" em volta do kit
  teatro: { name: 'Teatro', file: 'theater_01', rot: Math.PI, blur: 0.06, r: 40, hide: true },
  sala: { name: 'Sala de concerto', file: 'music_hall_01', rot: Math.PI, blur: 0.06, r: 40, hide: true },
  bar: { name: 'Bar à noite', file: 'warm_restaurant_night', rot: 0.6, blur: 0.05, r: 40, exp: 1.2 },
  neon: { name: 'Estúdio neon', file: 'neon_photostudio', rot: 0, blur: 0.05, r: 40 },
  garagem: { name: 'Garagem', file: 'garage', rot: 0, blur: 0.05, r: 40 },
  tv: { name: 'Estúdio de TV', file: 'tv_studio', rot: Math.PI, blur: 0.05, r: 40, exp: 0.75 },   // set de entrevista; luz mais baixa (o chão branco estourava)
  clipe: { name: 'Estúdio de clipe', file: 'wooden_studio_14', rot: Math.PI, blur: 0.05, r: 40 },
  colegio: { name: 'Palco do colégio', file: 'school_hall', rot: Math.PI, blur: 0.05, r: 40, window: true },
  pub: { name: 'Pub', file: 'warm_bar', rot: 0, blur: 0.05, r: 40, exp: 1.35 },
  galpao: { name: 'Galpão', file: 'empty_warehouse_01', rot: Math.PI * 1.5, blur: 0.05, r: 40 },
  led: { name: 'Estúdio LED', file: 'wooden_studio_09', rot: Math.PI / 2, blur: 0 },
  salao: { name: 'Salão com palco', file: 'dancing_hall', rot: Math.PI, blur: 0, window: true },
  sotao: { name: 'Sótão de madeira', file: 'industrial_wooden_attic', rot: Math.PI / 2, blur: 0, window: true },
  grafite: { name: 'Galpão grafitado', file: 'kart_club', rot: 0, blur: 0 },
  sinuca: { name: 'Salão de sinuca', file: 'billiard_hall', rot: Math.PI, blur: 0, window: true },
  porao: { name: 'Ringue de boxe', file: 'basement_boxing_ring', rot: Math.PI * 1.5, blur: 0, hide: true },   // lona e cordas deitavam no chão em volta do kit
  loft: { name: 'Loft', file: 'photo_studio_loft_hall', rot: Math.PI / 2, blur: 0, window: true },
  lounge: { name: 'Lounge colorido', file: 'colorful_studio', rot: Math.PI * 1.5, blur: 0 },
  // ao ar livre (Poly Haven, CC0): aqui tem chuva, neve, sol... cada lugar com o que combina
  terraco: { name: 'Terraço à noite', file: 'rooftop_night', rot: 0, blur: 0, fx: ['chuva', 'tempestade', 'neblina', 'festa'] },
  rua: { name: 'Rua de pedra à noite', file: 'cobblestone_street_night', rot: Math.PI, blur: 0, fx: ['chuva', 'tempestade', 'neblina', 'neve'] },
  cidade: { name: 'Cidade neon', file: 'shanghai_bund', rot: Math.PI / 2, blur: 0, fx: ['chuva', 'tempestade', 'neblina', 'festa'] },
  estrelas: { name: 'Campo com estrelas', file: 'moonless_golf', rot: 0, blur: 0, fx: ['vagalumes', 'neblina', 'chuva', 'festa'] },
  praia: { name: 'Praia ao nascer do sol', file: 'umhlanga_sunrise', rot: Math.PI, blur: 0, fx: ['sol', 'chuva', 'tempestade', 'festa'] },
  floresta: { name: 'Floresta com neblina', file: 'misty_pines', rot: 0, blur: 0, fx: ['neblina', 'chuva', 'neve', 'vagalumes'] },
  neve: { name: 'Parque com neve', file: 'snowy_park_01', rot: 0, blur: 0, fx: ['neve', 'neblina', 'sol'] },
  campo: { name: 'Campo no pôr do sol', file: 'lilienstein', rot: Math.PI, blur: 0, fx: ['sol', 'chuva', 'tempestade', 'vagalumes'] },
};
const hdrCache = {};
for (const sc of Object.values(SCENES)) sc.rot0 = sc.rot;   // ângulo padrão (o usuário pode girar)
// luz principal na direção da luz mais forte da foto, girada junto com o cenário (nunca rasante demais)
function placeKey(rot) {
  if (!K.key || !K.lightDir0) return;
  const ld = K.lightDir0.clone().applyEuler(new THREE.Euler(0, rot, 0));
  if (ld.y < 0.55) ld.y = 0.55;
  ld.normalize();
  K.key.position.copy(ld).multiplyScalar(4).add(new THREE.Vector3(0, 0.6, -0.3));
}
// gira o cenário de foto: fundo, reflexos, chão projetado e luz juntos
function rotateScene(rad) {
  const sc = SCENES[K.sceneName];
  if (!sc) return;
  sc.rot = rad;
  K.scene.backgroundRotation.set(0, rad, 0);
  K.scene.environmentRotation.set(0, rad, 0);
  if (K.ground) K.ground.material.uniforms.rotY.value = rad;
  placeKey(rad);
}
// chão perto do kit com a foto projetada a partir do ponto onde ela foi tirada (altura h), sumindo
// suave nas bordas: o kit pisa no chão da foto e não há emenda com o fundo
function photoGround(tex, h, rot) {
  const mat = new THREE.ShaderMaterial({
    uniforms: { map: { value: tex }, h: { value: h }, rotY: { value: rot }, fadeIn: { value: 3.0 }, fadeOut: { value: 7.0 } },
    vertexShader: `varying vec3 vW;
      void main() { vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `uniform sampler2D map; uniform float h, rotY, fadeIn, fadeOut; varying vec3 vW;
      #include <common>
      void main() {
        vec3 d = normalize(vW - vec3(0.0, h, 0.0));
        float c = cos(rotY), s = sin(rotY);
        d = vec3(c * d.x - s * d.z, d.y, s * d.x + c * d.z);
        vec3 col = texture2D(map, equirectUv(d)).rgb;
        float a = 1.0 - smoothstep(fadeIn, fadeOut, length(vW.xz));
        gl_FragColor = vec4(col, a);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false, toneMapped: true,
  });
  const m = new THREE.Mesh(new THREE.CircleGeometry(fadeOutR, 128), mat);
  m.rotation.x = -Math.PI / 2;
  m.position.y = 0.0;
  m.renderOrder = -1;
  return m;
}
const fadeOutR = 7.2;
function loadHdr(file) {
  if (!hdrCache[file]) {
    hdrCache[file] = new Promise((res, rej) => {
      const l = new RGBELoader();
      // iPhone/iPad não filtram textura float32 (sem OES_texture_float_linear): ela vira preta e o cenário
      // fica escuro. Lá usa meia precisão (float16), que todo WebGL2 filtra.
      const f32 = !MOBILE && !!(K.renderer && K.renderer.extensions.has('OES_texture_float_linear'));
      l.setDataType(f32 ? THREE.FloatType : THREE.HalfFloatType);
      l.load(`/hdri/${file}.hdr`, (t) => { t.mapping = THREE.EquirectangularReflectionMapping; t.userData.info = analyzeHdr(t); res(t); }, undefined, rej);
    });
  }
  return hdrCache[file];
}

// Lê a foto 360°: direção e cor da luz mais forte, brilho médio e cor do chão
function analyzeHdr(t) {
  const { width: W, height: H } = t.image;
  const raw = t.image.data;
  // float16 (celular) vem como Uint16: converte só os pontos lidos
  const at = raw instanceof Uint16Array ? (i) => THREE.DataUtils.fromHalfFloat(raw[i]) : (i) => raw[i];
  const lum = (i) => 0.2126 * at(i) + 0.7152 * at(i + 1) + 0.0722 * at(i + 2);
  const dir = (px, py) => {
    const u = (px + 0.5) / W, v = 1 - (py + 0.5) / H;
    const phi = (u - 0.5) * Math.PI * 2, lat = (v - 0.5) * Math.PI;
    return new THREE.Vector3(Math.cos(phi) * Math.cos(lat), Math.sin(lat), Math.sin(phi) * Math.cos(lat));
  };
  const samples = [];
  let sum = 0, n = 0;
  const floor = [0, 0, 0];
  let fn = 0;
  for (let py = 0; py < H; py += 4) {
    const lat = (0.5 - (py + 0.5) / H) * Math.PI;
    const w = Math.cos(lat);
    for (let px = 0; px < W; px += 4) {
      const i = (py * W + px) * 4;
      const L = lum(i);
      sum += L * w; n += w;
      samples.push([L * w, px, py, i]);
      if (lat < -0.6) { floor[0] += at(i) * w; floor[1] += at(i + 1) * w; floor[2] += at(i + 2) * w; fn += w; }
    }
  }
  samples.sort((x, y) => y[0] - x[0]);
  const top = samples.slice(0, Math.max(20, Math.round(samples.length * 0.004)));
  const d = new THREE.Vector3(), col = new THREE.Color(0, 0, 0);
  for (const [w, px, py, i] of top) {
    d.addScaledVector(dir(px, py), w);
    col.r += at(i) * w; col.g += at(i + 1) * w; col.b += at(i + 2) * w;
  }
  d.normalize();
  const m = Math.max(col.r, col.g, col.b) || 1;
  col.setRGB(col.r / m, col.g / m, col.b / m);
  const fc = new THREE.Color(floor[0] / fn, floor[1] / fn, floor[2] / fn);
  return { lightDir: d, lightColor: col, avg: sum / n, floor: fc };
}

// chão que vai sumindo nas bordas: perto da bateria é chão de verdade (recebe sombra e reflexo),
// longe dele vira o fundo desfocado da foto
// opaco até ~55% do raio e some só na borda: cobre o ponto de baixo da foto 360° (fica distorcido em anéis)
function farFadeTex() {
  return canvasTex(512, 512, (g) => {
    const grd = g.createRadialGradient(256, 256, 0, 256, 256, 256);
    grd.addColorStop(0, '#fff'); grd.addColorStop(0.55, '#fff'); grd.addColorStop(0.8, '#555'); grd.addColorStop(1, '#000');
    g.fillStyle = grd; g.fillRect(0, 0, 512, 512);
  }, false);
}

function fadeTex() {
  return canvasTex(512, 512, (g) => {
    const grd = g.createRadialGradient(256, 256, 0, 256, 256, 256);
    grd.addColorStop(0, '#fff'); grd.addColorStop(0.3, '#eee'); grd.addColorStop(0.62, '#777'); grd.addColorStop(0.85, '#222'); grd.addColorStop(1, '#000');
    g.fillStyle = grd; g.fillRect(0, 0, 512, 512);
  }, false);
}

function plainRugTex() {
  return canvasTex(1024, 1024, (g) => {
    g.fillStyle = '#2b2a2c'; g.fillRect(0, 0, 1024, 1024);
    for (let k = 0; k < 60000; k++) {
      const v = Math.random() * 40;
      g.fillStyle = `rgba(${v + 30},${v + 28},${v + 32},0.35)`;
      g.fillRect(Math.random() * 1024, Math.random() * 1024, 2, 2);
    }
    g.strokeStyle = 'rgba(0,0,0,0.45)'; g.lineWidth = 26; g.strokeRect(13, 13, 998, 998);
  });
}

// cor do chão da foto vira cor de material (0 a 1), sem o brilho da luz embutido
function floorAlbedo(c) {
  const m = Math.max(c.r, c.g, c.b) || 1;
  return new THREE.Color(c.r / m * 0.42, c.g / m * 0.42, c.b / m * 0.42);
}


/* ---------- cenários ilustrados: modelados no mesmo estilo da bateria (formas limpas, cores chapadas, luz suave) ---------- */
const flat = (color, rough = 0.85, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: 0, ...extra });
const lamp = (color, intensity = 2.5) => new THREE.MeshStandardMaterial({ color: 0x000000, emissive: color, emissiveIntensity: intensity, toneMapped: false });
function rbox(w, h, d, mat, r = 0.03) {
  const m = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2, h / 2, d / 2)), mat);
  m.castShadow = true; m.receiveShadow = true;
  return m;
}
function at(m, x, y, z, ry = 0) { m.position.set(x, y, z); m.rotation.y = ry; return m; }

// sala fechada: chão, quatro paredes e rodapé
function room(env, { floor, wall, back = wall, w = 6, d = 5.2, h = 3.2, z0 = -2.5 }) {
  const fl = new THREE.Mesh(new THREE.PlaneGeometry(w, d), floor);
  fl.rotation.x = -Math.PI / 2; fl.position.set(0, 0, z0 + d / 2); fl.receiveShadow = true; env.add(fl);
  const mk = (W, mat, x, z, ry) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(W, h), mat); m.position.set(x, h / 2, z); m.rotation.y = ry; m.receiveShadow = true; env.add(m); return m; };
  mk(w, back, 0, z0, 0);
  mk(w, wall, 0, z0 + d, Math.PI);
  mk(d, wall, -w / 2, z0 + d / 2, Math.PI / 2);
  mk(d, wall, w / 2, z0 + d / 2, -Math.PI / 2);
  const ceil = new THREE.Mesh(new THREE.PlaneGeometry(w, d), flat(0x1b1a1c));
  ceil.rotation.x = Math.PI / 2; ceil.position.set(0, h, z0 + d / 2); env.add(ceil);
  return { w, d, h, z0 };
}

function softKey(env, color, intensity, pos) {
  const key = new THREE.DirectionalLight(color, intensity);
  key.position.copy(pos);
  key.target.position.set(0, 0.5, -0.3);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -2.6, right: 2.6, top: 2.6, bottom: -2.6, near: 0.5, far: 12 });
  key.shadow.bias = -0.0003; key.shadow.normalBias = 0.02; key.shadow.radius = 8; key.shadow.blurSamples = 20;
  env.add(key); env.add(key.target);
}

function roundRug(env, r, c1, c2) {
  const a = new THREE.Mesh(new THREE.CircleGeometry(r, 80), flat(c1, 1)); a.rotation.x = -Math.PI / 2; a.position.set(0.02, 0.004, -0.22); a.receiveShadow = true; env.add(a);
  const b = new THREE.Mesh(new THREE.RingGeometry(r * 0.86, r * 0.92, 80), flat(c2, 1)); b.rotation.x = -Math.PI / 2; b.position.set(0.02, 0.006, -0.22); b.receiveShadow = true; env.add(b);
}

function plant(env, x, z, s = 1) {
  const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.16 * s, 0.12 * s, 0.32 * s, 24), flat(0xd9c3a5, 0.7)); pot.position.set(x, 0.16 * s, z); pot.castShadow = true; env.add(pot);
  const leaf = flat(0x3f7d4f, 0.7);
  for (let k = 0; k < 7; k++) {
    const l = new THREE.Mesh(new THREE.SphereGeometry(0.13 * s, 16, 12), leaf);
    l.scale.set(0.55, 1.6, 0.3);
    const a = (k / 7) * Math.PI * 2;
    l.position.set(x + Math.cos(a) * 0.1 * s, (0.5 + Math.random() * 0.22) * s, z + Math.sin(a) * 0.1 * s);
    l.rotation.set(Math.sin(a) * 0.5, a, Math.cos(a) * 0.5);
    l.castShadow = true; env.add(l);
  }
}

function floorLamp(env, x, z, color = 0xffc98a) {
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 1.5, 12), flat(0x222222, 0.4, { metalness: 0.6 })); pole.position.set(x, 0.75, z); env.add(pole);
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.18, 0.03, 24), flat(0x222222, 0.4)); base.position.set(x, 0.015, z); env.add(base);
  const shade = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.22, 0.26, 32, 1, true), new THREE.MeshStandardMaterial({ color: 0xf3e2c6, emissive: color, emissiveIntensity: 0.9, side: THREE.DoubleSide, roughness: 0.9 }));
  shade.position.set(x, 1.55, z); env.add(shade);
  const pl = new THREE.PointLight(color, 3.5, 5, 1.6); pl.position.set(x, 1.5, z); env.add(pl);
}

function ampCab(env, x, z, ry, s = 1) {
  const g = new THREE.Group();
  const body = rbox(0.62 * s, 0.62 * s, 0.32 * s, flat(0x1d1d1f, 0.7), 0.04);
  body.position.y = 0.31 * s; g.add(body);
  const grille = rbox(0.54 * s, 0.46 * s, 0.02, flat(0x3a3530, 0.95), 0.02);
  grille.position.set(0, 0.28 * s, 0.16 * s); g.add(grille);
  const head = rbox(0.62 * s, 0.2 * s, 0.28 * s, flat(0x1d1d1f, 0.7), 0.03);
  head.position.set(0, 0.73 * s, -0.01); g.add(head);
  const panel = new THREE.Mesh(new THREE.PlaneGeometry(0.5 * s, 0.07 * s), flat(0xd8b46a, 0.4, { metalness: 0.5 }));
  panel.position.set(0, 0.73 * s, 0.13 * s); g.add(panel);
  const led = new THREE.Mesh(new THREE.CircleGeometry(0.012, 12), lamp(0xff3b2f, 4)); led.position.set(0.2 * s, 0.73 * s, 0.132 * s); g.add(led);
  at(g, x, 0, z, ry); env.add(g);
}


/* ---------- modo realista: texturas fotográficas (Poly Haven, CC0), sombra de contato (AO) e pratos com brilho de torno ---------- */
const texLoader = new THREE.TextureLoader();
const texCache = {};
function pbr(slug, repeat = [1, 1], extra = {}) {
  const key = slug + repeat.join('x');
  if (!texCache[key]) {
    const ld = (f, srgb) => { const t = texLoader.load(`/tex/${slug}/${f}.jpg`); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); t.anisotropy = 8; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t; };
    texCache[key] = { map: ld('diff', true), normalMap: ld('nor'), roughnessMap: ld('rough') };
  }
  return new THREE.MeshStandardMaterial({ ...texCache[key], ...extra });
}

function realCymbalMat() {
  if (!MAT.cymbalReal) {
    MAT.cymbalReal = new THREE.MeshPhysicalMaterial({ map: MAT.cymbal.map, bumpMap: MAT.cymbal.bumpMap, bumpScale: 0.1, color: MAT.cymbal.color.clone(), metalness: 1, roughness: 0.24, side: THREE.DoubleSide,
      anisotropy: 0.12, anisotropyRotation: 0, envMapIntensity: 1.25, clearcoat: 0.25, clearcoatRoughness: 0.25 });
  }
  return MAT.cymbalReal;
}

function setRealism(on) {
  K.real = on;
  for (const m of K.cymMeshes || []) m.material = on ? realCymbalMat() : MAT.cymbal;
  if (MAT.cymbalReal) { MAT.cymbalReal.color.copy(MAT.cymbal.color); MAT.cymbalReal.roughness = Math.max(0.18, MAT.cymbal.roughness - 0.08); }
  if (K.gtao) K.gtao.enabled = on && qLevel() <= 2;
  if (LOOK.finish === 'madeira') applyLook({});
  MAT.lacquer.clearcoatRoughness = on ? 0.03 : 0.06;
  MAT.chrome.roughness = on ? 0.08 : 0.12;
}

function areaLight(env, color, intensity, w, h, pos, look) {
  const l = new THREE.RectAreaLight(color, intensity, w, h);
  l.position.copy(pos); l.lookAt(look);
  env.add(l);
  const panel = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color, toneMapped: false, side: THREE.DoubleSide }));
  panel.position.copy(pos); panel.lookAt(look);
  env.add(panel);
}

/* ---------- feixe de luz volumétrico: forte no meio, some nas bordas e no fim, com fumaça mexendo dentro ---------- */
const BEAM_NOISE = `
  float h3(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float n3(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(h3(i), h3(i + vec3(1,0,0)), f.x), mix(h3(i + vec3(0,1,0)), h3(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(h3(i + vec3(0,0,1)), h3(i + vec3(1,0,1)), f.x), mix(h3(i + vec3(0,1,1)), h3(i + vec3(1,1,1)), f.x), f.y), f.z); }
  float fbm(vec3 p) { return 0.55 * n3(p) + 0.3 * n3(p * 2.1) + 0.15 * n3(p * 4.3); }`;
const beamUniformsTime = { value: 0 };
function volumeBeam(color, len, angle) {
  const g = new THREE.ConeGeometry(Math.tan(angle) * len, len, 48, 24, true);
  g.translate(0, -len / 2, 0); g.rotateX(-Math.PI / 2);   // ponta na origem, abre para +z
  const mat = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(color) }, uK: { value: 1 }, uTime: beamUniformsTime, uLen: { value: len } },
    vertexShader: `varying vec3 vN, vV, vW; varying float vT; uniform float uLen;
      void main() { vT = clamp(position.z / uLen, 0.0, 1.0);
        vN = normalize(normalMatrix * normal); vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz;
        vW = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 uColor; uniform float uK, uTime; varying vec3 vN, vV, vW; varying float vT; ${BEAM_NOISE}
      void main() {
        float facing = abs(dot(normalize(vN), normalize(vV)));
        float soft = pow(facing, 2.2);
        float along = pow(max(1.0 - vT, 0.0), 1.7) * smoothstep(0.0, 0.03, vT);   // max: sem isso a ponta dava NaN e apagava a tela
        float smoke = 0.35 + 0.9 * fbm(vW * 0.9 + vec3(uTime * 0.12, -uTime * 0.05, uTime * 0.08));
        gl_FragColor = vec4(uColor * soft * along * smoke * uK, 1.0);
      }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, toneMapped: false,
  });
  return new THREE.Mesh(g, mat);
}
// neblina que também cobre a foto do fundo: uma esfera em volta da câmera, mais densa no horizonte
// (onde estão as coisas longe), quase nada olhando para o chão perto do kit e média olhando para cima.
// A bateria fica na frente (teste de profundidade); o FogExp2 cuida do pouquinho de névoa nela.
function fogDome(color, k) {
  const mat = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(color) }, uK: { value: k }, uTime: beamUniformsTime },
    vertexShader: `varying vec3 vW; void main() { vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `uniform vec3 uColor; uniform float uK, uTime; varying vec3 vW; ${BEAM_NOISE}
      void main() {
        vec3 d = normalize(vW - cameraPosition);
        float a = mix(0.08, 1.0, smoothstep(-0.55, -0.02, d.y));      // chão perto do kit: limpo; longe: some na névoa
        a *= mix(1.0, 0.6, smoothstep(0.03, 0.8, d.y));               // céu/teto: meio encoberto
        a *= 0.78 + 0.32 * fbm(d * 2.6 + vec3(uTime * 0.025, 0.0, -uTime * 0.018));   // névoa andando devagar
        gl_FragColor = vec4(uColor, clamp(a * uK, 0.0, 0.97));
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false, side: THREE.BackSide,
  });
  const m = new THREE.Mesh(new THREE.SphereGeometry(9, 48, 24), mat);
  m.renderOrder = 0; m.frustumCulled = false;
  return m;
}
// raio de sol de verdade: faixa reta e comprida de luz na poeira do ar (paralela ao sol), borda macia,
// some nas duas pontas, brilho quase imperceptível que "respira" com a poeira passando
function sunShaft(color, len, width) {
  const g = new THREE.CylinderGeometry(width, width, len, 24, 1, true);
  g.rotateX(Math.PI / 2);   // eixo em z
  const mat = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(color) }, uK: { value: 0.06 }, uTime: beamUniformsTime, uLen: { value: len }, uSeed: { value: Math.random() * 10 } },
    vertexShader: `varying vec3 vN, vV, vW; varying float vT; uniform float uLen;
      void main() { vT = position.z / uLen + 0.5; vN = normalize(normalMatrix * normal); vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz;
        vW = (modelMatrix * vec4(position, 1.0)).xyz; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 uColor; uniform float uK, uTime, uSeed; varying vec3 vN, vV, vW; varying float vT; ${BEAM_NOISE}
      void main() {
        float facing = pow(abs(dot(normalize(vN), normalize(vV))), 3.0);
        float ends = smoothstep(0.0, 0.35, vT) * (1.0 - smoothstep(0.55, 1.0, vT));
        float dust = 0.45 + 0.8 * fbm(vW * 1.4 + vec3(uTime * 0.05 + uSeed, -uTime * 0.03, uTime * 0.04));
        gl_FragColor = vec4(uColor * facing * ends * dust * uK, 1.0);
      }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, toneMapped: false,
  });
  const m = new THREE.Mesh(g, mat);
  m.frustumCulled = false;
  return m;
}
// nuvem de fumaça (billboard grande e bem fraquinha, colorida pela luz do lugar)
let smokeTexCache = null;
function smokeTex() {
  if (smokeTexCache) return smokeTexCache;
  smokeTexCache = canvasTex(256, 256, (g) => {
    for (let k = 0; k < 60; k++) {
      const x = 128 + (Math.random() - 0.5) * 120, y = 128 + (Math.random() - 0.5) * 90, r = 20 + Math.random() * 50;
      const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, 'rgba(255,255,255,0.10)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
    }
  });
  return smokeTexCache;
}
// treliça de verdade: 4 tubos com as diagonais em zigue-zague
function boxTruss(env, a, b, size = 0.3, mat) {
  const dir = new THREE.Vector3().subVectors(b, a), L = dir.length(); dir.normalize();
  const side = new THREE.Vector3(0, 1, 0).cross(dir).normalize(), up = new THREE.Vector3().crossVectors(dir, side).normalize();
  const h = size / 2, corners = [[1, 1], [1, -1], [-1, -1], [-1, 1]].map(([u, v]) => side.clone().multiplyScalar(u * h).addScaledVector(up, v * h));
  const segs = Math.max(2, Math.round(L / size));
  const bars = [];
  for (const c of corners) bars.push([a.clone().add(c), b.clone().add(c), 0.024]);
  for (let s = 0; s < segs; s++) {
    const p0 = a.clone().addScaledVector(dir, (s / segs) * L), p1 = a.clone().addScaledVector(dir, ((s + 1) / segs) * L);
    for (let k = 0; k < 4; k++) {
      const c0 = corners[k], c1 = corners[(k + 1) % 4];
      bars.push(s % 2 ? [p0.clone().add(c0), p1.clone().add(c1), 0.011] : [p0.clone().add(c1), p1.clone().add(c0), 0.011]);
      bars.push([p0.clone().add(c0), p0.clone().add(c1), 0.011]);
    }
  }
  const im = new THREE.InstancedMesh(new THREE.CylinderGeometry(1, 1, 1, 8), mat, bars.length);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
  bars.forEach(([p, q2, r], i) => {
    const d = new THREE.Vector3().subVectors(q2, p), len = d.length();
    q.setFromUnitVectors(Y, d.normalize());
    m.compose(p.clone().add(q2).multiplyScalar(0.5), q, new THREE.Vector3(r, len, r));
    im.setMatrixAt(i, m);
  });
  env.add(im);
  return im;
}
// refletor de cabeça móvel pendurado na treliça, com o feixe saindo da lente
function movingHead(env, pos, color, len = 14, angle = 0.09) {
  const body = flat(0x0d0d10, 0.45, { metalness: 0.4 });
  const base = rbox(0.34, 0.12, 0.26, body, 0.03); base.position.copy(pos); env.add(base);
  const yoke = new THREE.Group(); yoke.position.copy(pos).add(new THREE.Vector3(0, -0.08, 0)); env.add(yoke);
  for (const sx of [-1, 1]) { const arm = rbox(0.04, 0.26, 0.08, body, 0.01); arm.position.set(sx * 0.15, -0.13, 0); yoke.add(arm); }
  const head = new THREE.Group(); head.position.set(0, -0.22, 0); yoke.add(head);
  const can = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.13, 0.3, 24), body); can.rotation.x = Math.PI / 2; head.add(can);
  const lens = new THREE.Mesh(new THREE.CircleGeometry(0.1, 24), new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(8), toneMapped: false }));
  lens.position.z = 0.151; head.add(lens);
  const beam = volumeBeam(color, len, angle); beam.position.z = 0.15; head.add(beam);
  return { yoke, head, beam, lens, color: new THREE.Color(color), pos: pos.clone(), target: new THREE.Vector3() };
}

// (cenários ilustrados e o "estúdio real" modelado saíram: só fotos 360° e ao ar livre)
const DEFAULT_SCENE = 'galpao';

// cores do cenário (para o tema "Ambiente"): lê a imagem da tela logo depois de desenhar, só nas bordas
// (em cima e nos lados, onde fica o cenário) e pega as cores fortes mais presentes
function computePalette() {
  const W = 64, H = 36;
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(K.renderer.domElement, 0, 0, W, H);
  const d = g.getImageData(0, 0, W, H).data;
  const bins = Array.from({ length: 24 }, () => ({ w: 0, r: 0, g: 0, b: 0 }));
  let ar = 0, ag = 0, ab = 0, an = 0;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const border = y < H * 0.34 || x < W * 0.2 || x > W * 0.8;
    if (!border) continue;
    const i = (y * W + x) * 4, r = d[i] / 255, gg = d[i + 1] / 255, b = d[i + 2] / 255;
    ar += r; ag += gg; ab += b; an++;
    const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b), sat = mx ? (mx - mn) / mx : 0;
    if (sat < 0.22 || mx < 0.2) continue;
    let h = 0;
    if (mx === r) h = ((gg - b) / (mx - mn)) % 6; else if (mx === gg) h = (b - r) / (mx - mn) + 2; else h = (r - gg) / (mx - mn) + 4;
    h = ((h * 60) + 360) % 360;
    const bin = bins[Math.floor(h / 15) % 24], w = sat * mx;
    bin.w += w; bin.r += r * w; bin.g += gg * w; bin.b += b * w;
  }
  const order = bins.map((x, k) => [x, k]).filter(([x]) => x.w > 0).sort((a, b) => b[0].w - a[0].w);
  const picked = [];
  for (const [x, k] of order) {
    if (picked.every(([, q]) => Math.min(Math.abs(q - k), 24 - Math.abs(q - k)) >= 3)) picked.push([x, k]);
    if (picked.length === 3) break;
  }
  const hsl = (x) => { const col = new THREE.Color(x.r / x.w, x.g / x.w, x.b / x.w); const o = {}; col.getHSL(o); return o; };
  const toHex = (h, sat, l) => '#' + new THREE.Color().setHSL(h, sat, l).getHexString();
  const cols = picked.map(([x]) => hsl(x));
  while (cols.length < 3) cols.push(cols.length ? { h: (cols[0].h + 0.33 * cols.length) % 1, s: 0.5, l: 0.5 } : { h: 0.05, s: 0.9, l: 0.55 });
  const [a, b2, c3] = cols;
  // imagem pequena do cenário inteiro (vira o fundo da página no tema Ambiente) e quão claro ele é
  const shot = document.createElement('canvas'); shot.width = 192; shot.height = 108;
  shot.getContext('2d').drawImage(K.renderer.domElement, 0, 0, 192, 108);
  const lumAvg = 0.2126 * (ar / an) + 0.7152 * (ag / an) + 0.0722 * (ab / an);
  // quanto o cenário é colorido (0 = cinza/neutro, 1 = neon): cenário apagado gera tema sóbrio
  const vivid = Math.max(0, Math.min(1, (bins.reduce((t, x) => t + x.w, 0) / Math.max(1, an) - 0.03) / 0.22));
  const S = (x) => Math.max(0.12, Math.min(1, x) * (0.25 + 0.75 * vivid));
  K.palette = {
    vivid: Number(vivid.toFixed(2)),
    bg: shot.toDataURL('image/jpeg', 0.75), lum: Number(lumAvg.toFixed(3)),
    accent: toHex(a.h, S(Math.max(0.7, a.s)), 0.5), accentLight: toHex(a.h, S(Math.max(0.7, a.s)), 0.68),
    c2: toHex(b2.h, S(Math.max(0.55, b2.s)), 0.5), c2Light: toHex(b2.h, S(Math.max(0.55, b2.s)), 0.75),
    c3: toHex(c3.h, S(Math.max(0.5, c3.s)), 0.8),
    avg: '#' + new THREE.Color(ar / an, ag / an, ab / an).getHexString(),
  };
  window.dispatchEvent(new CustomEvent('kit3d-palette', { detail: K.palette }));
}

async function setScene(name) {
  K.camBounds = null;
  setRealism(true);
  if (!SCENES[name] || SCENES[name].hide) name = DEFAULT_SCENE;
  const sc = SCENES[name];
  K.sceneName = name;
  let tex;
  try { tex = await loadHdr(sc.file); } catch (e) { return; }
  if (K.sceneName !== name) return;
  const info = tex.userData.info;
  K.photoInfo = info;
  const env = new THREE.Group();
  const rot = new THREE.Euler(0, sc.rot, 0);

  // fundo e reflexos vêm da mesma foto, girados juntos. O fundo é a foto inteira (contínua, sem emenda);
  // perto da bateria o chão da foto é projetado num chão de verdade, na altura da câmera da foto, para
  // o kit pisar nele com a mesma perspectiva, e esse chão some aos poucos (3 a 7 m) dentro do fundo.
  // (O GroundedSkybox deixava uma linha horizontal onde a foto passava de chão para parede.)
  K.ground = photoGround(tex, sc.h || 1.6, sc.rot);
  env.add(K.ground);
  K.scene.background = tex;
  K.scene.environment = tex;
  K.scene.backgroundBlurriness = 0;
  K.scene.backgroundRotation.copy(rot);
  K.scene.environmentRotation.copy(rot);
  K.scene.fog = null;
  // exposição automática: ambientes escuros (bar, show) não ficam lavados nem apagados
  const exposure = THREE.MathUtils.clamp(0.42 / Math.pow(info.avg, 0.55), 0.35, 1.6) * (sc.exp || 1);
  K.renderer.toneMappingExposure = exposure;
  K.scene.backgroundIntensity = 1.0;
  K.scene.environmentIntensity = 1.0;

  // luz principal na direção da luz mais forte da foto (nunca rasante demais)
  const key = new THREE.DirectionalLight(info.lightColor, 1.2);
  K.key = key;
  K.lightDir0 = info.lightDir.clone();
  placeKey(sc.rot);
  key.target.position.set(0, 0.6, -0.3);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -1.8, right: 1.8, top: 1.8, bottom: -1.8, near: 0.5, far: 9 });
  key.shadow.bias = -0.0003;
  key.shadow.normalBias = 0.02;
  key.shadow.radius = 6;
  key.shadow.blurSamples = 16;
  env.add(key); env.add(key.target);
  // luz de contorno: vem de trás e de cima, na cor do lugar; acende a borda dos cascos e dos pratos e
  // descola a bateria do fundo (sem ela o kit parecia "colado" na foto)
  const rim = new THREE.DirectionalLight(new THREE.Color(info.lightColor).lerp(new THREE.Color(1, 1, 1), 0.4), 0.9);
  rim.position.set(-0.8, 2.6, -3.2); rim.target.position.set(0, 0.6, -0.3);
  env.add(rim); env.add(rim.target);
  // sem holofote extra em cima do kit: a luz vem só da foto (o holofote deixava a bateria "recortada")

  // chão invisível que só recebe a sombra (como em foto de produto): a bateria pisa no chão da própria
  // foto. O disco de chão de antes refletia o ambiente e parecia um prato transparente em volta do kit
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(10, 10), new THREE.ShadowMaterial({ opacity: 0.42, depthWrite: false }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(0, 0.001, -0.25);
  floor.receiveShadow = true;
  env.add(floor);
  K.contact.material.opacity = 0.5;

  if (K.env) K.scene.remove(K.env);
  K.env = env;
  K.scene.add(env);
  if (K.bloom) K.bloom.strength = 0.1;
  K.palReq = performance.now() + 400;
  K.qWait = performance.now() + 3000;   // trocar de cenário dá trancos: não conta como lentidão
  applyWeather();
  applyStudio();
}

// fundo infinito (como foto de produto em estúdio): a foto do cenário some e fica uma cor lisa; a luz e
// os reflexos continuam vindo da foto. Usado no player do curso.
// A cor passa pela exposição e pelo ACES no fim da imagem: aqui faz a conta ao contrário para ela sair
// na tela exatamente como foi pedida (senão cada cenário deixava o fundo de uma cor diferente).
function untoneColor(hex) {
  const t = new THREE.Color(hex);   // linear
  const inM = new THREE.Matrix3().set(0.59719, 0.35458, 0.04823, 0.07600, 0.90834, 0.01566, 0.02840, 0.13383, 0.83777);
  const outM = new THREE.Matrix3().set(1.60475, -0.53108, -0.07367, -0.10208, 1.10813, -0.00605, -0.00327, -0.07276, 1.07602);
  const y = new THREE.Vector3(t.r, t.g, t.b).applyMatrix3(outM.clone().invert());
  const fit = (v) => {   // inverso de RRTAndODTFit
    v = Math.min(0.95, Math.max(0, v));
    const A = 1 - 0.983729 * v, B = 0.0245786 - 0.432951 * v, C = -(0.000090537 + 0.238081 * v);
    return (-B + Math.sqrt(B * B - 4 * A * C)) / (2 * A);
  };
  const x = new THREE.Vector3(fit(y.x), fit(y.y), fit(y.z)).applyMatrix3(inM.clone().invert())
    .multiplyScalar(0.6 / Math.max(0.05, K.renderer.toneMappingExposure));
  return new THREE.Color().setRGB(Math.max(0, x.x), Math.max(0, x.y), Math.max(0, x.z));
}
function applyStudio() {
  if (!K.scene || !K.env) return;
  const on = !!K.studio;
  if (K.ground) K.ground.visible = !on;
  K.scene.background = on ? untoneColor(K.studio) : K.scene.environment;
}

/* ---------- visual da bateria: cor, acabamento, ferragens, pratos e peles ---------- */
function woodWrapTex(color) {
  const t = canvasTex(1024, 256, (g) => {
    const c = new THREE.Color(color);
    for (let x = 0; x < 1024; x++) {
      const v = 0.75 + 0.18 * Math.sin(x * 0.045 + Math.sin(x * 0.011) * 3) + (Math.random() - 0.5) * 0.08;
      g.fillStyle = `rgb(${(c.r * 255 * v) | 0},${(c.g * 255 * v) | 0},${(c.b * 255 * v) | 0})`;
      g.fillRect(x, 0, 1, 256);
    }
    grain(g, 1024, 256, 14);
  });
  t.wrapS = THREE.RepeatWrapping;
  return t;
}

function sparkleTex() {
  const t = canvasTex(512, 512, (g) => {
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, 512, 512);
    for (let k = 0; k < 9000; k++) { const v = 150 + Math.random() * 105; g.fillStyle = `rgb(${v | 0},${v | 0},${v | 0})`; g.fillRect(Math.random() * 512, Math.random() * 512, 1.5, 1.5); }
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(3, 1);
  return t;
}

const LOOK = { color: '#7c111c', finish: 'laca', hardware: 'cromado', cymbals: 'classico', heads: 'porosa' };

function applyLook(opts = {}) {
  Object.assign(LOOK, opts);
  const m = MAT.lacquer;
  if (m.map) { m.map.dispose(); m.map = null; }
  m.color.set(LOOK.color);
  m.metalness = 0.05; m.roughness = 0.32; m.clearcoat = 1; m.clearcoatRoughness = 0.06;
  if (LOOK.finish === 'sparkle') { m.map = sparkleTex(); m.metalness = 0.55; m.roughness = 0.38; }
  else if (LOOK.finish === 'madeira' && K.real) {   // nogueira de verdade (textura fotográfica)
    const t = new THREE.TextureLoader().load('/tex/black_walnut_veneer_01/diff.jpg');
    t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(2, 1); t.anisotropy = 8;
    m.map = t; m.color.set('#ffffff'); m.roughness = 0.4; m.clearcoatRoughness = 0.05;
  }
  else if (LOOK.finish === 'madeira') { m.map = woodWrapTex(LOOK.color); m.color.set('#ffffff'); m.roughness = 0.42; m.clearcoatRoughness = 0.12; }
  else if (LOOK.finish === 'fosco') { m.roughness = 0.75; m.clearcoat = 0; }
  m.needsUpdate = true;
  const c = MAT.chrome;
  if (LOOK.hardware === 'preto') { c.color.set('#1b1c1f'); c.roughness = 0.22; } else { c.color.set('#f2f4f6'); c.roughness = 0.12; }
  const cy = MAT.cymbal;
  if (LOOK.cymbals === 'brilhante') { cy.color.set('#fff3c8'); cy.roughness = 0.16; }
  else if (LOOK.cymbals === 'escuro') { cy.color.set('#8a6a44'); cy.roughness = 0.5; }
  else { cy.color.set('#ffffff'); cy.roughness = 0.32; }
  for (const piece of Object.values(K.pieces)) {
    const u = piece.userData;
    if (!u.headMat) continue;
    const hm = u.headMat;
    if (LOOK.heads === 'transparente') { hm.color.set('#d9dde0'); hm.roughness = 0.2; hm.transparent = true; hm.opacity = 0.55; }
    else if (LOOK.heads === 'preta') { hm.color.set('#2a2a2d'); hm.roughness = 0.45; hm.transparent = false; hm.opacity = 1; }
    else { hm.color.set('#ffffff'); hm.roughness = 0.88; hm.transparent = false; hm.opacity = 1; }
    hm.needsUpdate = true;
  }
}

/* ---------- cena ---------- */
const K = {
  ready: false, renderer: null, scene: null, camera: null, el: null, pieces: {}, anims: [], sticks: [], onPick: null,
  camName: 'banco', camFrom: null, camTo: null, camT: 1, hhClosed: true, visible: true, raf: 0, last: 0,
  zoom: 1, baseFov: 54, energy: 0, beatAt: -1e9,
};

const CAMS = {
  banco: { pos: new THREE.Vector3(0.02, 1.36, 0.98), look: new THREE.Vector3(0.04, 0.74, -0.34), fov: 54 },
  frente: { pos: new THREE.Vector3(0.55, 1.18, -2.35), look: new THREE.Vector3(0.02, 0.66, -0.25), fov: 40 },
  // atrás e acima do baterista: a bateria embaixo e o público lá na frente
  palco: { pos: new THREE.Vector3(0.0, 2.05, 2.5), look: new THREE.Vector3(0.0, 0.95, -2.0), fov: 56 },
};

function build() {
  const scene = K.scene;

  K.contact = new THREE.Mesh(new THREE.CircleGeometry(0.75, 48), new THREE.MeshBasicMaterial({ map: contactTex(), transparent: true, opacity: 0.35, depthWrite: false }));
  K.contact.rotation.x = -Math.PI / 2;
  K.contact.position.set(0.05, 0.005, -0.25);
  scene.add(K.contact);

  // bumbo (eixo virado para o baterista) e pedal
  const kick = drum(7, 0.28, 0.42, { kick: true });
  kick.rotation.x = Math.PI / 2;
  kick.position.set(0, 0.285, -0.42);
  scene.add(kick);
  K.pieces[7] = kick;
  for (const sx of [-1, 1]) scene.add(rod(new THREE.Vector3(sx * 0.2, 0.2, -0.58), new THREE.Vector3(sx * 0.34, 0.005, -0.7), 0.007, MAT.chrome));
  const pedal = new THREE.Group();
  pedal.position.set(0, 0, -0.1);
  const board = new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.012, 0.26), MAT.darkMetal);
  board.position.set(0, 0.05, 0.13);
  board.rotation.x = 0.28;
  board.castShadow = true;
  pedal.add(board);
  const heel = new THREE.Mesh(new RoundedBoxGeometry(0.075, 0.012, 0.07, 2, 0.004), MAT.darkMetal);
  heel.position.set(0, 0.008, 0.27); heel.castShadow = true; pedal.add(heel);
  const base = new THREE.Mesh(new RoundedBoxGeometry(0.16, 0.01, 0.05, 2, 0.004), MAT.darkMetal);
  base.position.set(0, 0.006, 0.0); pedal.add(base);
  for (const sx of [-1, 1]) {
    const post = rod(new THREE.Vector3(sx * 0.065, 0.01, 0.0), new THREE.Vector3(sx * 0.065, 0.13, 0.02), 0.007, MAT.chrome);
    pedal.add(post);
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.016, 12), MAT.darkMetal);
    cap.rotation.z = Math.PI / 2; cap.position.set(sx * 0.065, 0.11, 0.02); pedal.add(cap);
  }
  pedal.add(rod(new THREE.Vector3(-0.065, 0.11, 0.02), new THREE.Vector3(0.065, 0.11, 0.02), 0.004, MAT.chrome));
  const spring = new THREE.Mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.07, 10), new THREE.MeshStandardMaterial({ color: 0x9aa0a6, metalness: 0.9, roughness: 0.35, wireframe: false }));
  spring.position.set(0.075, 0.06, 0.02); pedal.add(spring);
  const chain = rod(new THREE.Vector3(0, 0.1, 0.035), new THREE.Vector3(0, 0.055, 0.2), 0.0035, MAT.darkMetal);
  pedal.add(chain);
  const beaterPivot = new THREE.Group();
  beaterPivot.position.set(0, 0.11, 0.02);
  const shaft = rod(new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, 0.2, 0), 0.004, MAT.chrome);
  beaterPivot.add(shaft);
  const ball = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 0.03, 20), new THREE.MeshStandardMaterial({ color: 0xeeeeee, roughness: 0.7 }));
  ball.rotation.z = Math.PI / 2;
  ball.position.y = 0.2;
  beaterPivot.add(ball);
  beaterPivot.rotation.x = 0.55;
  pedal.add(beaterPivot);
  scene.add(pedal);
  K.beater = beaterPivot;

  // caixa
  const snare = drum(0, 0.18, 0.13, { snare: true, worn: true });
  snare.position.set(-0.3, 0.64, -0.02);
  snare.rotation.set(0.13, 0, 0.04);
  scene.add(snare);
  K.pieces[0] = snare;
  scene.add(rod(new THREE.Vector3(-0.3, 0.02, -0.02), new THREE.Vector3(-0.3, 0.57, -0.02), 0.008, MAT.chrome));
  tripod(scene, new THREE.Vector3(-0.3, 0, -0.02), 0.2, 0.22);

  // tons em cima do bumbo
  const t1 = drum(1, 0.127, 0.2);
  t1.position.set(-0.15, 0.83, -0.42);
  t1.rotation.set(0.42, 0, 0.12);
  scene.add(t1);
  K.pieces[1] = t1;
  const t2 = drum(2, 0.152, 0.22);
  t2.position.set(0.17, 0.84, -0.43);
  t2.rotation.set(0.42, 0, -0.12);
  scene.add(t2);
  K.pieces[2] = t2;
  scene.add(rod(new THREE.Vector3(0, 0.57, -0.42), new THREE.Vector3(0, 0.68, -0.42), 0.012, MAT.chrome));
  scene.add(rod(new THREE.Vector3(0, 0.68, -0.42), new THREE.Vector3(-0.12, 0.72, -0.45), 0.008, MAT.chrome));
  scene.add(rod(new THREE.Vector3(0, 0.68, -0.42), new THREE.Vector3(0.14, 0.73, -0.46), 0.008, MAT.chrome));
  const block = new THREE.Mesh(new RoundedBoxGeometry(0.05, 0.05, 0.04, 2, 0.008), MAT.chrome);
  block.position.set(0, 0.68, -0.42); scene.add(block);
  for (const [x, y, z] of [[-0.12, 0.72, -0.45], [0.14, 0.73, -0.46]]) {
    const ballJ = new THREE.Mesh(new THREE.SphereGeometry(0.014, 14, 10), MAT.chrome);
    ballJ.position.set(x, y, z); scene.add(ballJ);
  }
  const base0 = new THREE.Mesh(new RoundedBoxGeometry(0.07, 0.03, 0.05, 2, 0.006), MAT.chrome);
  base0.position.set(0, 0.565, -0.42); scene.add(base0);

  // surdo com pés
  const fl = drum(3, 0.205, 0.38);
  fl.position.set(0.47, 0.5, 0.02);
  fl.rotation.set(0.06, 0, -0.04);
  scene.add(fl);
  K.pieces[3] = fl;
  for (const a of [0.6, 2.4, 4.3]) {
    const p = new THREE.Vector3(0.47 + Math.cos(a) * 0.22, 0.45, 0.02 + Math.sin(a) * 0.22);
    const foot = new THREE.Vector3(0.47 + Math.cos(a) * 0.3, 0.012, 0.02 + Math.sin(a) * 0.3);
    scene.add(rod(p, foot, 0.0065, MAT.chrome));
    const br = new THREE.Mesh(new RoundedBoxGeometry(0.03, 0.04, 0.026, 2, 0.005), MAT.chrome);
    br.position.copy(p); br.rotation.y = -a; scene.add(br);
    const rub = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.013, 0.022, 12), MAT.rubber);
    rub.position.copy(foot).setY(0.011); scene.add(rub);
  }

  // chimbal: prato de baixo fixo, de cima sobe e desce com o pedal
  const hh = new THREE.Group();
  hh.position.set(-0.64, 0.9, -0.08);
  hh.rotation.z = 0.04;
  const hhBottom = cymbal(4, 0.18, { topHardware: false });
  hhBottom.rotation.x = Math.PI;
  hhBottom.position.y = 0.0;
  hh.add(hhBottom);
  const hhTop = cymbal(4, 0.18, { topHardware: false });
  hhTop.position.y = 0.012;
  {
    const clutch = new THREE.Group();
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.009, 0.035, 14), MAT.chrome);
    body.position.y = 0.045; clutch.add(body);
    for (const y of [0.025, 0.065]) {
      const nut = new THREE.Mesh(new THREE.CylinderGeometry(0.013, 0.013, 0.007, 6), MAT.chrome);
      nut.position.y = y; clutch.add(nut);
    }
    const felt = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.008, 18), MAT.felt);
    felt.position.y = 0.018; clutch.add(felt);
    const knob = new THREE.Mesh(new THREE.CylinderGeometry(0.005, 0.005, 0.02, 8), MAT.chrome);
    knob.rotation.z = Math.PI / 2; knob.position.set(0.014, 0.045, 0); clutch.add(knob);
    hhTop.add(clutch);
  }
  hh.add(hhTop);
  hh.userData = { pad: 4, kind: 'hat', r: 0.18, top: hhTop, mesh: hhTop.userData.mesh };
  scene.add(hh);
  K.pieces[4] = hh;
  scene.add(rod(new THREE.Vector3(-0.64, 0.02, -0.08), new THREE.Vector3(-0.64, 0.96, -0.08), 0.007, MAT.chrome));
  tripod(scene, new THREE.Vector3(-0.64, 0, -0.08), 0.24, 0.24);
  const hhPlate = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.01, 0.22), MAT.darkMetal);
  hhPlate.position.set(-0.6, 0.04, 0.12);
  hhPlate.rotation.x = 0.22;
  scene.add(hhPlate);
  K.hhPlate = hhPlate;
  const hhHeel = new THREE.Mesh(new RoundedBoxGeometry(0.075, 0.012, 0.06, 2, 0.004), MAT.darkMetal);
  hhHeel.position.set(-0.6, 0.008, 0.25); scene.add(hhHeel);
  for (const sx of [-1, 1]) scene.add(rod(new THREE.Vector3(-0.64 + sx * 0.035, 0.012, -0.06), new THREE.Vector3(-0.64 + sx * 0.012, 0.2, -0.08), 0.006, MAT.chrome));

  // crash e ride em pedestais
  const crash = cymbal(5, 0.23);
  crash.position.set(-0.5, 1.16, -0.6);
  crash.rotation.set(0.38, 0, 0.18);
  scene.add(crash);
  K.pieces[5] = crash;
  scene.add(rod(new THREE.Vector3(-0.58, 0.02, -0.75), new THREE.Vector3(-0.5, 1.13, -0.62), 0.008, MAT.chrome));
  tripod(scene, new THREE.Vector3(-0.58, 0, -0.75), 0.3, 0.28);
  const ride = cymbal(6, 0.27);
  ride.position.set(0.72, 1.02, -0.36);
  ride.rotation.set(0.22, 0, -0.2);
  scene.add(ride);
  K.pieces[6] = ride;
  scene.add(rod(new THREE.Vector3(0.84, 0.02, -0.5), new THREE.Vector3(0.72, 0.99, -0.38), 0.008, MAT.chrome));
  tripod(scene, new THREE.Vector3(0.84, 0, -0.5), 0.3, 0.28);

  mics(scene);

  // anéis de seleção e de "vem aí" (treino)
  for (const [pad, piece] of Object.entries(K.pieces)) {
    const u = piece.userData;
    const r = (u.r || 0.2) + 0.018;
    const sel = ring(r, 0xff5a1f);
    const cue = ring(r + 0.01, PAD_COLORS[pad]);
    const y = u.kind === 'drum' ? u.depth / 2 + 0.012 : 0.04;
    sel.position.y = y; cue.position.y = y;
    piece.add(sel); piece.add(cue);
    u.sel = sel; u.cueRing = cue;
    // escondidos de verdade quando apagados: a sombra de canto (GTAO) ignora transparência e desenhava
    // um círculo em volta de cada peça com os anéis "invisíveis"
    sel.visible = false; cue.visible = false;
    piece.traverse((o) => { if (o.isMesh && o.userData.pad === undefined) o.userData.pad = Number(pad); });
  }

  // baquetas: o "punho" fica na mão; a ponta é o que bate
  for (const side of [-1, 1]) {
    const pivot = new THREE.Group();
    const stick = new THREE.Group();
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.0055, 0.0075, 0.41, 14), MAT.stick);
    body.rotation.x = Math.PI / 2;
    body.position.z = 0.205 - 0.12;
    body.castShadow = true;
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.0085, 14, 10), MAT.stick);
    tip.scale.set(1, 1, 1.5);
    tip.position.z = 0.41 - 0.12;
    stick.add(body); stick.add(tip);
    pivot.add(stick);
    scene.add(pivot);
    const rest = { hand: new THREE.Vector3(side * 0.17, 0.9, 0.36), target: new THREE.Vector3(side * 0.12 - 0.12, 0.7, -0.02), pitch: 0.35 };
    K.sticks.push({ side, pivot, rest, hand: rest.hand.clone(), target: rest.target.clone(), pitch: rest.pitch, strike: null, lastHit: -1e9 });
  }

  const pmrem = new THREE.PMREMGenerator(K.renderer);
  K.roomEnv = pmrem.fromScene(new RoomEnvironment(), 0.03).texture;
  scene.environment = K.roomEnv;
}

/* ---------- microfones ---------- */
function micBody(kind) {
  const m = new THREE.Group();
  const black = new THREE.MeshStandardMaterial({ color: 0x1a1b1e, metalness: 0.6, roughness: 0.35 });
  const grille = new THREE.MeshStandardMaterial({ color: 0x8d9298, metalness: 0.9, roughness: 0.45 });
  if (kind === 'condensador') {   // overhead fino (lápis)
    const b = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.13, 16), MAT.chrome); b.position.y = 0.065; m.add(b);
    const tip = new THREE.Mesh(new THREE.CylinderGeometry(0.0115, 0.0115, 0.028, 16), grille); tip.position.y = 0.14; m.add(tip);
  } else if (kind === 'bumbo') {  // dinâmico grande
    const b = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.02, 0.13, 20), black); b.position.y = 0.065; m.add(b);
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.03, 20, 14), grille); tip.scale.set(1, 0.8, 1); tip.position.y = 0.14; m.add(tip);
  } else {                        // dinâmico da caixa
    const b = new THREE.Mesh(new THREE.CylinderGeometry(0.0125, 0.0105, 0.12, 16), black); b.position.y = 0.06; m.add(b);
    const tip = new THREE.Mesh(new THREE.CylinderGeometry(0.0135, 0.0125, 0.04, 16), grille); tip.position.y = 0.135; m.add(tip);
  }
  m.traverse((o) => { if (o.isMesh) o.castShadow = true; });
  return m;
}
function aimAt(obj, from, to) {
  obj.position.copy(from);
  obj.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3().subVectors(to, from).normalize());
}
function boomStand(root, base, top, tip) {
  tripod(root, base, 0.3, 0.3);
  root.add(rod(new THREE.Vector3(base.x, 0.02, base.z), top, 0.009, MAT.darkMetal));
  root.add(rod(top, tip, 0.007, MAT.darkMetal));
  const joint = new THREE.Mesh(new THREE.SphereGeometry(0.016, 12, 10), MAT.darkMetal);
  joint.position.copy(top); root.add(joint);
  const counter = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.05, 14), MAT.darkMetal);
  aimAt(counter, new THREE.Vector3().lerpVectors(top, tip, -0.18), top); root.add(counter);
}
function mics(root) {
  // overheads acima da bateria, apontando para o meio do kit
  for (const [bx, bz, tx, tz] of [[-0.95, -1.05, -0.35, -0.45], [0.98, -1.0, 0.38, -0.42]]) {
    const top = new THREE.Vector3(bx * 0.85, 1.62, bz * 0.85);
    const tip = new THREE.Vector3(tx, 1.78, tz);
    boomStand(root, new THREE.Vector3(bx, 0, bz), top, tip);
    const m = micBody('condensador');
    aimAt(m, tip, new THREE.Vector3(tx * 0.4, 0.7, tz + 0.05));
    root.add(m);
  }
  // caixa: microfone preso no aro, apontando para o meio da pele
  const sm = micBody('caixa');
  aimAt(sm, new THREE.Vector3(-0.36, 0.73, -0.24), new THREE.Vector3(-0.3, 0.66, -0.04));
  root.add(sm);
  const clip = new THREE.Mesh(new RoundedBoxGeometry(0.02, 0.03, 0.02, 2, 0.004), MAT.darkMetal);
  clip.position.set(-0.37, 0.7, -0.2); root.add(clip);
  // bumbo: pedestal baixo na frente, olhando para o furo da pele
  const kb = new THREE.Vector3(0.12, 0, -1.0);
  tripod(root, kb, 0.12, 0.15);
  const kTop = new THREE.Vector3(0.12, 0.22, -0.98);
  root.add(rod(new THREE.Vector3(kb.x, 0.02, kb.z), kTop, 0.007, MAT.darkMetal));
  const km = micBody('bumbo');
  aimAt(km, new THREE.Vector3(0.11, 0.22, -0.86), new THREE.Vector3(0.11, 0.18, -0.5));
  root.add(km);
}

/* ---------- clima: chuva, neblina e sol, reagindo às batidas ---------- */
// fica preso na cena (não no cenário), então continua ao trocar de cenário

function softDotTex() {
  return canvasTex(64, 64, (g) => {
    const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.35, 'rgba(255,255,255,0.55)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
  });
}

// chuva caindo: cada gota é uma fitinha virada para a câmera, esticada na direção da queda (borrão de
// movimento), mais grossa e transparente perto, fininha longe; brilha com a luz do lugar. Tudo na placa de vídeo.
function rainSheet(n = 9000) {
  const quad = new THREE.PlaneGeometry(1, 1); quad.translate(0, 0.5, 0);
  const geo = new THREE.InstancedBufferGeometry();
  // o canto de cada fitinha vai em aCorner; position fica zerado para a sombra ambiente (GTAO), que desenha a
  // geometria crua, não ver um quadrado de 1 m no meio da bateria
  geo.index = quad.index; geo.setAttribute('aCorner', quad.attributes.position); geo.setAttribute('uv', quad.attributes.uv);
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(quad.attributes.position.count * 3), 3));
  const off = new Float32Array(n * 3), seed = new Float32Array(n);
  for (let i = 0; i < n; i++) { off.set([(Math.random() - 0.5) * 16, Math.random() * 8, (Math.random() - 0.5) * 16], i * 3); seed[i] = Math.random(); }
  geo.setAttribute('aOff', new THREE.InstancedBufferAttribute(off, 3));
  geo.setAttribute('aSeed', new THREE.InstancedBufferAttribute(seed, 1));
  geo.instanceCount = n;
  const mat = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uCenter: { value: new THREE.Vector3() }, uK: { value: 1 }, uWind: { value: new THREE.Vector2(0.9, 0.3) }, uTint: { value: new THREE.Color(0.75, 0.8, 0.9) } },
    vertexShader: `attribute vec3 aOff, aCorner; attribute float aSeed; uniform float uTime; uniform vec3 uCenter; uniform vec2 uWind; varying vec2 vUv; varying float vA;
      void main() {
        float sp = 8.5 + aSeed * 3.5;
        vec3 vel = vec3(uWind.x, -sp, uWind.y);
        vec3 p = aOff;
        p.y = mod(p.y - uTime * sp, 8.0) - 0.3;
        p.xz += uWind * (8.0 - p.y) / sp;
        p.xz = uCenter.xz + mod(p.xz - uCenter.xz + 8.0, 16.0) - 8.0;
        vec3 dir = normalize(vel);
        vec3 toCam = normalize(cameraPosition - p);
        vec3 side = normalize(cross(dir, toCam));
        float d = length(cameraPosition - p);
        float L = 0.28 + aSeed * 0.25;                      // rastro da gota em 1/30 s
        float W = mix(0.006, 0.016, clamp(1.0 - d / 6.0, 0.0, 1.0)) * (0.7 + aSeed * 0.6);
        vec3 wp = p + side * aCorner.x * W - dir * aCorner.y * L;
        vUv = uv;
        vA = smoothstep(-0.3, 0.3, p.y) * (1.0 - smoothstep(4.0, 16.0, d)) * smoothstep(0.35, 1.2, d) * (0.55 + 0.45 * aSeed);   // (smoothstep invertido dá NaN em algumas placas)
        gl_Position = projectionMatrix * viewMatrix * vec4(wp, 1.0);
      }`,
    fragmentShader: `uniform float uK; uniform vec3 uTint; varying vec2 vUv; varying float vA;
      void main() {
        float across = max(0.0, 1.0 - abs(vUv.x - 0.5) * 2.0);
        float along = (1.0 - smoothstep(0.75, 1.0, vUv.y)) * smoothstep(0.0, 0.5, vUv.y);   // a cabeça da gota (embaixo) mais forte
        float a = pow(across, 1.6) * along * vA;
        gl_FragColor = vec4(uTint * a * 0.3 * uK, 1.0);
      }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false, side: THREE.DoubleSide,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.frustumCulled = false;
  return mesh;
}

// respingos: cada gota é um risquinho na direção em que voa (água de verdade parece risco, não bolinha)
function sprayPool(max = 1400) {
  const pos = new Float32Array(max * 6), col = new Float32Array(max * 6);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3).setUsage(THREE.DynamicDrawUsage));
  const mesh = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
  mesh.frustumCulled = false;
  // a cabeça de cada gota: um pontinho brilhante (a linha sozinha some na tela)
  const hp = new Float32Array(max * 3), hc = new Float32Array(max * 3);
  const hgeo = new THREE.BufferGeometry();
  hgeo.setAttribute('position', new THREE.BufferAttribute(hp, 3).setUsage(THREE.DynamicDrawUsage));
  hgeo.setAttribute('color', new THREE.BufferAttribute(hc, 3).setUsage(THREE.DynamicDrawUsage));
  const heads = new THREE.Points(hgeo, new THREE.PointsMaterial({ size: 0.006, map: softDotTex(), vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
  heads.frustumCulled = false;
  mesh.add(heads);
  const ps = [];
  return {
    mesh,
    add(p, v, life, c) { if (ps.length < max) ps.push({ p: p.clone(), v: v.clone(), life, max: life, c }); },
    update(dt) {
      let n = 0;
      for (let i = ps.length - 1; i >= 0; i--) {
        const q = ps[i];
        q.life -= dt;
        q.v.y -= 9.8 * dt; q.v.multiplyScalar(1 - 0.6 * dt);
        q.p.addScaledVector(q.v, dt);
        if (q.p.y < 0.003 && q.v.y < 0) { q.p.y = 0.003; q.v.set(q.v.x * 0.25, 0, q.v.z * 0.25); q.life = Math.min(q.life, 0.12); }
        if (q.life <= 0) { ps[i] = ps[ps.length - 1]; ps.pop(); }
      }
      for (const q of ps) {
        const a = Math.min(1, q.life / q.max * 1.6), L = 0.012 + Math.min(0.05, q.v.length() * 0.011);
        const d = q.v.lengthSq() > 1e-6 ? q.v.clone().normalize() : new THREE.Vector3(0, 1, 0);
        pos.set([q.p.x, q.p.y, q.p.z, q.p.x - d.x * L, q.p.y - d.y * L, q.p.z - d.z * L], n * 6);
        col.set([q.c.r * a, q.c.g * a, q.c.b * a, q.c.r * a * 0.2, q.c.g * a * 0.2, q.c.b * a * 0.2], n * 6);
        hp.set([q.p.x, q.p.y, q.p.z], n * 3); hc.set([q.c.r * a, q.c.g * a, q.c.b * a], n * 3);
        n++;
      }
      geo.setDrawRange(0, n * 2); hgeo.setDrawRange(0, n);
      hgeo.attributes.position.needsUpdate = true; hgeo.attributes.color.needsUpdate = true;
      geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true;
    },
    clear() { ps.length = 0; geo.setDrawRange(0, 0); hgeo.setDrawRange(0, 0); },
  };
}

// pontos macios de tamanho variável: poeira no sol e nuvens de neblina
function puffPool(max, { tex, blending = THREE.NormalBlending }) {
  const pos = new Float32Array(max * 3), size = new Float32Array(max), alpha = new Float32Array(max), col = new Float32Array(max * 3), rot = new Float32Array(max);
  const geo = new THREE.BufferGeometry();
  for (const [k, a, d] of [['position', pos, 3], ['aSize', size, 1], ['aAlpha', alpha, 1], ['aCol', col, 3], ['aRot', rot, 1]]) geo.setAttribute(k, new THREE.BufferAttribute(a, d).setUsage(THREE.DynamicDrawUsage));
  const mat = new THREE.ShaderMaterial({
    uniforms: { uMap: { value: tex }, uScale: { value: 500 } },
    vertexShader: `attribute float aSize, aAlpha, aRot; attribute vec3 aCol; uniform float uScale; varying float vA; varying vec3 vC; varying float vR;
      void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv;
        gl_PointSize = min(900.0, aSize * uScale / max(0.2, -mv.z)); vA = aAlpha * smoothstep(0.1, 0.5, -mv.z); vC = aCol; vR = aRot; }`,
    fragmentShader: `uniform sampler2D uMap; varying float vA; varying vec3 vC; varying float vR;
      void main() { vec2 c = gl_PointCoord - 0.5; float s = sin(vR), co = cos(vR); vec2 uv = vec2(co * c.x - s * c.y, s * c.x + co * c.y) + 0.5;
        float a = texture2D(uMap, uv).a * vA; if (a < 0.002) discard; gl_FragColor = vec4(vC, a); }`,
    transparent: true, depthWrite: false, blending, toneMapped: false,
  });
  const mesh = new THREE.Points(geo, mat);
  mesh.frustumCulled = false;
  const ps = [];
  return {
    mesh, ps,
    add(o) { if (ps.length < max) ps.push(Object.assign({ v: new THREE.Vector3(), age: 0, rot: Math.random() * 6.28, spin: (Math.random() - 0.5) * 0.4, grow: 0, drag: 1.2, g: 0, a: 1, life: Infinity, fadeIn: 0.4 }, o, { p: o.p.clone() })); },
    update(dt, fn) {
      for (let i = ps.length - 1; i >= 0; i--) {
        const q = ps[i];
        q.age += dt;
        if (fn) fn(q, dt);
        q.v.y -= q.g * dt; q.v.multiplyScalar(Math.max(0, 1 - q.drag * dt));
        q.p.addScaledVector(q.v, dt); q.size += q.grow * dt; q.rot += q.spin * dt;
        if (q.age > q.life) { ps[i] = ps[ps.length - 1]; ps.pop(); }
      }
      ps.forEach((q, n) => {
        const fade = Math.min(1, q.age / q.fadeIn) * (q.life === Infinity ? 1 : Math.max(0, 1 - q.age / q.life) ** 1.3);
        pos.set([q.p.x, q.p.y, q.p.z], n * 3); size[n] = q.size; alpha[n] = q.a * fade; col.set([q.c.r, q.c.g, q.c.b], n * 3); rot[n] = q.rot;
      });
      geo.setDrawRange(0, ps.length);
      for (const k of ['position', 'aSize', 'aAlpha', 'aCol', 'aRot']) geo.attributes[k].needsUpdate = true;
      mat.uniforms.uScale.value = K.renderer.domElement.height / (2 * Math.tan(THREE.MathUtils.degToRad(K.camera.fov) / 2));
    },
  };
}

// anéis de água que se abrem na pele do tambor
function ripplePool(max = 48) {
  const tex = canvasTex(128, 128, (g) => { g.strokeStyle = 'rgba(255,255,255,0.9)'; g.lineWidth = 5; g.beginPath(); g.arc(64, 64, 58, 0, 7); g.stroke(); g.strokeStyle = 'rgba(255,255,255,0.35)'; g.lineWidth = 3; g.beginPath(); g.arc(64, 64, 44, 0, 7); g.stroke(); });
  const rs = [];
  for (let i = 0; i < max; i++) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, color: 0x9fb4cc, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2 }));
    m.visible = false; rs.push({ m, age: 9, dur: 0.5, r: 0.1 });
  }
  let next = 0;
  return {
    meshes: rs.map((r) => r.m),
    add(p, normal, r, dur = 0.45, k = 0.8) {
      const q = rs[next++ % max];
      q.m.position.copy(p).addScaledVector(normal, 0.003);
      q.m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), normal);
      q.age = 0; q.dur = dur; q.r = r; q.k = k; q.m.visible = true;
    },
    update(dt) {
      for (const q of rs) {
        if (!q.m.visible) continue;
        q.age += dt;
        const e = q.age / q.dur;
        if (e >= 1) { q.m.visible = false; continue; }
        q.m.scale.setScalar(0.02 + q.r * 2 * easeOut(e));
        q.m.material.opacity = (1 - e) * q.k;
      }
    },
  };
}

// a pele/prato virado para onde (o "pra cima" da peça no mundo)
function padNormal(pad) {
  const p = K.pieces[pad];
  return new THREE.Vector3(0, 1, 0).applyQuaternion(p.getWorldQuaternion(new THREE.Quaternion())).normalize();
}

function randTangent(n) {
  const a = new THREE.Vector3(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5);
  return a.addScaledVector(n, -a.dot(n)).normalize();
}

/* ---------- climas e efeitos por cenário ----------
   Cada cenário oferece só o que faz sentido nele: ao ar livre tem chuva, tempestade, neblina, sol, neve e
   vaga-lumes; dentro (estúdio, bar, galpão) tem luzes de show móveis, gelo seco e festa com confete; onde a
   foto tem janela, o sol entra por ela. Cada modo é uma soma de camadas, e toda batida mexe nelas. */
const FX = {
  off: { name: 'Limpo', layers: [] },
  chuva: { name: 'Chuva', layers: ['rain'] },
  tempestade: { name: 'Tempestade', layers: ['rain', 'storm'] },
  neblina: { name: 'Neblina', layers: ['fog'] },
  sol: { name: 'Sol', layers: ['sun'] },
  janela: { name: 'Sol na janela', layers: ['sun'] },
  neve: { name: 'Neve', layers: ['snow'] },
  vagalumes: { name: 'Vaga-lumes', layers: ['fireflies'] },
  luzes: { name: 'Luzes de show', layers: ['lights', 'haze'] },
  gelo: { name: 'Gelo seco', layers: ['groundfog'] },
  festa: { name: 'Festa', layers: ['lights', 'groundfog', 'confetti'] },
};
const INDOOR_FX = ['luzes', 'gelo', 'festa'];
function sceneFx(name) {
  const sc = SCENES[name];
  if (sc && sc.fx) return ['off', ...sc.fx];
  return ['off', ...INDOOR_FX, ...(sc && sc.window ? ['janela'] : [])];
}

// cor do lugar (luz mais forte da foto) e o quanto ele é claro
function placeLight() {
  const info = K.photoInfo && SCENES[K.sceneName] ? K.photoInfo : null;
  return { col: info ? new THREE.Color(info.lightColor) : new THREE.Color(1, 0.92, 0.82), avg: info ? info.avg : 0.4 };
}
// de onde vem o sol: a luz mais forte da foto (a janela, o sol do céu); sem foto, alto à esquerda
function sunDir() {
  if (K.key && SCENES[K.sceneName]) return K.key.position.clone().sub(new THREE.Vector3(0, 0.6, -0.3)).normalize();
  return new THREE.Vector3(-0.5, 0.75, 0.42).normalize();
}

const LAYERS = {
  /* ---- chuva: fitas borradas, tudo molhado, anéis nas peles e no chão; a baquetada espirra água ---- */
  rain: {
    build(g, L) {
      L.sheet = rainSheet(12000); L.sheet.geometry.instanceCount = 4500; g.add(L.sheet);
      L.bolt = new THREE.HemisphereLight(0xcfe0ff, 0x223044, 0); g.add(L.bolt);
      L.fog = new THREE.FogExp2(0x2a3340, 0.016); W.fogs.push(L.fog);
      L.wet = [];
      for (const piece of Object.values(K.pieces)) piece.traverse((o) => {
        for (const m of [].concat(o.material || [])) if (m && m.roughness !== undefined && !L.wet.some((w) => w.m === m)) { L.wet.push({ m, r: m.roughness }); m.roughness = Math.max(0.06, m.roughness * 0.45); }
      });
    },
    dispose(L) { for (const w of L.wet) w.m.roughness = w.r; },
    hit(L, h) {
      const c = new THREE.Color(1.0, 1.1, 1.25);
      const count = Math.round((h.kick ? 28 : h.cym ? 20 : 16) + 40 * h.s);
      for (let i = 0; i < count; i++) {
        const v = h.kick
          ? randTangent(h.n).multiplyScalar(0.8 + Math.random() * 1.6 * h.s).addScaledVector(h.n, 0.6 + Math.random() * 1.8 * h.s)
          : h.n.clone().multiplyScalar((h.cym ? 0.3 : 1.2) + Math.random() * 2.4 * h.s).addScaledVector(randTangent(h.n), 0.5 + Math.random() * (h.cym ? 2.6 : 1.6) * h.s).addScaledVector(h.away, Math.random() * h.s);
        W.spray.add(h.at.clone().addScaledVector(randTangent(h.n), Math.random() * (h.kick ? 0.35 : 0.06)), v, 0.5 + Math.random() * 0.5, c);
      }
      if (!h.cym) W.ripples.add(h.at, h.n, h.kick ? 0.45 : K.pieces[h.pad].userData.r * 0.9, h.kick ? 0.6 : 0.4);
      if (h.kick) { const top = new THREE.Vector3(0, 0.58, -0.42); for (let i = 0; i < 10 * h.s; i++) W.spray.add(top.clone().add(new THREE.Vector3((Math.random() - 0.5) * 0.3, 0, (Math.random() - 0.5) * 0.3)), new THREE.Vector3((Math.random() - 0.5) * 0.8, 0.6 + Math.random() * 1.2 * h.s, (Math.random() - 0.5) * 0.8), 0.5, c); }
      if ((h.pad === 5 || h.pad === 6) && h.vel > 105) W.flash = 1;   // prato forte = relâmpago
    },
    update(L, dt) {
      const u = L.sheet.material.uniforms;
      u.uTime.value = W.t; u.uCenter.value.copy(K.camera.position);
      const f = W.flash > 0 ? W.flash * (0.6 + 0.4 * Math.sin(W.t * 70)) : 0;
      L.bolt.intensity = f * 5; u.uK.value = 1 + f * 2;
      const pl = placeLight();
      u.uTint.value.copy(pl.col).lerp(new THREE.Color(0.75, 0.82, 0.95), 0.5);
      L.fog.color.copy(pl.col).multiplyScalar(THREE.MathUtils.clamp(pl.avg * 1.2, 0.04, 0.35));
      // gotas caindo nas peças (anel na pele e um respinguinho) e no chão em volta (anelzinho)
      if (Math.random() < 0.22) {
        const pad = (Math.random() * 7) | 0, piece = K.pieces[pad];
        if (piece) {
          const nn = padNormal(pad), r = piece.userData.r * Math.sqrt(Math.random()) * 0.9;
          const top = piece.userData.kind === 'drum' ? piece.userData.depth / 2 + 0.004 : 0.012;
          const a = Math.random() * 6.28, p = piece.localToWorld(new THREE.Vector3(Math.cos(a) * r, top, Math.sin(a) * r));
          if (piece.userData.kind === 'drum') W.ripples.add(p, nn, 0.035 + Math.random() * 0.03, 0.35, 0.5);
          for (let k = 0; k < 2; k++) W.spray.add(p, nn.clone().multiplyScalar(0.5 + Math.random() * 0.5).addScaledVector(randTangent(nn), 0.3 + Math.random() * 0.4), 0.18, new THREE.Color(0.45, 0.5, 0.58));
        }
      }
      if (Math.random() < 0.6) {
        const a = Math.random() * 6.28, r = 0.9 + Math.random() * 2.2;
        W.ripples.add(new THREE.Vector3(Math.cos(a) * r, 0.003, Math.sin(a) * r - 0.3), new THREE.Vector3(0, 1, 0), 0.03 + Math.random() * 0.04, 0.3, 0.35);
      }
    },
  },

  /* ---- tempestade: chuva mais grossa e torta de vento, raios sozinhos de tempos em tempos e no prato/bumbo forte ---- */
  storm: {
    build(g, L) {
      const rain = W.layers.rain;
      rain.sheet.geometry.instanceCount = 8500;
      rain.sheet.material.uniforms.uWind.value.set(2.2, 0.8);
      rain.fog.density = 0.028;
      L.next = W.t + 4 + Math.random() * 6;
      L.bg = K.scene.backgroundIntensity;
    },
    dispose(L) { K.scene.backgroundIntensity = L.bg; },
    hit(L, h) { if ((h.cym && h.vel > 90) || (h.kick && h.vel > 118)) W.flash = 1; },
    update(L) {
      if (W.t > L.next) { W.flash = 1; L.next = W.t + 5 + Math.random() * 10; }
      // o relâmpago acende a foto inteira por um instante
      const f = W.flash > 0 ? W.flash * (0.5 + 0.5 * Math.sin(W.t * 55)) : 0;
      K.scene.backgroundIntensity = L.bg * (1 + f * 2.5);
      const w = W.layers.rain.sheet.material.uniforms.uWind.value;
      w.x = 2.6 + Math.sin(W.t * 0.7) * 0.8;   // rajadas
    },
  },

  /* ---- neblina: a foto do fundo some na névoa (domo), a bateria ganha um véu leve e nuvens baixas e
     largas passam devagar em volta; a batida empurra a névoa ---- */
  fog: {
    build(g, L) {
      const pl = placeLight();
      L.col = pl.col.clone().lerp(new THREE.Color(0.78, 0.8, 0.83), 0.6).multiplyScalar(THREE.MathUtils.clamp(0.3 + pl.avg * 0.9, 0.22, 0.9));
      L.fog = new THREE.FogExp2(L.col.clone(), 0.085); W.fogs.push(L.fog);
      L.dome = fogDome(L.col, 0.82); g.add(L.dome);
      L.blur = K.scene.backgroundBlurriness; K.scene.backgroundBlurriness = Math.max(L.blur, 0.06);
      L.puffs = puffPool(80, { tex: smokeTex() }); g.add(L.puffs.mesh);
      for (let i = 0; i < 28; i++) {
        const a = Math.random() * Math.PI * 2, r = 1.8 + Math.random() * 3.5;
        L.puffs.add({ p: new THREE.Vector3(Math.cos(a) * r, 0.15 + Math.random() * 0.5, Math.sin(a) * r - 0.4), size: 2.6 + Math.random() * 2.2, c: L.col, a: 0.16, drag: 0.6, spin: (Math.random() - 0.5) * 0.03, fadeIn: 3, home: true, drift: new THREE.Vector3((Math.random() - 0.5) * 0.05, 0, (Math.random() - 0.5) * 0.05) });
      }
    },
    dispose(L) { K.scene.backgroundBlurriness = L.blur; },
    hit(L, h) {
      const R = h.kick ? 2.6 : 1.3, push = (h.kick ? 1.4 : 0.6) * h.s;
      for (const q of L.puffs.ps) { const d = q.p.clone().sub(h.at); d.y *= 0.4; const len = d.length(); if (len < R && len > 1e-4) q.v.addScaledVector(d.normalize(), push * (1 - len / R)); }
      if (h.kick) for (let i = 0; i < 6; i++) {
        const t = new THREE.Vector3(Math.cos(i / 6 * 6.28), 0.03, Math.sin(i / 6 * 6.28));
        L.puffs.add({ p: h.at, v: t.multiplyScalar(1.6 * h.s), size: 0.5, grow: 1.1, c: L.col, a: 0.22, drag: 1.8, life: 2.4, fadeIn: 0.15 });
      }
    },
    update(L, dt) {
      L.dome.position.copy(K.camera.position);
      L.puffs.update(dt, (q) => { if (q.home) { q.v.addScaledVector(q.drift, dt); if (q.p.y > 0.9) q.v.y -= dt * 0.2; if (q.p.y < 0.1) q.v.y += dt * 0.2; } });
    },
  },

  /* ---- sol: luz quente vindo de onde o sol (ou a janela) está na foto; raios de luz retos e paralelos
     cruzando o ar em volta da bateria (como luz entrando por uma fresta), e só um pouco de poeira fina ---- */
  sun: {
    build(g, L) {
      const d = sunDir();
      L.light = new THREE.DirectionalLight(0xffe4bf, 1.3);
      L.light.position.copy(d).multiplyScalar(6).add(new THREE.Vector3(0, 0.6, -0.3)); L.light.target.position.set(0, 0.6, -0.3);
      L.light.castShadow = true; L.light.shadow.mapSize.set(1024, 1024); L.light.shadow.bias = -0.0004; L.light.shadow.radius = 5;
      Object.assign(L.light.shadow.camera, { left: -2, right: 2, top: 2, bottom: -2, near: 1, far: 14 });
      g.add(L.light); g.add(L.light.target);
      // feixes: todos na direção do sol, espalhados numa faixa ao lado do kit (não em cima do baterista)
      const side = new THREE.Vector3().crossVectors(d, new THREE.Vector3(0, 1, 0)).normalize();
      const up = new THREE.Vector3().crossVectors(side, d).normalize();
      L.shafts = [];
      for (let i = 0; i < 7; i++) {
        const w = 0.06 + Math.random() * 0.22, sh = sunShaft(0xffd9a8, 9, w);
        const c = new THREE.Vector3(0, 1.0, -0.9).addScaledVector(side, (i - 3) * 0.55 + (Math.random() - 0.5) * 0.3).addScaledVector(up, (Math.random() - 0.5) * 0.6);
        sh.position.copy(c); sh.lookAt(c.clone().add(d));
        sh.userData.k = 0.06 + Math.random() * 0.08; sh.userData.ph = Math.random() * 6.28;
        g.add(sh); L.shafts.push(sh);
      }
      L.dust = puffPool(260, { tex: softDotTex(), blending: THREE.AdditiveBlending }); g.add(L.dust.mesh);
      L.col = new THREE.Color(0xffd9a8).multiplyScalar(0.7);
      for (let i = 0; i < 160; i++) L.dust.add({ p: new THREE.Vector3((Math.random() - 0.5) * 4, 0.1 + Math.random() * 2.2, (Math.random() - 0.5) * 4 - 0.4), size: 0.0025 + Math.random() * 0.003, c: L.col, a: 0.15, drag: 1.5, fadeIn: 2, home: true, tw: Math.random() * 6.28 });
      L.glint = 0;
    },
    hit(L, h) {
      const R = h.kick ? 1.4 : 0.6;
      for (const q of L.dust.ps) { const d = q.p.clone().sub(h.at), len = d.length(); if (len < R && len > 1e-4) q.v.addScaledVector(d.normalize(), (h.kick ? 1.0 : 0.6) * h.s * (1 - len / R)); }
      if (h.cym) L.glint = Math.max(L.glint, h.s * 0.7);   // o prato reflete o sol na batida
    },
    update(L, dt) {
      L.glint = Math.max(0, L.glint - dt * 2.5);
      L.light.intensity = 1.3 + 0.5 * L.glint;
      for (const sh of L.shafts) sh.material.uniforms.uK.value = sh.userData.k * (0.75 + 0.25 * Math.sin(W.t * 0.35 + sh.userData.ph)) * (1 + L.glint);
      L.dust.update(dt, (q) => {
        if (!q.home) return;
        q.v.x += Math.sin(W.t * 0.3 + q.tw) * 0.002 * dt * 60; q.v.y += Math.cos(W.t * 0.23 + q.tw * 1.7) * 0.001 * dt * 60; q.v.z += Math.sin(W.t * 0.27 + q.tw * 2.3) * 0.002 * dt * 60;
        q.a = 0.08 + 0.14 * Math.sin(W.t * 0.9 + q.tw) ** 2;
        if (q.p.y < 0.05) q.v.y = Math.abs(q.v.y);
        if (q.p.y > 2.4 || Math.abs(q.p.x) > 2.2 || Math.abs(q.p.z + 0.4) > 2.2) { q.p.set((Math.random() - 0.5) * 4, 0.1 + Math.random() * 2.2, (Math.random() - 0.5) * 4 - 0.4); q.v.set(0, 0, 0); q.age = 0; }
      });
    },
  },

  /* ---- neve: flocos caindo devagar (na placa de vídeo), neve acumulando nas peles; a batida derruba a neve
     da peça num pó branco e o deslocamento de ar empurra os flocos em volta ---- */
  snow: {
    build(g, L) {
      const n = 7000, pos = new Float32Array(n * 3), seed = new Float32Array(n);
      for (let i = 0; i < n; i++) { pos.set([(Math.random() - 0.5) * 14, Math.random() * 7, (Math.random() - 0.5) * 14], i * 3); seed[i] = Math.random(); }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('aSeed', new THREE.BufferAttribute(seed, 1));
      L.shocks = [0, 1, 2, 3].map(() => new THREE.Vector4(0, -99, 0, -99)); L.amps = [0, 0, 0, 0]; L.next = 0;
      L.mat = new THREE.ShaderMaterial({
        uniforms: { uTime: { value: 0 }, uCenter: { value: new THREE.Vector3() }, uScale: { value: 500 }, uMap: { value: softDotTex() }, uShock: { value: L.shocks }, uAmp: { value: L.amps }, uTint: { value: new THREE.Color(1, 1, 1) } },
        vertexShader: `attribute float aSeed; uniform float uTime, uScale; uniform vec3 uCenter; uniform vec4 uShock[4]; uniform float uAmp[4]; varying float vA;
          void main() {
            vec3 p = position;
            float sp = 0.45 + aSeed * 0.55;
            p.y = mod(p.y - uTime * sp, 7.0) - 0.2;
            p.x += sin(uTime * 0.6 + aSeed * 40.0) * 0.22 + (7.0 - p.y) * 0.05;
            p.z += cos(uTime * 0.45 + aSeed * 23.0) * 0.22;
            p.xz = uCenter.xz + mod(p.xz - uCenter.xz + 7.0, 14.0) - 7.0;
            for (int i = 0; i < 4; i++) {
              float age = uTime - uShock[i].w;
              if (age > 0.0 && age < 3.0) {
                vec3 d = p - uShock[i].xyz; float L = length(d) + 0.001;
                p += d / L * uAmp[i] * exp(-age * 1.6) * exp(-L * L * 1.4) * 0.7;
              }
            }
            vec4 mv = viewMatrix * vec4(p, 1.0);
            gl_Position = projectionMatrix * mv;
            gl_PointSize = min(64.0, (0.02 + aSeed * 0.026) * uScale / max(0.2, -mv.z));
            vA = smoothstep(-0.2, 0.2, p.y) * (1.0 - smoothstep(5.0, 13.0, -mv.z)) * smoothstep(0.15, 0.5, -mv.z);
          }`,
        fragmentShader: `uniform sampler2D uMap; uniform vec3 uTint; varying float vA; void main() { float a = texture2D(uMap, gl_PointCoord).a * vA; if (a < 0.01) discard; gl_FragColor = vec4(uTint, a * 0.9); }`,
        transparent: true, depthWrite: false,
      });
      L.flakes = new THREE.Points(geo, L.mat); L.flakes.frustumCulled = false; g.add(L.flakes);
      L.fog = new THREE.FogExp2(0xc9d2dc, 0.05); W.fogs.push(L.fog);
      // neve em cima das peles (aparece aos poucos)
      const capTex = canvasTex(128, 128, (c) => {
        for (let k = 0; k < 500; k++) { const x = Math.random() * 128, y = Math.random() * 128; if (Math.hypot(x - 64, y - 64) > 62) continue; c.fillStyle = `rgba(255,255,255,${0.15 + Math.random() * 0.35})`; c.beginPath(); c.arc(x, y, 2 + Math.random() * 7, 0, 7); c.fill(); }
      });
      L.caps = [];
      for (const pad of [0, 1, 2, 3]) {
        const piece = K.pieces[pad]; if (!piece) continue;
        const u = piece.userData;
        const cap = new THREE.Mesh(new THREE.CircleGeometry(u.r * 0.96, 40), new THREE.MeshStandardMaterial({ color: 0xffffff, map: capTex, transparent: true, opacity: 0, roughness: 1, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -3 }));
        cap.rotation.x = -Math.PI / 2; cap.position.y = u.depth / 2 + 0.006; piece.add(cap);
        L.caps.push({ pad, cap, amt: 0.15 + Math.random() * 0.2 });
      }
      L.powder = puffPool(260, { tex: softDotTex() }); g.add(L.powder.mesh);
    },
    dispose(L) { for (const c of L.caps) { c.cap.parent.remove(c.cap); c.cap.geometry.dispose(); } },
    hit(L, h) {
      const k = L.next++ % 4;
      L.shocks[k].set(h.at.x, h.at.y, h.at.z, W.t); L.amps[k] = (h.kick ? 1.4 : 0.8) * h.s;
      const cap = L.caps.find((c) => c.pad === h.pad);
      const amt = cap ? cap.amt : (h.kick ? 0.6 : 0.3);
      if (cap) cap.amt *= 0.15;
      const white = new THREE.Color(0.95, 0.97, 1);
      for (let i = 0; i < 20 + 90 * amt * h.s; i++) {
        L.powder.add({ p: h.at.clone().addScaledVector(randTangent(h.n), Math.random() * 0.1), v: h.n.clone().multiplyScalar(0.4 + Math.random() * 1.3 * h.s).addScaledVector(randTangent(h.n), Math.random() * 1.2 * h.s).addScaledVector(h.away, Math.random() * 0.6), size: 0.012 + Math.random() * 0.03, grow: 0.08, c: white, a: 0.8, drag: 2.4, g: 1.2, life: 1.2 + Math.random(), fadeIn: 0.02 });
      }
    },
    update(L, dt) {
      L.mat.uniforms.uTime.value = W.t; L.mat.uniforms.uCenter.value.copy(K.camera.position);
      L.mat.uniforms.uScale.value = K.renderer.domElement.height / (2 * Math.tan(THREE.MathUtils.degToRad(K.camera.fov) / 2));
      const pl = placeLight();
      L.mat.uniforms.uTint.value.copy(pl.col).lerp(new THREE.Color(1, 1, 1), 0.7).multiplyScalar(THREE.MathUtils.clamp(1.15 - pl.avg * 0.45, 0.62, 1.05));
      L.fog.color.copy(L.mat.uniforms.uTint.value).multiplyScalar(0.7);
      for (const c of L.caps) { c.amt = Math.min(1, c.amt + dt / 45); c.cap.material.opacity = c.amt * 0.95; }
      L.powder.update(dt);
    },
  },

  /* ---- vaga-lumes: luzinhas piscando em volta; cada batida manda uma onda de piscadas saindo da peça ---- */
  fireflies: {
    build(g, L) {
      L.pool = puffPool(160, { tex: softDotTex(), blending: THREE.AdditiveBlending }); g.add(L.pool.mesh);
      L.col = new THREE.Color(0.75, 1.0, 0.3);
      for (let i = 0; i < 140; i++) {
        const a = Math.random() * Math.PI * 2, r = 1.2 + Math.random() * 5;
        const home = new THREE.Vector3(Math.cos(a) * r, 0.2 + Math.random() * 2, Math.sin(a) * r - 0.4);
        L.pool.add({ p: home, home, size: 0.045 + Math.random() * 0.03, c: L.col.clone(), a: 0, drag: 1.2, fadeIn: 0.01, tw: Math.random() * 6.28, flashAt: -9 });
      }
    },
    hit(L, h) {
      for (const q of L.pool.ps) {
        const d = q.p.distanceTo(h.at);
        q.flashAt = Math.max(q.flashAt, W.t + d / 3.2);     // a onda anda 3,2 m/s
        if (h.kick && d < 2) q.v.addScaledVector(q.p.clone().sub(h.at).normalize(), 1.2 * h.s * (1 - d / 2));
      }
    },
    update(L, dt) {
      L.pool.update(dt, (q) => {
        // passeia em volta de casa
        q.v.x += (Math.sin(W.t * 0.5 + q.tw * 3) * 0.25 + (q.home.x - q.p.x) * 0.15) * dt;
        q.v.y += (Math.cos(W.t * 0.4 + q.tw * 5) * 0.15 + (q.home.y - q.p.y) * 0.2) * dt;
        q.v.z += (Math.sin(W.t * 0.45 + q.tw * 7) * 0.25 + (q.home.z - q.p.z) * 0.15) * dt;
        const blink = Math.max(0, Math.sin(W.t * (0.6 + (q.tw % 1) * 0.5) + q.tw * 10)) ** 6;
        const wave = W.t > q.flashAt && W.t < q.flashAt + 0.5 ? Math.sin((W.t - q.flashAt) / 0.5 * Math.PI) : 0;
        q.a = Math.min(1.6, blink * 0.9 + wave * 1.6);
      });
    },
  },

  /* ---- luzes de show: cabeças móveis numa treliça e dois refletores no chão, com feixes; o bumbo pisca,
     a caixa troca a cor, o tom chama os feixes para ele e o prato dá um estouro branco ---- */
  lights: {
    build(g, L) {
      L.cols = [0xff2d6f, 0x2dd4ff, 0xffb020, 0x8a5cff, 0x30ff9a].map((c) => new THREE.Color(c));
      const trussMat = flat(0x1a1b1f, 0.4, { metalness: 0.8 });
      boxTruss(g, new THREE.Vector3(-2.7, 3.0, -1.7), new THREE.Vector3(2.7, 3.0, -1.7), 0.26, trussMat);
      L.heads = [-2.0, -0.7, 0.7, 2.0].map((x, k) => {
        const m = movingHead(g, new THREE.Vector3(x, 2.86, -1.7), L.cols[k % L.cols.length].getHex(), 6.5, 0.1);
        m.k = k; m.cur = new THREE.Vector3(x * 0.6, 0, -0.5); m.col = L.cols[k % L.cols.length].clone();
        return m;
      });
      // refletores de chão (PAR) na frente, jogando luz pra cima cruzando a bateria
      L.pars = [-1, 1].map((sx, k) => {
        const grp = new THREE.Group(); grp.position.set(sx * 1.7, 0.08, -1.5); g.add(grp);
        const can = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.11, 0.2, 20), flat(0x111114, 0.5, { metalness: 0.5 })); can.rotation.x = Math.PI / 2; grp.add(can);
        const lens = new THREE.Mesh(new THREE.CircleGeometry(0.08, 20), new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: false })); lens.position.z = 0.101; grp.add(lens);
        const beam = volumeBeam(0xffffff, 5, 0.14); beam.position.z = 0.1; grp.add(beam);
        grp.lookAt(-sx * 0.6, 3.2, 0.6);
        return { grp, lens, beam, k };
      });
      // luz de verdade na bateria acompanhando as cores
      L.spots = [-1, 1].map((sx) => { const sp = new THREE.SpotLight(0xffffff, 0, 8, 0.5, 0.6, 1.2); sp.position.set(sx * 1.4, 2.9, -1.6); sp.target.position.set(0, 0.6, -0.3); g.add(sp); g.add(sp.target); return sp; });
      L.flash = 0; L.strobe = 0; L.colorStep = 0; L.focus = null; L.focusUntil = 0;
    },
    hit(L, h) {
      if (h.kick) L.flash = Math.max(L.flash, 0.5 + 0.5 * h.s);
      if (h.pad === 0) L.colorStep++;                                          // caixa: troca as cores
      if (h.pad === 1 || h.pad === 2 || h.pad === 3) { L.focus = h.at.clone(); L.focusUntil = W.t + 0.45; L.flash = Math.max(L.flash, 0.4 * h.s); }   // tom: feixes vão nele
      if (h.pad === 5) { L.strobe = 1; L.colorStep += 2; }                     // crash: estouro branco
      if (h.pad === 6) L.flash = Math.max(L.flash, 0.25);
    },
    update(L, dt) {
      const e = K.energy;
      L.flash = Math.max(0, L.flash - dt * 4); L.strobe = Math.max(0, L.strobe - dt * 2.2);
      const speed = 0.25 + e * 0.9;
      L.phase = (L.phase || 0) + dt * speed;
      const strobeOn = L.strobe > 0 && Math.sin(W.t * 60) > 0;
      L.heads.forEach((m, k) => {
        // varredura em oito no chão na frente e em volta da bateria; num tom, todos apontam para ele
        const ph = L.phase + k * 1.6;
        const want = W.t < L.focusUntil && L.focus ? L.focus : new THREE.Vector3(Math.sin(ph) * 2.6, 0, -1.2 + Math.sin(ph * 2) * 1.6);
        m.cur.lerp(want, Math.min(1, dt * (W.t < L.focusUntil ? 12 : 2.5)));
        m.yoke.lookAt(m.cur.x, m.yoke.getWorldPosition(new THREE.Vector3()).y, m.cur.z);
        m.head.lookAt(m.cur);
        const target = L.cols[(k + L.colorStep) % L.cols.length];
        m.col.lerp(strobeOn ? new THREE.Color(1, 1, 1) : target, Math.min(1, dt * 8));
        m.beam.material.uniforms.uColor.value.copy(m.col);
        m.beam.material.uniforms.uK.value = (0.35 + 0.5 * e + 1.2 * L.flash + (strobeOn ? 2 : 0));
        m.lens.material.color.copy(m.col).multiplyScalar(4 + 8 * L.flash + (strobeOn ? 10 : 0));
      });
      L.pars.forEach((p) => {
        const c = L.cols[(p.k * 2 + L.colorStep + 1) % L.cols.length];
        p.beam.material.uniforms.uColor.value.copy(strobeOn ? new THREE.Color(1, 1, 1) : c);
        p.beam.material.uniforms.uK.value = 0.3 + 0.4 * e + 0.9 * L.flash + (strobeOn ? 1.5 : 0);
        p.lens.material.color.copy(c).multiplyScalar(5 + 6 * L.flash);
      });
      L.spots.forEach((sp, k) => {
        sp.color.copy(strobeOn ? new THREE.Color(1, 1, 1) : L.cols[(k * 2 + L.colorStep) % L.cols.length]);
        sp.intensity = 2.2 + 3 * e + 8 * L.flash + (strobeOn ? 12 : 0);
      });
      beamUniformsTime.value = W.t;
    },
  },

  /* ---- fumaça de máquina no ar, fraquinha, pra os feixes aparecerem ---- */
  haze: {
    build(g, L) {
      L.puffs = puffPool(40, { tex: smokeTex(), blending: THREE.AdditiveBlending }); g.add(L.puffs.mesh);
      const c = new THREE.Color(0.16, 0.15, 0.2);
      for (let i = 0; i < 26; i++) L.puffs.add({ p: new THREE.Vector3((Math.random() - 0.5) * 7, 0.6 + Math.random() * 2.4, -0.5 - Math.random() * 4), size: 2 + Math.random() * 2, c, a: 0.5, drag: 0.5, fadeIn: 3, spin: (Math.random() - 0.5) * 0.05, home: true, drift: new THREE.Vector3((Math.random() - 0.5) * 0.04, 0, (Math.random() - 0.5) * 0.03) });
    },
    update(L, dt) { L.puffs.update(dt, (q) => { q.v.addScaledVector(q.drift, dt); }); },
  },

  /* ---- gelo seco: nuvem baixa e branca rolando no chão em volta da bateria; o bumbo abre uma onda ---- */
  groundfog: {
    build(g, L) {
      const pl = placeLight();
      L.col = pl.col.clone().lerp(new THREE.Color(1, 1, 1), 0.75).multiplyScalar(THREE.MathUtils.clamp(0.45 + pl.avg * 0.8, 0.45, 0.95));
      L.puffs = puffPool(220, { tex: smokeTex() }); g.add(L.puffs.mesh);
      L.spawn = () => {
        const a = Math.random() * Math.PI * 2, r = 0.5 + Math.random() * 1.4;
        L.puffs.add({ p: new THREE.Vector3(Math.cos(a) * r, 0.03 + Math.random() * 0.08, Math.sin(a) * r - 0.3), v: new THREE.Vector3(Math.cos(a), 0, Math.sin(a)).multiplyScalar(0.12 + Math.random() * 0.15), size: 0.45 + Math.random() * 0.4, grow: 0.18, c: L.col, a: 0.32, drag: 0.15, spin: (Math.random() - 0.5) * 0.15, life: 9 + Math.random() * 5, fadeIn: 1.5, low: true });
      };
      for (let i = 0; i < 120; i++) { L.spawn(); const q = L.puffs.ps[L.puffs.ps.length - 1]; q.age = Math.random() * 8; q.p.addScaledVector(q.v, q.age * 2); q.size += q.age * 0.25; }
      L.acc = 0;
    },
    hit(L, h) {
      const R = h.kick ? 3 : 0.9, push = (h.kick ? 1.6 : 0.7) * h.s;
      for (const q of L.puffs.ps) { const d = q.p.clone().sub(h.kick ? new THREE.Vector3(0, 0, -0.6) : h.at); d.y = 0; const len = d.length(); if (len < R && len > 1e-3) { q.v.addScaledVector(d.normalize(), push * (1 - len / R)); q.v.y += (h.kick ? 0.25 : 0.1) * h.s * (1 - len / R); } }
    },
    update(L, dt) {
      L.acc += dt * 11;
      while (L.acc > 1) { L.acc--; L.spawn(); }
      L.puffs.update(dt, (q) => { if (q.p.y > 0.22) q.v.y -= dt * 0.9; if (q.p.y < 0.04) q.v.y = Math.abs(q.v.y) * 0.3; });
    },
  },

  /* ---- confete: dois canhões na frente estouram no crash; os papeizinhos giram e caem devagar ---- */
  confetti: {
    build(g, L) {
      const n = 900;
      L.mesh = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.028, 0.016), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.5, metalness: 0.3, emissive: 0x222222 }), n);
      L.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage); L.mesh.frustumCulled = false; L.mesh.count = 0; g.add(L.mesh);
      const pal = [0xff3d7a, 0xffd23f, 0x3dd6ff, 0x7dff5a, 0xb05cff, 0xffffff].map((c) => new THREE.Color(c));
      for (let i = 0; i < n; i++) L.mesh.setColorAt(i, pal[i % pal.length]);
      L.ps = []; L.n = n; L.dummy = new THREE.Object3D();
      L.cannons = [-1, 1].map((sx) => { const c = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 0.4, 16), flat(0x202024, 0.4, { metalness: 0.6 })); c.position.set(sx * 1.75, 0.2, -1.3); c.rotation.set(-0.35, 0, sx * 0.25); g.add(c); return c; });
    },
    hit(L, h) {
      if (h.pad !== 5 && !(h.kick && h.vel > 122)) return;
      const per = h.pad === 5 ? 110 : 35;
      for (const c of L.cannons) {
        const up = new THREE.Vector3(0, 1, 0).applyQuaternion(c.quaternion);
        for (let i = 0; i < per; i++) {
          if (L.ps.length >= L.n) L.ps.shift();
          const v = up.clone().multiplyScalar(4 + Math.random() * 3.5 * h.s).add(new THREE.Vector3((Math.random() - 0.5) * 1.6, (Math.random() - 0.5) * 1.2, (Math.random() - 0.5) * 1.6));
          L.ps.push({ p: c.position.clone().addScaledVector(up, 0.2), v, r: new THREE.Euler(Math.random() * 6, Math.random() * 6, Math.random() * 6), w: new THREE.Vector3(Math.random() * 14 - 7, Math.random() * 14 - 7, Math.random() * 14 - 7), ph: Math.random() * 6.28, life: 9 + Math.random() * 4, i: 0 });
        }
      }
    },
    update(L, dt) {
      const d = L.dummy;
      for (let k = L.ps.length - 1; k >= 0; k--) {
        const q = L.ps[k];
        q.life -= dt;
        if (q.life <= 0) { L.ps.splice(k, 1); continue; }
        if (q.p.y > 0.004) {
          q.v.y -= 9.8 * dt; q.v.multiplyScalar(1 - Math.min(0.9, 3.2 * dt));                     // papel: o ar segura muito
          if (q.v.y < -0.55) q.v.y = -0.55;
          q.v.x += Math.sin(W.t * 3 + q.ph) * 0.9 * dt; q.v.z += Math.cos(W.t * 2.4 + q.ph) * 0.9 * dt;
          q.p.addScaledVector(q.v, dt);
          q.r.x += q.w.x * dt; q.r.y += q.w.y * dt; q.r.z += q.w.z * dt;
        } else { q.p.y = 0.004; q.r.x = -Math.PI / 2; q.r.y = 0; }                                // deitado no chão
      }
      L.ps.forEach((q, i) => { d.position.copy(q.p); d.rotation.copy(q.r); d.scale.setScalar(Math.min(1, q.life)); d.updateMatrix(); L.mesh.setMatrixAt(i, d.matrix); });
      L.mesh.count = L.ps.length;
      L.mesh.instanceMatrix.needsUpdate = true;
    },
  },
};

const W = { want: 'off', mode: 'off', group: null, t: 0, flash: 0, layers: {}, fogs: [] };

function buildWeather(mode) {
  // desmonta o anterior
  for (const [name, L] of Object.entries(W.layers)) if (LAYERS[name].dispose) LAYERS[name].dispose(L);
  if (W.group) { K.scene.remove(W.group); W.group.traverse((o) => { if (o.geometry) o.geometry.dispose(); }); }
  if (W.fogs.includes(K.scene.fog)) K.scene.fog = W.prevFog || null;
  W.group = null; W.layers = {}; W.fogs = []; W.mode = mode; W.flash = 0;
  if (!FX[mode] || mode === 'off' || !K.scene) { W.mode = 'off'; return; }
  const g = new THREE.Group();
  W.group = g;
  W.ripples = ripplePool(); W.spray = sprayPool();
  g.add(W.spray.mesh); W.ripples.meshes.forEach((m) => g.add(m));
  for (const name of FX[mode].layers) { const L = {}; W.layers[name] = L; LAYERS[name].build(g, L); }
  K.scene.add(g);
}

// escolhe o clima que vale no cenário atual (o que o usuário quer, se o lugar tiver) e avisa o painel
function applyWeather() {
  const list = sceneFx(K.sceneName);
  const mode = list.includes(W.want) ? W.want : 'off';
  buildWeather(mode);
  window.dispatchEvent(new CustomEvent('kit3d-weathers', { detail: { list: list.map((id) => ({ id, name: FX[id].name })), active: mode, want: W.want, scene: K.sceneName } }));
}

// o que cada batida faz no clima
function weatherHit(pad, vel) {
  if (!W.group || !K.pieces[pad]) return;
  const kick = pad === 7;
  const h = {
    pad, vel, kick, s: 0.35 + 0.65 * vel / 127,
    cym: K.pieces[pad].userData.kind !== 'drum',
    at: kick ? new THREE.Vector3(0, 0.02, -0.72) : strikePoint(pad),
    n: kick ? new THREE.Vector3(0, 1, 0) : padNormal(pad),
    away: new THREE.Vector3(0, 0.15, -0.7),   // o que voa foge da baqueta (que vem do baterista)
  };
  for (const [name, L] of Object.entries(W.layers)) if (LAYERS[name].hit) LAYERS[name].hit(L, h);
}

function animWeather(dt) {
  K.energy = Math.max(0, K.energy - dt * 0.12);
  if (!W.group) return;
  W.t += dt;
  beamUniformsTime.value = W.t;   // ruído da neblina, dos raios de sol e dos feixes de show
  W.flash = Math.max(0, W.flash - dt * 2.2);
  // a névoa do clima vale por cima da do cenário (a do cenário volta depois)
  const fog = W.fogs[W.fogs.length - 1];
  if (fog && K.scene.fog !== fog) { if (!W.fogs.includes(K.scene.fog)) W.prevFog = K.scene.fog; K.scene.fog = fog; }
  W.spray.update(dt); W.ripples.update(dt);
  for (const [name, L] of Object.entries(W.layers)) LAYERS[name].update(L, dt);
}

/* ---------- pontos de batida ---------- */
function strikePoint(pad) {
  const p = K.pieces[pad];
  const u = p.userData;
  p.updateMatrixWorld();
  if (u.kind === 'drum') return p.localToWorld(new THREE.Vector3(0, u.depth / 2 + 0.004, u.r * 0.28));
  if (u.kind === 'hat') return p.localToWorld(new THREE.Vector3(0.02, 0.03, u.r * 0.8));
  if (pad === 6) return p.localToWorld(new THREE.Vector3(-0.04, 0.015, u.r * 0.55));
  return p.localToWorld(new THREE.Vector3(0.03, 0.01, u.r * 0.88));
}

// onde a mão fica para a ponta da baqueta (a 0,29 m do punho) cair no ponto de batida
function handFor(target, side) {
  const back = new THREE.Vector3(side * 0.08, 0.5, 1).normalize();
  return target.clone().addScaledVector(back, 0.29);
}

function poseStick(s) {
  s.pivot.position.copy(s.hand);
  s.pivot.lookAt(s.target);
  s.pivot.rotateX(-s.pitch);
}

/* ---------- animação ---------- */
function easeOut(t) { return 1 - (1 - t) ** 3; }

function tick(now) {
  K.raf = requestAnimationFrame(tick);
  if (!K.visible || K.paused) { K.lastT = 0; return; }
  // qualidade automática: a cada ~60 quadros olha a mediana do tempo entre eles (um tranco solto não conta);
  // acima de 26 ms (menos de 38 quadros por segundo) desce um degrau. Aba escondida não mede.
  const iv = K.lastT ? now - K.lastT : 0;
  K.lastT = now;
  if (iv > 0 && iv < 250 && K.lite !== 2 && !document.hidden && now > (K.qWait || 0)) {
    const a = K.ivs || (K.ivs = []);
    a.push(iv);
    if (a.length >= 60) {
      const med = a.slice().sort((x, y) => x - y)[a.length >> 1];
      K.ivs = [];
      K.ftAvg = med;
      // no automático só tira os efeitos caros e o supersampling: abaixo da resolução da tela fica feio
      if (med > 28 && (K.auto || 0) < 3) {
        K.auto = (K.auto || 0) + 1;
        applyQ();
        window.dispatchEvent(new CustomEvent('kit3d-quality', { detail: { level: qLevel(), soft: !!K.soft } }));
      }
    }
  } else if (iv >= 250 || document.hidden) K.ivs = [];
  // de fundo (desfocada atrás da pista): 30 quadros por segundo bastam e sobram para a pista
  if (K.lite === 2 && now - (K.lastDraw || 0) < 31) return;
  K.lastDraw = now;
  const dt = Math.min(0.05, (now - (K.last || now)) / 1000);
  K.last = now;

  // câmera (transição suave entre banco e frente)
  if (K.camT < 1) {
    K.camT = Math.min(1, K.camT + dt * 1.6);
    const e = easeOut(K.camT);
    K.camera.position.lerpVectors(K.camFrom.pos, K.camTo.pos, e);
    K.look.lerpVectors(K.camFrom.look, K.camTo.look, e);
    K.baseFov = K.camFrom.fov + (K.camTo.fov - K.camFrom.fov) * e;
    K.camera.fov = camFov();
    K.camera.updateProjectionMatrix();
    K.camera.lookAt(K.look);
    if (K.controls) K.controls.target.copy(K.look);
  } else if (K.controls) {
    K.controls.update();
    // a câmera não atravessa o chão nem desce do palco para o meio do público (cenário Show)
    const p = K.camera.position, b = K.camBounds;
    if (p.y < (b ? b.minY : 0.12)) p.y = b ? b.minY : 0.12;
    if (b && p.z < b.minZ) p.z = b.minZ;
    if (b && Math.abs(p.x) > b.maxX) p.x = Math.sign(p.x) * b.maxX;
  }

  // baquetas
  for (const s of K.sticks) {
    const st = s.strike;
    if (st) {
      const t = (now - st.t0) / 1000;
      if (t < 0.06) {               // desce até o pad
        const e = t / 0.06;
        s.hand.lerpVectors(st.handFrom, st.hand, easeOut(e));
        s.target.lerpVectors(st.targetFrom, st.target, easeOut(e));
        s.pitch = st.pitchFrom + (0 - st.pitchFrom) * e * e;
      } else if (t < 0.26) {        // rebote
        s.hand.copy(st.hand); s.target.copy(st.target);
        s.pitch = st.up * easeOut((t - 0.06) / 0.2);
      } else if (t < 0.9) {
        s.pitch = st.up;
      } else {                      // volta devagar para o descanso
        const e = Math.min(1, (t - 0.9) / 0.5);
        s.hand.lerpVectors(st.hand, s.rest.hand, easeOut(e));
        s.target.lerpVectors(st.target, s.rest.target, easeOut(e));
        s.pitch = st.up + (s.rest.pitch - st.up) * e;
        if (e >= 1) s.strike = null;
      }
    }
    poseStick(s);
  }

  // peças vibrando
  K.anims = K.anims.filter((a) => {
    const t = (now - a.t0) / 1000;
    if (t > a.dur) { a.end && a.end(); return false; }
    a.step(t);
    return true;
  });

  // pedal do chimbal
  const hh = K.pieces[4];
  if (hh) {
    const want = K.hhClosed ? 0.012 : 0.05;
    const top = hh.userData.top;
    top.position.y += (want - top.position.y) * Math.min(1, dt * 22);
    K.hhPlate.rotation.x += ((K.hhClosed ? 0.08 : 0.22) - K.hhPlate.rotation.x) * Math.min(1, dt * 22);
  }
  animWeather(dt);
  K.composer.render();
  // logo depois de desenhar a imagem ainda está no canvas: dá para ler as cores do cenário
  if (K.palReq && now > K.palReq) { K.palReq = 0; try { computePalette(); } catch (e) { /* sem leitura */ } }
}

function animatePiece(pad, vel) {
  const p = K.pieces[pad];
  if (!p) return;
  const u = p.userData;
  const s = vel / 127;
  if (u.kind === 'drum') {
    const hm = u.headMat;
    const baseRot = p.userData.baseRot || (p.userData.baseRot = p.rotation.clone());
    K.anims.push({ t0: performance.now(), dur: 0.3, step: (t) => {
      const e = Math.exp(-t * 14);
      hm.emissiveIntensity = 0.18 * s * e;
      u.head.position.y = u.depth / 2 + 0.002 - 0.004 * s * e * Math.cos(t * 90);
      if (pad !== 7) p.rotation.x = baseRot.x + 0.012 * s * e * Math.sin(t * 60);
    }, end: () => { hm.emissiveIntensity = 0; u.head.position.y = u.depth / 2 + 0.002; if (pad !== 7) p.rotation.x = baseRot.x; } });
  } else {
    const body = u.kind === 'hat' ? u.top : p;
    const baseRot = body.userData.baseRot2 || (body.userData.baseRot2 = body.rotation.clone());
    const amp = (u.kind === 'hat' ? 0.025 : 0.09) * (0.35 + s);
    K.anims.push({ t0: performance.now(), dur: 1.6, step: (t) => {
      const e = Math.exp(-t * (u.kind === 'hat' ? 6 : 2.4));
      body.rotation.x = baseRot.x + amp * e * Math.sin(t * 2 * Math.PI * 3.2);
      body.rotation.z = baseRot.z + amp * 0.5 * e * Math.sin(t * 2 * Math.PI * 2.1 + 1);
    }, end: () => { body.rotation.copy(baseRot); } });
  }
}

function kickPedal(vel) {
  const s = vel / 127;
  K.anims.push({ t0: performance.now(), dur: 0.32, step: (t) => {
    const hitAt = 0.05;
    K.beater.rotation.x = t < hitAt ? 0.55 - (0.55 + 0.32) * (t / hitAt) : -0.32 + (0.55 + 0.32) * easeOut((t - hitAt) / 0.27);
  }, end: () => { K.beater.rotation.x = 0.55; } });
  animatePiece(7, Math.max(60, vel * s + 40));
}

function swing(pad, vel) {
  const target = strikePoint(pad);
  const now = performance.now();
  let side = RIGHT_HAND.has(pad) ? 1 : -1;
  if (pad === 0 || pad === 1) side = -1;
  const s = K.sticks.find((x) => x.side === side);
  const other = K.sticks.find((x) => x.side !== side);
  // mão ocupada (rufo rápido): a outra baqueta bate
  const use = now - s.lastHit < 90 && now - other.lastHit > 90 ? other : s;
  use.lastHit = now;
  const hand = handFor(target, use.side);
  const up = 0.25 + 0.55 * (vel / 127);
  use.strike = { t0: now, handFrom: use.hand.clone(), targetFrom: use.target.clone(), pitchFrom: Math.max(use.pitch, up * 0.9), hand, target, up };
}

/* ---------- API para o painel ---------- */
// Quantos pixels o 3D desenha. No PC: até 2,5x a tela (supersampling, peças finas sem serrilhado).
// No celular a tela cheia passava de 2 milhões de pixels com MSAA, brilho e sombras e o quadro caía:
// lá o limite é o total de pixels (a vista pequena continua nítida, a tela cheia desce a proporção).
const MOBILE = !!window.BADRUMS_APP || /iPhone|iPad|Android/i.test(navigator.userAgent) ||
  (navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent));
const PIXEL_BUDGET = MOBILE ? 0.9e6 : Infinity;
// qualidade da bateria 3D. 0: cheia (supersampling até 2,5x, sombra de ambiente, brilho); 1: supersampling 1,5x;
// 2: resolução da tela; 3: resolução da tela sem sombra de ambiente; 4: meia resolução (só o fundo desfocado do curso).
// Vale o maior entre o pedido do painel (lite: 1 treinando, 2 fundo do curso) e o automático (desce um degrau
// quando os quadros demoram, no máximo até o 3: abaixo da resolução da tela fica feio)
function qLevel() { return Math.max(K.auto || 0, K.lite === 1 ? 1 : K.lite === 2 ? 4 : 0); }
function applyQ() {
  if (!K.renderer) return;
  const q = qLevel();
  if (K.gtao) K.gtao.enabled = !!K.real && q <= 2;
  if (K.bloom) K.bloom.enabled = q < 4;
  K.qWait = performance.now() + 2500;   // trocar de tamanho dá um tranco: não conta como lentidão
  resize();
}
function resize() {
  if (!K.el) return;
  const w = K.el.clientWidth, h = K.el.clientHeight;
  if (!w || !h) return;
  const want = Math.min(MOBILE ? 2 : 2.5, (window.devicePixelRatio || 1) * 2);
  // leve: com a pista rodando a bateria não pode roubar quadros dela (1 = sem supersampling; 2 = fundo desfocado)
  const q = qLevel();
  const full = Math.max(1, Math.min(want, Math.sqrt(PIXEL_BUDGET / (w * h))));
  const ratio = q >= 4 ? 0.5 : q >= 2 ? Math.min(1, window.devicePixelRatio || 1) : q === 1 ? Math.min(full, 1.5) : full;
  if (K.renderer.getPixelRatio() !== ratio) {
    K.renderer.setPixelRatio(ratio);
    if (K.composer) K.composer.setPixelRatio(ratio);
  }
  K.renderer.setSize(w, h, false);
  if (K.composer) K.composer.setSize(w, h);
  K.camera.aspect = w / h;
  K.camera.fov = camFov();
  K.camera.updateProjectionMatrix();
}
// campo de visão: em telas estreitas (celular/tablet em pé) abre o ângulo para a bateria inteira caber na largura
function camFov() {
  const f = K.baseFov / (K.zoom || 1), a = K.camera.aspect, A0 = 1.5;
  if (!(a > 0) || a >= A0) return f;
  const t = Math.tan(THREE.MathUtils.degToRad(f / 2)) * A0 / a;
  return Math.min(105, THREE.MathUtils.radToDeg(2 * Math.atan(t)));
}

const api = {
  ready: true,
  mount(el, opts = {}) {
    if (K.renderer) {
      if (K.el !== el) { el.appendChild(K.renderer.domElement); K.el = el; }
      resize();
      return;
    }
    materials();
    K.el = el;
    K.onPick = opts.onPick || null;
    K.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    // desenha no dobro da resolução e reduz para a tela (supersampling): peças finas e cromadas sem serrilhado
    K.renderer.setPixelRatio(Math.min(2.5, (window.devicePixelRatio || 1) * 2));
    K.renderer.outputColorSpace = THREE.SRGBColorSpace;
    K.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    K.renderer.toneMappingExposure = 1.12;
    K.renderer.shadowMap.enabled = true;
    K.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    K.renderer.domElement.style.cssText = 'width:100%;height:100%;display:block;cursor:grab;touch-action:none';
    el.appendChild(K.renderer.domElement);
    K.scene = new THREE.Scene();
    const c = CAMS[K.camName];
    K.camera = new THREE.PerspectiveCamera(c.fov, 16 / 9, 0.05, 200);
    K.camera.position.copy(c.pos);
    K.look = c.look.clone();
    K.camera.lookAt(K.look);
    K.baseFov = c.fov;
    // câmera na mão do usuário: arrastar gira em volta da bateria, rodinha aproxima, botão direito move
    K.controls = new OrbitControls(K.camera, K.renderer.domElement);
    Object.assign(K.controls, { enableDamping: true, dampingFactor: 0.09, rotateSpeed: 0.55, zoomSpeed: 0.7, panSpeed: 0.6,
      minDistance: 0.45, maxDistance: 6, maxPolarAngle: Math.PI * 0.56 });
    K.controls.target.copy(K.look);
    K.controls.addEventListener('start', () => { K.camT = 1; });
    K.controls.addEventListener('end', () => {
      K.look.copy(K.controls.target);
      window.dispatchEvent(new CustomEvent('kit3d-cam', { detail: { pos: K.camera.position.toArray(), target: K.controls.target.toArray() } }));
    });
    build();
    // alvo com MSAA (4 amostras): sem isso a pós-produção perde o antialiasing e as bordas serrilham
    const rt = new THREE.WebGLRenderTarget(1024, 576, { samples: 4, type: THREE.HalfFloatType });
    K.composer = new EffectComposer(K.renderer, rt);
    K.composer.addPass(new RenderPass(K.scene, K.camera));
    RectAreaLightUniformsLib.init();
    K.gtao = new GTAOPass(K.scene, K.camera, 1024, 576);
    K.gtao.updateGtaoMaterial({ radius: 0.25, distanceExponent: 1, thickness: 1, scale: 1.2, samples: 16 });
    K.gtao.blendIntensity = 0.9;
    K.gtao.enabled = false;
    // a sombra ambiente desenha a geometria crua de tudo; o clima (feixes, fumaça, chuva) não pode entrar nela
    if (K.gtao.overrideVisibility) {
      const hide = K.gtao.overrideVisibility.bind(K.gtao);
      K.gtao.overrideVisibility = () => { hide(); if (W.group) W.group.visible = false; };
    }
    K.composer.addPass(K.gtao);
    K.bloom = new UnrealBloomPass(new THREE.Vector2(1024, 576), 0.3, 0.45, 0.96);
    K.composer.addPass(K.bloom);
    K.composer.addPass(new OutputPass());
    W.want = opts.weather || 'off';
    setScene(opts.scene || 'tv');
    applyLook(opts.look || {});
    for (const s of K.sticks) poseStick(s);
    new ResizeObserver(resize).observe(el);
    new IntersectionObserver((e) => { K.visible = e[0].isIntersecting; }).observe(el);
    const ray = new THREE.Raycaster();
    let down = null;
    K.renderer.domElement.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
    K.renderer.domElement.addEventListener('click', (e) => {
      if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
      const r = K.renderer.domElement.getBoundingClientRect();
      ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), K.camera);
      const hit = ray.intersectObjects(Object.values(K.pieces), true).find((h) => h.object.userData.pad !== undefined);
      if (hit && K.onPick) K.onPick(hit.object.userData.pad);
    });
    // navegador sem placa de vídeo (desenho por software): começa no mais leve e avisa o painel
    try {
      const gl = K.renderer.getContext(), ext = gl.getExtension('WEBGL_debug_renderer_info');
      K.gpu = ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : '';
      K.soft = /SwiftShader|llvmpipe|Basic Render|Software/i.test(K.gpu);
    } catch (e) { K.gpu = ''; }
    if (K.soft) { K.auto = 3; applyQ(); setTimeout(() => window.dispatchEvent(new CustomEvent('kit3d-quality', { detail: { level: 4, soft: true } })), 0); }
    K.qWait = performance.now() + 4000;   // o começo (cenário carregando) sempre dá uns trancos
    resize();
    K.raf = requestAnimationFrame(tick);
  },
  hit(pad, vel) {
    if (!K.renderer) return;
    // público: pula no bumbo e na caixa; tocando livre, quanto mais você toca mais ele se anima
    // energia do som: as luzes do cenário e o clima acompanham o quanto (e o quão forte) você toca
    if (pad === 7 || pad === 0) K.beatAt = performance.now();
    K.energy = Math.min(1, K.energy + 0.04 * (0.4 + vel / 127));
    if (pad === 7) { kickPedal(vel); setTimeout(() => weatherHit(7, vel), 50); return; }
    swing(pad, vel);
    setTimeout(() => { animatePiece(pad, vel); weatherHit(pad, vel); }, 55);
  },
  hh(closed) { K.hhClosed = !!closed; },
  // animação do público (0 = parado, 1 = enlouquecido); free = tocando livre (sem música do treino)
  // ponto de vista salvo pelo usuário (posição da câmera e para onde ela olha)
  view(v) {
    if (!K.camera || !v || !v.pos || !v.target) return;
    K.camT = 1;
    K.camera.position.fromArray(v.pos); K.look.fromArray(v.target);
    if (K.controls) { K.controls.target.copy(K.look); K.controls.update(); } else K.camera.lookAt(K.look);
  },
  // onde a câmera está agora (para guardar e voltar depois)
  getView: () => (K.camera ? { pos: K.camera.position.toArray(), target: K.look.toArray() } : null),
  // zoom: 1 = normal, 2 = o dobro de perto, 0.6 = mais aberto (muda o campo de visão da câmera)
  zoom(z) {
    K.zoom = Math.max(0.6, Math.min(2.5, Number(z) || 1));
    if (K.camera) { K.camera.fov = camFov(); K.camera.updateProjectionMatrix(); }
  },
  // clima/efeito do cenário (cada cenário tem os seus: Kit3D.weathers()); as batidas mexem nele
  weather(mode) { W.want = mode || 'off'; if (K.scene && K.sceneName) applyWeather(); },
  weathers: () => sceneFx(K.sceneName).map((id) => ({ id, name: FX[id].name })),
  select(pad) {
    // anel laranja do pad escolhido: aparece só uns segundos (fixo parecia parte da bateria)
    for (const [p, piece] of Object.entries(K.pieces)) { const s = piece.userData.sel; s.material.opacity = Number(p) === pad ? 0.95 : 0; s.visible = Number(p) === pad; }
    clearTimeout(K.selTimer);
    K.selTimer = setTimeout(() => { for (const piece of Object.values(K.pieces)) piece.userData.sel.visible = false; }, 2500);
  },
  enabled(pad, on) {
    const piece = K.pieces[pad];
    if (!piece) return;
    const u = piece.userData;
    if (u.headMat) u.headMat.color.setScalar(on ? 1 : 0.45);
  },
  cue(pad, v, now) {
    const piece = K.pieces[pad];
    if (!piece) return;
    const r = piece.userData.cueRing;
    r.material.opacity = v * 0.9;
    r.visible = v > 0.01;
    const sc = 1.6 - 0.6 * v;
    r.scale.set(sc, sc, sc);
    r.material.color.set(now ? 0xffffff : PAD_COLORS[pad]);
  },
  camera(name) {
    if (!CAMS[name] || !K.camera) { K.camName = name; return; }
    K.camName = name;
    K.camFrom = { pos: K.camera.position.clone(), look: K.look.clone(), fov: K.baseFov };
    K.camTo = CAMS[name];
    K.camT = 0;
  },
  resize,
  // modo leve: 0 normal, 1 treinando (sem supersampling nem sombra de ambiente), 2 fundo do curso (bem leve)
  lite(level) {
    if ((level || 0) === (K.lite || 0)) return;
    K.lite = level || 0;
    applyQ();
  },
  // para de desenhar (escondida atrás de outra tela, como o curso) e volta
  pause(on) { K.paused = !!on; },
  // como a bateria está sendo desenhada (para conferir travamento)
  quality: () => ({ level: qLevel(), auto: K.auto || 0, lite: K.lite || 0, gpu: K.gpu || '', soft: !!K.soft, ms: Math.round(K.ftAvg || 0) }),
  // fundo infinito numa cor (ex.: '#5a2a14'); null volta para o cenário
  studio(color) { K.studio = color || null; applyStudio(); },
  scene(name) { if (K.renderer) setScene(name); },
  // ângulo do cenário de foto (radianos); antes de carregar, só guarda (vale quando a foto chegar)
  rotate(name, rad) { if (SCENES[name]) SCENES[name].rot = rad; if (K.sceneName === name) rotateScene(rad); },
  defaultRot: (name) => (SCENES[name] ? SCENES[name].rot0 : null),
  palette: () => K.palette || null,
  look(opts) { if (K.renderer) applyLook(opts); },
  defaultScene: DEFAULT_SCENE,
  scenes: () => [...Object.entries(SCENES).filter(([, sc]) => !sc.hide).map(([id, sc]) => ({ id, name: sc.name, file: sc.file, kind: 'foto', out: !!sc.fx }))],
};

api._K = K;   // para depurar no console
api._S = SCENES;
window.Kit3D = api;
window.dispatchEvent(new Event('kit3d-ready'));
