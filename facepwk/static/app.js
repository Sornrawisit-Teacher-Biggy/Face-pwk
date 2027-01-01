/* Face PWK intelligent · by BiGgy TeaCher */
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// ทุกคำขอ: ถ้ายังไม่ได้เข้าสู่ระบบ (401) เปิดหน้าต่างเข้าสู่ระบบแล้วลองใหม่ 1 ครั้ง (PWK Admin Standard)
async function authFetch(u, opt = {}, retry = true) {
  const r = await fetch(u, {credentials: 'same-origin', ...opt});
  if (r.status === 401 && retry && await loginDialog()) return authFetch(u, opt, false);
  if (r.status === 401 || r.status === 403) { let m = ''; try { m = (await r.json()).detail; } catch {} throw new Error(m || 'กรุณาเข้าสู่ระบบ'); }
  return r;
}
const errText = async r => { const t = await r.text(); try { const j = JSON.parse(t); return typeof j.detail === 'string' ? j.detail : t; } catch { return t.slice(0, 200); } };
const api = {
  async get(u) { const r = await authFetch(u); if (!r.ok) throw new Error(await errText(r)); return r.json(); },
  async post(u, b) { const r = await authFetch(u, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(b || {})});
    if (!r.ok) throw new Error(await errText(r)); return r.json(); },
  async patch(u, b) { const r = await authFetch(u, {method:'PATCH', headers:{'Content-Type':'application/json'}, body: JSON.stringify(b || {})});
    if (!r.ok) throw new Error(await errText(r)); return r.json(); },
  async del(u) { const r = await authFetch(u, {method:'DELETE'}); if (!r.ok) throw new Error(await errText(r)); return r.json(); },
};
const TH_DAYS = ['อาทิตย์','จันทร์','อังคาร','พุธ','พฤหัสบดี','ศุกร์','เสาร์'];
const TH_MON = ['ม.ค.','ก.พ.','มี.ค.','เม.ย.','พ.ค.','มิ.ย.','ก.ค.','ส.ค.','ก.ย.','ต.ค.','พ.ย.','ธ.ค.'];
const pad = n => String(n).padStart(2, '0');
const ymd = d => `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`;
const thDate = d => `วัน${TH_DAYS[d.getDay()]}ที่ ${d.getDate()} ${TH_MON[d.getMonth()]} ${d.getFullYear()+543}`;
const thShort = s => { const d = new Date(s + 'T00:00:00'); return `${d.getDate()} ${TH_MON[d.getMonth()]}`; };
const hm = ts => { const d = new Date(ts*1000); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const hms = ts => { const d = new Date(ts*1000); return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`; };
const faceUrl = t => t ? `/faces/${encodeURIComponent(t)}` : '';
const snapUrl = s => s ? `/snapshots/${s.split('/').map(encodeURIComponent).join('/')}` : '';
const DEPT_COLORS = ['#F26522','#16A34A','#2563EB','#7C3AED','#DB2777','#0891B2','#CA8A04','#DC2626','#4F46E5','#059669','#EA580C','#9333EA','#0D9488'];
const deptEmoji = d => {
  const m = [['บริหาร','👔'],['ไทย','📖'],['คณิต','➗'],['วิทย','🔬'],['สังคม','🌏'],['สุข','⚽'],['ศิลป','🎨'],['การงาน','🛠️'],
    ['ต่างประเทศ','🌐'],['แนะแนว','🧭'],['สำนักงาน','🗂️'],['นักศึกษา','🎓'],['นักพัฒนา','🌱'],['กล้อง','📷']];
  for (const [k, e] of m) if ((d||'').includes(k)) return e; return '🏫';
};
const initials = n => { const b = (n||'').replace(/^(นางสาว|นาง|นาย|ว่าที่ร้อยตรี|ดร\.|Mr\.?|Mrs\.?|Ms\.?)\s*/, '').trim();
  const m = b.match(/^[เแโใไ]?[\u0E01-\u0E2E]|^[A-Za-z]/); return m ? m[0] : '🧑‍🏫'; };
let CFG = {}, STATUS = {}, PERSONS = [];

/* ================================================================== clock + tabs */
function tick() {
  const d = new Date();
  $('#clockT').textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  $('#clockD').textContent = thDate(d);
  $('#fsTime').textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}`; $('#fsDate').textContent = thDate(d);
}
setInterval(tick, 1000); tick();
function greeting() {
  const h = new Date().getHours();
  if (h < 11) return ['อรุณสวัสดิ์', '☀️'];
  if (h < 13) return ['สวัสดีตอนเที่ยง', '🍱'];
  if (h < 16) return ['สวัสดีตอนบ่าย', '🌤️'];
  if (h < 18) return ['สวัสดีตอนเย็น', '🌇'];
  return ['สวัสดีตอนค่ำ', '🌙'];
}
let PAGE = 'live';
async function showPage(p) {
  if (p !== 'live' && p !== 'manual' && !ME && !(await loginDialog(`เข้าสู่ระบบเพื่อเปิดหน้า "${$(`.tab[data-page="${p}"]`)?.title || ''}"`))) return;
  if (p === 'settings' && ME?.role !== 'admin') { toast('🔒', 'หน้าตั้งค่าสำหรับผู้ดูแลระบบเท่านั้น', 'กรุณาเข้าสู่ระบบด้วยบัญชีผู้ดูแลระบบ', 'err'); return; }
  PAGE = p;
  document.body.classList.toggle('on-live', p === 'live'); wakeLock();
  $$('.tab').forEach(t => t.classList.toggle('on', t.dataset.page === p));
  $$('.page').forEach(s => s.classList.toggle('hidden', s.id !== 'page-' + p));
  ({dash: loadDash, people: loadPeople, history: loadHistory, insight: loadInsight, manual: loadManual,
    settings: () => { fillSettings(); setTab(setTab.cur || 'general'); }}[p] || (()=>{}))();
}
$$('.tab[data-page]').forEach(t => t.onclick = () => showPage(t.dataset.page));
function loadManual() { const f = $('#manualFrame'); if (!f.src) f.src = '/static/manual.html'; }

/* ================================================================== toasts, modals */
function toast(icon, title, msg = '', type = '', ms = 4200) {
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.innerHTML = `<div class="ti">${icon}</div><div><div class="tt">${esc(title)}</div>${msg ? `<div class="tm">${msg}</div>` : ''}</div>`;
  $('#toasts').prepend(el);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 400); }, ms);
}
function modal(title, body, buttons = [], cls = '') {
  return new Promise(res => {
    const bg = document.createElement('div');
    bg.className = 'modal-bg';
    bg.innerHTML = `<div class="modal ${cls}"><div class="mh"><h3>${title}</h3><button class="x">✕</button></div>
      <div class="mb">${body}</div>${buttons.length ? '<div class="mf"></div>' : ''}</div>`;
    const close = v => { bg.remove(); res(v); };
    bg.querySelector('.x').onclick = () => close(null);
    bg.onclick = e => { if (e.target === bg) close(null); };
    buttons.forEach(b => {
      const btn = document.createElement('button');
      btn.className = 'btn ' + (b.cls || ''); btn.innerHTML = b.label;
      btn.onclick = () => close(b.value ?? b.label);
      bg.querySelector('.mf').appendChild(btn);
    });
    document.body.appendChild(bg);
    bg._close = close;
    res.bg = bg;
    modal.last = bg;
  });
}
const confirmBox = (emoji, title, msg, okLabel = '✅ ตกลง', danger = false) =>
  modal(title, `<div class="de">${emoji}</div><p>${msg}</p>`,
        [{label:'ยกเลิก', cls:'ghost', value:false}, {label: okLabel, cls: danger ? 'danger' : 'pri', value:true}], 'dialog');

/* ================================================================== sound + voice + confetti */
let AC;
function chime(kind = 'ok') {
  if (!CFG.sound) return;
  try {
    AC = AC || new (window.AudioContext || window.webkitAudioContext)();
    const notes = kind === 'ok' ? [659, 784, 1047] : kind === 'first' ? [523, 659, 784, 1047, 1319] : [330, 262];
    notes.forEach((f, i) => {
      const o = AC.createOscillator(), g = AC.createGain();
      o.type = kind === 'bad' ? 'square' : 'sine'; o.frequency.value = f;
      const t = AC.currentTime + i * 0.11;
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.18, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.35);
      o.connect(g).connect(AC.destination); o.start(t); o.stop(t + 0.4);
    });
  } catch (e) {}
}
let thVoice = null;
function pickVoice() { thVoice = speechSynthesis.getVoices().find(v => v.lang && v.lang.toLowerCase().startsWith('th')) || null; }
if ('speechSynthesis' in window) { pickVoice(); speechSynthesis.onvoiceschanged = pickVoice; }
function speak(text, queue = false) {
  if (!CFG.voice || MUTED || !('speechSynthesis' in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = 'th-TH'; if (thVoice) u.voice = thVoice; u.rate = CFG.voice_rate || 1;
  // queue: several people in a row are all named (a long queue is cut so the voice never lags far behind)
  if (!queue || speakQ > 3) { speechSynthesis.cancel(); speakQ = 0; }
  speakQ++; u.onend = u.onerror = () => { speakQ = Math.max(0, speakQ - 1); };
  speechSynthesis.speak(u);
}
let speakQ = 0, MUTED = localStorage.getItem('fp_mute') === '1';
const TITLE_RE = /^(ด\.ช\.|ด\.ญ\.|เด็กชาย|เด็กหญิง|นางสาว|น\.ส\.|นาง|นาย|ว่าที่\s*ร(้อยตรี|\.ต\.)(หญิง)?|ดร\.)\s*/;
const bareName = n => (n || '').replace(TITLE_RE, '').replace(TITLE_RE, '').replace(/\s+/g, ' ').trim();
// what the voice says: students by full name, teachers as "คุณครู" + first name
const spokenName = ev => ev.role === 'student' ? bareName(ev.name) : 'คุณครู' + bareName(ev.name).split(' ')[0];
const klassSpoken = k => (k || '').replace(/^ม\.(\d)\/(\d+)$/, 'มัธยม $1 ทับ $2').replace(/^ม\.(\d)$/, 'มัธยม $1');
const subtitleOf = p => p.subtitle || `${deptEmoji(p.dept)} ${p.dept || ''}`;
function confetti(n = 160) {
  if (!CFG.confetti) return;
  const c = $('#confetti'), x = c.getContext('2d');
  c.width = innerWidth; c.height = innerHeight;
  const cols = ['#F26522','#FDB022','#16A34A','#2563EB','#DB2777','#fff'];
  const P = Array.from({length: n}, () => ({x: innerWidth/2 + (Math.random()-.5)*200, y: innerHeight*0.55,
    vx: (Math.random()-.5)*16, vy: -Math.random()*18-6, s: Math.random()*8+4, r: Math.random()*6, vr: (Math.random()-.5)*.3,
    c: cols[Math.random()*cols.length|0], e: Math.random() < .12 ? ['🎉','⭐','🧡','✨'][Math.random()*4|0] : null}));
  let f = 0;
  (function step() {
    x.clearRect(0, 0, c.width, c.height);
    P.forEach(p => { p.vy += .45; p.vx *= .99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
      x.save(); x.translate(p.x, p.y); x.rotate(p.r);
      if (p.e) { x.font = '22px serif'; x.fillText(p.e, 0, 0); } else { x.fillStyle = p.c; x.fillRect(-p.s/2, -p.s/4, p.s, p.s/2); }
      x.restore(); });
    if (++f < 170) requestAnimationFrame(step); else x.clearRect(0, 0, c.width, c.height);
  })();
}

/* ================================================================== live stage */
const canvas = $('#canvas'), ctx = canvas.getContext('2d'), video = $('#video');
let frameBitmap = null, lastRes = null, lastResAt = 0, ws = null, browserStream = null, awaiting = false;
const disp = new Map();   // track id -> animated box
const STATUS_COL = {detecting:'#FF8A3D', verifying:'#FBBF24', confirmed:'#22C55E', unknown:'#EF4444'};

function connectWS() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.binaryType = 'arraybuffer';
  ws.onopen = () => { setChip('#chipAI', 'ok', 'AI พร้อม'); if (CFG.camera_mode === 'browser') startBrowserCam(); };
  ws.onclose = () => { setChip('#chipAI', 'bad', 'AI หลุด'); setTimeout(connectWS, 1500); };
  ws.onmessage = async m => {
    const d = JSON.parse(m.data);
    if (d.type === 'frame') {
      const bin = Uint8Array.from(atob(d.img), c => c.charCodeAt(0));
      const bmp = await createImageBitmap(new Blob([bin], {type: 'image/jpeg'}));
      if (frameBitmap) frameBitmap.close?.();
      frameBitmap = bmp; onResult(d.res);
      $('#placeholder').classList.add('hidden');
      setChip('#chipCam', 'ok', 'กล้องทำงาน');
    } else if (d.type === 'result') { awaiting = false; onResult(d.res); }
    else if (d.type === 'camera_error') {
      $('#placeholder').classList.remove('hidden'); $('#placeholderMsg').textContent = d.message;
      setChip('#chipCam', 'bad', 'กล้องมีปัญหา');
    } else if (d.type === 'event') onEvent(d.event);
  };
}
function onResult(res) {
  lastRes = res; lastResAt = performance.now();
  const g = res.guide, gEl = $('#hudGuide');       // advice for turning the camera over an assembly
  gEl.hidden = !(g && g.faces >= 3);
  if (!gEl.hidden) {
    gEl.dataset.state = g.state;
    gEl.textContent = {too_far: '🔍 ใบหน้าเล็กเกินไป ซูมหรือเข้าใกล้อีก', slow: '🐢 หมุนช้าลงหน่อย',
      wait: `✋ รอสักครู่ เหลืออีก ${g.todo} คน`, ok: '✅ ครบแล้ว หมุนต่อได้'}[g.state] || '';
  }
  $('#hudFps').textContent = `⚡ ${res.fps || 0} fps · ตรวจจับ ${res.det_ms ?? '-'} ms · จดจำ ${res.rec_ms ?? '-'} ms`;
  $('#hudFaces').textContent = `👤 ${res.faces.filter(f => !f.lost).length} ใบหน้า`;
}
async function startBrowserCam() {
  if (browserStream) return;
  try {
    browserStream = await navigator.mediaDevices.getUserMedia({video: {width: 1280, height: 720, facingMode: 'user'}, audio: false});
    video.srcObject = browserStream; await video.play();
    $('#placeholder').classList.add('hidden'); setChip('#chipCam', 'ok', 'กล้องเบราว์เซอร์');
    const off = document.createElement('canvas'), octx = off.getContext('2d');
    const loop = () => {
      if (!browserStream) return;
      if (ws && ws.readyState === 1 && !awaiting && video.videoWidth) {
        off.width = video.videoWidth; off.height = video.videoHeight;
        if (CFG.mirror) { octx.setTransform(-1, 0, 0, 1, off.width, 0); } else octx.setTransform(1, 0, 0, 1, 0, 0);
        octx.drawImage(video, 0, 0);
        awaiting = true;
        off.toBlob(b => b.arrayBuffer().then(buf => ws.send(buf)), 'image/jpeg', 0.8);
        setTimeout(() => { awaiting = false; }, 1500);
      }
      setTimeout(loop, 60);
    };
    loop();
  } catch (e) {
    $('#placeholderMsg').textContent = 'เปิดกล้องผ่านเบราว์เซอร์ไม่ได้: ' + e.message;
    setChip('#chipCam', 'bad', 'ไม่มีกล้อง');
  }
}
function stopBrowserCam() { if (browserStream) { browserStream.getTracks().forEach(t => t.stop()); browserStream = null; } }

function roundRect(c, x, y, w, h, r) { c.beginPath(); c.roundRect ? c.roundRect(x, y, w, h, r) : c.rect(x, y, w, h); }
function drawCorners(c, x, y, w, h, col, lw, t) {
  const L = Math.max(14, Math.min(w, h) * 0.22);
  c.strokeStyle = col; c.lineWidth = lw; c.lineCap = 'round'; c.shadowColor = col; c.shadowBlur = 14;
  c.beginPath();
  c.moveTo(x, y + L); c.lineTo(x, y); c.lineTo(x + L, y);
  c.moveTo(x + w - L, y); c.lineTo(x + w, y); c.lineTo(x + w, y + L);
  c.moveTo(x + w, y + h - L); c.lineTo(x + w, y + h); c.lineTo(x + w - L, y + h);
  c.moveTo(x + L, y + h); c.lineTo(x, y + h); c.lineTo(x, y + h - L);
  c.stroke(); c.shadowBlur = 0;
  c.globalAlpha = 0.35; c.lineWidth = 1.2; c.strokeRect(x, y, w, h); c.globalAlpha = 1;
}
function label(c, x, y, lines, bg, scale, yb) {
  c.font = `600 ${Math.round(17*scale)}px Kanit, sans-serif`;
  const w1 = c.measureText(lines[0]).width;
  c.font = `400 ${Math.round(13*scale)}px Kanit, sans-serif`;
  const w2 = lines[1] ? c.measureText(lines[1]).width : 0;
  const W = Math.max(w1, w2) + 22*scale, H = (lines[1] ? 46 : 28) * scale;
  let ly = y - H - 8*scale; if (ly < 52*scale) ly = (yb ?? y) + 10*scale;
  x = Math.max(4, Math.min(x, c.canvas.width - W - 4));
  c.fillStyle = bg; c.shadowColor = 'rgba(0,0,0,.35)'; c.shadowBlur = 10;
  roundRect(c, x, ly, W, H, 9*scale); c.fill(); c.shadowBlur = 0;
  c.fillStyle = '#fff'; c.textBaseline = 'top';
  c.font = `600 ${Math.round(17*scale)}px Kanit, sans-serif`; c.fillText(lines[0], x + 11*scale, ly + 5*scale);
  if (lines[1]) { c.font = `400 ${Math.round(13*scale)}px Kanit, sans-serif`; c.globalAlpha = .92; c.fillText(lines[1], x + 11*scale, ly + 26*scale); c.globalAlpha = 1; }
}
function moodBadge(c, cx, y, emo, scale) {
  // pill under the face box: "😄 สุขมาก" + a small happiness gauge
  const txt = `${emo.emoji} ${emo.label}`;
  c.font = `600 ${Math.round(15*scale)}px Kanit, sans-serif`;
  const tw = c.measureText(txt).width, W = Math.max(tw + 24*scale, 120*scale), H = 38*scale;
  const x = Math.max(4, Math.min(cx - W/2, c.canvas.width - W - 4));
  c.fillStyle = 'rgba(15,23,42,.78)'; c.shadowColor = 'rgba(0,0,0,.3)'; c.shadowBlur = 8;
  roundRect(c, x, y, W, H, H/2.4); c.fill(); c.shadowBlur = 0;
  c.strokeStyle = emo.color; c.lineWidth = 2*scale; roundRect(c, x, y, W, H, H/2.4); c.stroke();
  c.fillStyle = '#fff'; c.textBaseline = 'top'; c.fillText(txt, x + (W - tw)/2, y + 4*scale);
  const bw = W - 26*scale, bx = x + 13*scale, by = y + H - 9*scale;
  c.fillStyle = 'rgba(255,255,255,.2)'; roundRect(c, bx, by, bw, 4*scale, 2*scale); c.fill();
  const g = c.createLinearGradient(bx, 0, bx + bw, 0); g.addColorStop(0, '#60A5FA'); g.addColorStop(.5, '#FBBF24'); g.addColorStop(1, '#22C55E');
  c.fillStyle = g; roundRect(c, bx, by, Math.max(4*scale, bw * emo.happy / 100), 4*scale, 2*scale); c.fill();
  return H + 6*scale;
}
function render(now) {
  requestAnimationFrame(render);
  let src = null, W = 1280, H = 720;
  if (CFG.camera_mode === 'browser' && browserStream && video.videoWidth) { src = video; W = video.videoWidth; H = video.videoHeight; }
  else if (frameBitmap) { src = frameBitmap; W = frameBitmap.width; H = frameBitmap.height; }
  if (!src) return;
  if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
  ctx.save();
  if (src === video && CFG.mirror) { ctx.setTransform(-1, 0, 0, 1, W, 0); }
  ctx.drawImage(src, 0, 0, W, H); ctx.restore();
  // entry-zone visual
  const z = CFG.entry_zone || [0,0,1,1];
  if (z[0] > 0 || z[1] > 0 || z[2] < 1 || z[3] < 1) {
    ctx.setLineDash([10, 8]); ctx.strokeStyle = 'rgba(253,176,34,.7)'; ctx.lineWidth = 2;
    ctx.strokeRect(z[0]*W, z[1]*H, (z[2]-z[0])*W, (z[3]-z[1])*H); ctx.setLineDash([]);
  }
  if (!lastRes || performance.now() - lastResAt > 2500) return;
  const sx = W / (lastRes.w || W), sy = H / (lastRes.h || H), base = Math.max(0.8, W / 1280);
  const t = now / 1000, seen = new Set(), mode = lastRes.mode || CFG.scan_mode || 'room';
  const vis = lastRes.faces.filter(f => !f.lost);
  // many faces (flag pole, classroom): small thin boxes and small labels so they don't cover each other
  const crowd = vis.length > 3;
  for (const f of lastRes.faces) {
    if (f.lost) continue;
    const fw = (f.bbox[2] - f.bbox[0]) * sx;
    const compact = crowd || fw < 90;
    const scale = compact ? Math.max(0.6, Math.min(base, fw / 150)) : base;
    seen.add(f.id);
    const tb = [f.bbox[0]*sx, f.bbox[1]*sy, f.bbox[2]*sx, f.bbox[3]*sy];
    let d = disp.get(f.id);
    if (!d) { d = {b: tb.slice(), born: now}; disp.set(f.id, d); }
    if (f.status === 'confirmed' && !d.ok) { d.ok = true; burst((tb[0] + tb[2]) / 2, tb[1], f.status); }   // "got you" sparkle
    for (let i = 0; i < 4; i++) d.b[i] += (tb[i] - d.b[i]) * 0.45;
    const [x1, y1, x2, y2] = d.b, w = x2 - x1, h = y2 - y1;
    const col = STATUS_COL[f.status] || '#fff';
    const pop = Math.min(1, (now - d.born) / 250), pad = (1 - pop) * 20;
    if (compact) {
      ctx.strokeStyle = col; ctx.lineWidth = Math.max(1.5, 2.2*scale); ctx.shadowColor = col; ctx.shadowBlur = 6;
      roundRect(ctx, x1, y1, w, h, 6); ctx.stroke(); ctx.shadowBlur = 0;
    } else drawCorners(ctx, x1 - pad, y1 - pad, w + pad*2, h + pad*2, col, 4*scale, t);
    // scanning line for detecting/verifying
    if (!compact && (f.status === 'detecting' || f.status === 'verifying')) {
      const yy = y1 + (Math.sin(t * 3.2) * 0.5 + 0.5) * h;
      const g = ctx.createLinearGradient(x1, yy - 14, x1, yy + 14);
      g.addColorStop(0, 'rgba(255,170,60,0)'); g.addColorStop(.5, col + 'cc'); g.addColorStop(1, 'rgba(255,170,60,0)');
      ctx.fillStyle = g; ctx.fillRect(x1 + 4, yy - 14, w - 8, 28);
      ctx.fillStyle = col;
      (f.kps || []).forEach(([kx, ky]) => { ctx.beginPath(); ctx.arc(kx*sx, ky*sy, 2.6*scale, 0, 7); ctx.fill(); });
    }
    if (!compact && (f.status === 'verifying' || (f.status === 'detecting' && f.progress > 0))) {
      const R = Math.max(14, w * 0.12) , cx = x2 - R * 0.2, cy = y1 + R * 0.2;
      ctx.lineWidth = 5*scale; ctx.strokeStyle = 'rgba(0,0,0,.45)'; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.stroke();
      ctx.strokeStyle = col; ctx.beginPath(); ctx.arc(cx, cy, R, -Math.PI/2, -Math.PI/2 + Math.PI*2*f.progress); ctx.stroke();
    }
    let lines, bg;
    const smiling = f.emotion && ['very_happy', 'smile'].includes(f.emotion.key);
    if (mode === 'smile' && f.status === 'confirmed' && f.smile !== 'smiled') {
      // "ยิ้มก่อน แล้วตามด้วยชื่อ": the name stays hidden until the person smiles
      lines = ['😊 วันนี้คุณยิ้มหรือยัง?', 'ยิ้มให้กล้องหน่อยนะ แล้วจะบอกชื่อ 💛']; bg = 'rgba(219,39,119,.92)';
    } else if (f.status === 'confirmed') {
      const ev = f.event && f.event.type === 'entry' ? ` · ครั้งที่ ${f.event.count_today}` : '';
      const head = mode === 'smile' ? '😄' : mode === 'activity' && SESSION && f.event && f.event.type === 'attend' ? '☑️' : '✅';
      const sub = f.subtitle || `${deptEmoji(f.dept)} ${f.dept || ''}`;
      lines = [`${head} ${f.name || f.pid}`, compact ? sub : `${sub} · ${(f.score*100).toFixed(0)}%${ev}`]; bg = 'rgba(22,163,74,.92)';
    } else if (mode === 'smile' && smiling) {
      lines = ['😄 ยิ้มสวยมาก!', f.status === 'unknown' ? 'ยังไม่มีรูปในระบบ' : 'กำลังดูว่าเป็นใคร ...']; bg = 'rgba(219,39,119,.92)';
    } else if (compact && f.status !== 'unknown') {
      lines = [f.status === 'verifying' ? `🔎 ${Math.round(f.progress*100)}%` : '🟧', '']; bg = f.status === 'verifying' ? 'rgba(217,119,6,.85)' : 'rgba(234,88,12,.8)';
    } else if (f.status === 'verifying') {
      lines = [`🔎 กำลังยืนยันตัวตน ${Math.round(f.progress*100)}%`, f.name ? `อาจเป็น ${f.name}?` : 'กรุณามองกล้องสักครู่ 🙂']; bg = 'rgba(217,119,6,.92)';
    } else if (f.status === 'unknown') {
      lines = compact ? ['❓', ''] : ['❓ ไม่พบในฐานข้อมูล', 'บุคคลภายนอก / ยังไม่ได้ลงทะเบียน']; bg = 'rgba(220,38,38,.85)';
    } else {
      const q = f.quality || {};
      const tip = q.size && q.size < (CFG.min_face || 56) ? 'เดินเข้ามาใกล้อีกนิด 👣' : q.frontal !== undefined && q.frontal < .3 ? 'หันหน้าตรงกล้อง 🙂' :
        q.bright !== undefined && q.bright < 40 ? 'แสงน้อยเกินไป 💡' : 'กำลังตรวจจับใบหน้า ...';
      lines = ['🟧 พบใบหน้า', tip]; bg = 'rgba(234,88,12,.9)';
    }
    lines = lines.filter(Boolean);
    let yb = y2;
    if (f.emotion && f.status !== 'unknown' && (CFG.emotion !== false || mode === 'smile') && !compact) {
      const below = y2 + 52*scale < canvas.height;      // no room under the box -> draw inside its bottom edge
      const hgt = moodBadge(ctx, (x1 + x2) / 2, below ? y2 + 8*scale : y2 - 46*scale, f.emotion, scale);
      if (below) yb += hgt + 8*scale;
    }
    else if (compact && mode === 'smile' && f.emotion) { ctx.font = `${Math.round(20*scale)}px serif`; ctx.textBaseline = 'top'; ctx.fillText(f.emotion.emoji, x2 - 22*scale, y2 - 24*scale); }
    label(ctx, x1 - 2, y1 - 2, lines, bg, scale, yb);
  }
  for (const k of [...disp.keys()]) if (!seen.has(k)) disp.delete(k);
  drawSparks(now);
  // smile mode: ask out loud (no name yet) when someone known is waiting for their smile
  if (mode === 'smile' && vis.some(f => f.status === 'confirmed' && f.smile !== 'smiled') && now - (render.ask || -1e9) > 9000) {
    render.ask = now; speak('วันนี้คุณยิ้มหรือยังคะ ยิ้มให้กล้องหน่อยนะคะ', true);
  }
}
requestAnimationFrame(render);

/* ================================================================== events */
const feedItems = [];
function feedRender() {
  const el = $('#feed');
  if (!feedItems.length) { el.innerHTML = '<div class="empty"><div class="e">🌤️</div>ยังไม่มีใครเข้าห้องวันนี้</div>'; return; }
  el.innerHTML = feedItems.slice(0, 60).map(e => `
    <div class="feed-item">${e.thumb ? `<img src="${faceUrl(e.thumb)}">` : `<div class="avatar" style="display:flex;align-items:center;justify-content:center;font-size:22px">${initials(e.name)}</div>`}
      <div style="min-width:0"><div class="n">${esc(e.name)}</div><div class="s">${esc(subtitleOf(e))} · 🕒 ${hm(e.ts)}${e.manual ? ' · ✋' : ''}${e.emotion ? ` · ${esc(e.emotion)}` : ''}</div></div>
      <div class="c"><b>${e.count_today}</b><span>ครั้ง</span></div></div>`).join('');
}
async function loadToday() {
  const day = ymd(new Date());
  const [evs, persons] = await Promise.all([api.get(`/api/events?day=${day}&limit=200`), api.get('/api/persons')]);
  PERSONS = persons;
  const by = Object.fromEntries(persons.map(p => [p.pid, p]));
  feedItems.length = 0; evs.forEach(e => feedItems.push({...e, thumb: by[e.pid]?.thumb, subtitle: by[e.pid]?.subtitle, role: by[e.pid]?.role}));
  feedRender(); updateKpis();
}
function updateKpis() {
  const day = ymd(new Date());
  const today = feedItems.filter(e => e.day === day);
  $('#kEntries').textContent = today.length;
  $('#kUnique').textContent = new Set(today.map(e => e.pid)).size;
  fsKpi();
}
let welcomeTimer;
const FUN = ['ขอให้เป็นวันที่ดีนะคะ 🌈','วันนี้ดูสดใสมาก ✨','ยิ้มสวยมากเลย 😊','พร้อมลุยงานแล้ว 💪','ดื่มน้ำเยอะ ๆ นะคะ 💧',
  'ขอบคุณที่ทุ่มเทเพื่อนักเรียน 🧡','งานราบรื่นตลอดวันนะคะ 🍀','สู้ ๆ นะคะ 🚀'];
const MOOD_LINE = {
  very_happy: ['วันนี้ยิ้มสดใสมากเลย 😄✨', 'ความสุขล้นเลยนะคะวันนี้ 🌈'],
  smile: ['รอยยิ้มสวยมากค่ะ 🙂', 'ยิ้มแล้วดูสดชื่นจัง 🌼'],
  neutral: null,
  gloomy: ['ยิ้มหน่อยนะคะ วันนี้ต้องดีแน่นอน 🌤️', 'พักดื่มน้ำสักแก้วนะคะ 💧'],
  sad: ['เป็นกำลังใจให้นะคะ 🤗', 'ทุกอย่างจะผ่านไปด้วยดีค่ะ 🍀'],
  crying: ['ส่งกำลังใจให้เต็มที่เลยค่ะ 🤗💛', 'ถ้าต้องการความช่วยเหลือ เพื่อนร่วมงานพร้อมเสมอนะคะ 💛'],
  worried: ['ไม่ต้องกังวลนะคะ ค่อย ๆ ทำไปทีละอย่าง 🌿', 'หายใจลึก ๆ ทุกอย่างจะเรียบร้อยค่ะ 🍃'],
  stressed: ['พักสายตาสักนิดนะคะ ☕', 'ใจเย็น ๆ นะคะ เป็นกำลังใจให้ 💪'],
  surprised: ['มีเรื่องตื่นเต้นหรือเปล่าคะ 😮✨'],
};
function moodLine(emo) { const l = emo && MOOD_LINE[emo.key]; return l ? l[Math.random()*l.length|0] : ''; }
function showWelcome(ev, unknown = false) {
  const el = $('#welcome');
  clearTimeout(welcomeTimer);
  if (unknown) {
    el.className = 'welcome unknown';
    el.innerHTML = `<div class="emo">🚨</div><div class="pics">${ev.snapshot ? `<img src="${snapUrl(ev.snapshot)}">` : '<img src="/static/logo.png">'}</div>
      <div><div class="greet" style="color:#DC2626">แจ้งเตือนความปลอดภัย</div><div class="nm">ไม่พบใบหน้าในฐานข้อมูล</div>
      <div class="dp">บุคคลภายนอก หรือยังไม่ได้ลงทะเบียน · บันทึกภาพไว้แล้ว 📸</div></div>`;
  } else {
    const [g, ge] = greeting();
    const first = ev.first_of_day;
    el.className = 'welcome';
    el.innerHTML = `<div class="emo">${first ? '🥇' : ev.count_today === 1 ? '👋' : ev.count_today >= 5 ? '🔥' : '😊'}</div>
      <div class="pics">${ev.thumb ? `<img src="${faceUrl(ev.thumb)}">` : `<img src="/static/logo.png">`}${ev.snapshot ? `<img class="live" src="${snapUrl(ev.snapshot)}">` : ''}</div>
      <div style="min-width:0"><div class="greet">${ge} ${g}${first ? ' · คนแรกของวันนี้! 🎉' : ''}</div>
        <div class="nm">${esc(ev.name)}</div>
        <div class="dp">${esc(subtitleOf(ev))} · 🕒 ${hms(ev.ts)}</div>
        ${ev.emo ? `<div class="mood" style="--mc:${ev.emo.color}"><span class="me">${ev.emo.emoji}</span><span>อารมณ์ตอนนี้: <b>${esc(ev.emo.label)}</b></span>
          <span class="hb" title="ระดับความสุข"><i style="width:${ev.emo.happy}%"></i></span><span class="hp">${ev.emo.happy}%</span></div>` : ''}
        <div class="dp" style="color:#E8590C">${moodLine(ev.emo) || FUN[Math.random()*FUN.length|0]}</div>
        ${ev.score ? `<div class="conf" title="ความมั่นใจ"><i style="width:${Math.min(100, ev.score*140).toFixed(0)}%"></i></div>` : ''}</div>
      <div class="cnt"><span>เข้าห้องวันนี้</span><b>${ev.count_today}</b><span>ครั้งที่ · สะสม ${ev.count_total}</span></div>`;
  }
  requestAnimationFrame(() => el.classList.add('show'));
  welcomeTimer = setTimeout(() => el.classList.remove('show'), unknown ? 4500 : 6000);
}
function onEvent(ev) {
  if (ev.type === 'entry') {
    if (!ev.demo) { feedItems.unshift(ev); feedRender(); updateKpis(); }
    showWelcome(ev); tick2(ev, `ครั้งที่ ${ev.count_today}`);
    chime(ev.first_of_day ? 'first' : 'ok');
    if (ev.first_of_day) confetti();
    const who = spokenName(ev) + (ev.role === 'student' && ev.klass ? ` ชั้น ${klassSpoken(ev.klass)}` : '');
    const k = ev.emo && ev.emo.key, cheer = ['sad', 'crying', 'worried', 'stressed'].includes(k) ? ' เป็นกำลังใจให้นะคะ' : (k === 'very_happy' ? ' วันนี้ยิ้มสดใสจังเลยค่ะ' : '');
    speak((ev.count_today === 1 ? `${greeting()[0]}ค่ะ ${who}` : `ยินดีต้อนรับกลับค่ะ ${who} ครั้งที่ ${ev.count_today}`) + cheer, true);
    if (PAGE === 'dash' && !ev.demo) loadDash();
  } else if (ev.type === 'attend') {
    onAttend(ev);
  } else if (ev.type === 'smile') {
    onSmile(ev);
  } else if (ev.type === 'mode') {
    CFG.scan_mode = ev.mode; applyMode();
  } else if (ev.type === 'session') {
    loadSessionPanel();
  } else if (ev.type === 'roster') {
    if (PAGE === 'settings') loadRoster();
  } else if (ev.type === 'unknown') {
    showWelcome(ev, true); chime('bad');
  } else if (ev.type === 'sync') {
    const p = ev.total ? Math.round(100 * (ev.done || 0) / ev.total) : (ev.phase === 'done' ? 100 : 5);
    $('#syncBar').style.width = p + '%'; $('#syncMsg').textContent = ev.message || '';
    if (ev.running === false) {
      if (ev.phase === 'done') { toast('✅', 'ซิงก์ข้อมูลสำเร็จ', esc(ev.message), 'ok', 7000); confetti(90); }
      else if (ev.phase === 'error') toast('❌', 'ซิงก์ไม่สำเร็จ', esc(ev.message), 'err', 9000);
      refreshStatus(); loadToday(); if (PAGE === 'people') loadPeople();
      const nf = ev.result?.enroll?.no_face?.length; if (nf) toast('⚠️', `ไม่พบใบหน้า ${nf} รูป`, 'ดูรายละเอียดที่ 🧠 ข้อมูลเชิงลึก', 'warn', 8000);
    }
  } else if (ev.type === 'enroll') {
    const m = modal.last && document.body.contains(modal.last) ? modal.last.querySelector('#enrollProg') : null;
    if (m && !ev.finished) m.innerHTML = `📸 เก็บภาพแล้ว ${ev.done}/${ev.total} · ขยับหน้าซ้าย-ขวาเล็กน้อย 🙂<div class="progress" style="margin-top:8px"><i style="width:${100*ev.done/ev.total}%"></i></div>`;
    if (ev.finished) {
      if (modal.last && document.body.contains(modal.last)) modal.last._close(null);
      if (ev.added) { toast('🎉', 'ลงทะเบียนใบหน้าสำเร็จ', `${esc(ev.name)} · เพิ่ม ${ev.added} มุมมอง`, 'ok'); confetti(80); }
      else toast('😢', 'ลงทะเบียนไม่สำเร็จ', 'ไม่พบใบหน้าที่ชัดเจน ลองอีกครั้ง', 'err');
      loadToday(); if (PAGE === 'people') loadPeople();
    }
  }
}

/* ================================================================== live buttons */
$('#btnPause').onclick = async () => {
  const r = await api.post('/api/pause', {paused: !STATUS.paused}); STATUS.paused = r.paused;
  $('#btnPause').textContent = r.paused ? '▶️ ทำงานต่อ' : '⏸️ หยุดชั่วคราว'; stageHint();
  toast(r.paused ? '⏸️' : '▶️', r.paused ? 'หยุดการจดจำชั่วคราว' : 'กลับมาทำงานแล้ว');
};
function personOptions(sel) {
  return PERSONS.map(p => `<option value="${esc(p.pid)}" ${p.pid === sel ? 'selected' : ''}>${esc(p.name)} · ${esc(p.dept)}</option>`).join('');
}
async function enrollDialog(pid) {
  if (!PERSONS.length) PERSONS = await api.get('/api/persons');
  const body = `<p>ให้บุคคลนั้นยืนหน้ากล้อง <b>คนเดียว</b> มองกล้อง แล้วขยับหน้าซ้าย-ขวาช้า ๆ ระบบจะเก็บ 6 มุมมองเพื่อให้จำได้แม่นขึ้น 🎯</p>
    <div class="field"><label>เลือกบุคลากรที่มีอยู่</label><select id="enPid"><option value="">— บุคคลใหม่ —</option>${personOptions(pid)}</select></div>
    <div class="field" id="enNewBox"><label>ชื่อ-สกุล (บุคคลใหม่)</label><input type="text" id="enName" placeholder="เช่น นายสมชาย ใจดี"></div>
    <div class="field" id="enDeptBox"><label>กลุ่มสาระ/ฝ่าย</label><input type="text" id="enDept" placeholder="เช่น ผู้มาติดต่อ / ลูกจ้าง"></div>
    <div id="enrollProg" class="small muted"></div>`;
  const p = modal('📸 ลงทะเบียนใบหน้าจากกล้อง', body, [{label:'ยกเลิก', cls:'ghost', value:null}, {label:'🎬 เริ่มเก็บภาพ', cls:'pri', value:'go'}]);
  const bg = modal.last;
  const sync = () => { const has = !!$('#enPid', bg).value; $('#enNewBox', bg).classList.toggle('hidden', has); $('#enDeptBox', bg).classList.toggle('hidden', has); };
  $('#enPid', bg).onchange = sync; sync();
  // keep the dialog open while capturing: intercept the start button
  const goBtn = [...bg.querySelectorAll('.mf .btn')].pop();
  goBtn.onclick = async () => {
    const body = {pid: $('#enPid', bg).value || null, name: $('#enName', bg).value, dept: $('#enDept', bg).value, samples: 6};
    if (!body.pid && !body.name.trim()) { toast('✍️', 'กรุณาใส่ชื่อ', '', 'warn'); return; }
    if (PAGE !== 'live') showPage('live');
    const r = await api.post('/api/enroll_camera', body);
    if (!r.ok) { toast('⚠️', r.message, '', 'warn'); return; }
    goBtn.disabled = true; $('#enrollProg', bg).textContent = '⏳ กำลังเริ่มเก็บภาพ ...';
  };
  await p;
}
$('#btnEnrollLive').onclick = () => enrollDialog();
$('#btnManual').onclick = async () => {
  if (!PERSONS.length) PERSONS = await api.get('/api/persons');
  const pr = modal('✋ บันทึกการเข้าห้องด้วยตนเอง', `<p class="muted">ใช้กรณีกล้องจับไม่ได้ เช่น ใส่หน้ากากอนามัย 😷</p>
    <input type="search" id="mnQ" placeholder="🔍 พิมพ์ชื่อเพื่อค้นหา" style="width:100%;margin-bottom:8px"><select id="mnPid" size="8" style="width:100%">${personOptions()}</select>`,
    [{label:'ยกเลิก', cls:'ghost', value:null}, {label:'✅ บันทึก', cls:'pri', value:'ok'}]);
  const bg = modal.last, sel = $('#mnPid', bg), saved = sel.innerHTML;
  $('#mnQ', bg).oninput = e => { const q = e.target.value.trim(); sel.innerHTML = saved; if (q) [...sel.options].forEach(o => { if (!o.text.includes(q)) o.remove(); }); };
  const pidNow = () => sel.value;
  let chosen = null; sel.onchange = () => chosen = pidNow();
  const v = await pr;
  if (v === 'ok' && (chosen || sel.value)) {
    try { const ev = await api.post('/api/events/manual', {pid: chosen || sel.value}); toast('✋', 'บันทึกเข้าแล้ว', esc(ev.name), 'ok'); }
    catch (e) { toast('❌', 'บันทึกไม่สำเร็จ', esc(e.message), 'err'); }
  }
};

/* ================================================================== status chips */
function setChip(id, st, txt) { const c = $(id); c.querySelector('.dot').className = 'dot ' + st; c.lastChild.textContent = txt; c.title = txt; }
async function refreshStatus() {
  STATUS = await api.get('/api/status'); CFG = STATUS.config;
  document.documentElement.dataset.theme = CFG.theme || 'light';
  $('#btnTheme').textContent = CFG.theme === 'dark' ? '☀️' : '🌙';
  $('#ver').textContent = STATUS.version;
  $('#roomName').textContent = CFG.unit_name || 'กลุ่มงานบริหารทั่วไป';
  $('#verDate').textContent = STATUS.release_date ? `(${STATUS.release_date})` : '';
  applyMenus();
  $('#hudRoom').textContent = '📍 ' + (CFG.room_name || '');
  if (refreshStatus.mode !== CFG.scan_mode) { refreshStatus.mode = CFG.scan_mode; applyMode(); }
  const g = STATUS.gallery;
  setChip('#chipAI', g.persons ? 'ok' : 'warn', g.persons ? `AI ${STATUS.model.toUpperCase()} · ${g.persons} คน` : 'AI · ยังไม่มีข้อมูลใบหน้า');
  const s = STATUS.sheet;
  setChip('#chipSheet', !s.enabled ? '' : s.last_error ? 'bad' : 'ok', !s.enabled ? 'Sheet ปิด' : s.pending ? `Sheet รอส่ง ${s.pending}` : 'Sheet ✓');
  if (CFG.camera_mode === 'browser') startBrowserCam(); else stopBrowserCam();
  if (!g.persons && !STATUS.sync.running && !refreshStatus.warned) {
    refreshStatus.warned = true;
    const ok = await confirmBox('🧑‍🏫', 'ยังไม่มีข้อมูลใบหน้าบุคลากร',
      `โฟลเดอร์รูปในเครื่องยังว่างอยู่ (<code>${esc(CFG.photo_dir || '')}</code>)<br>ต้องการ <b>นำเข้ารูปจาก Google Drive</b> มาเก็บไว้ในเครื่องตอนนี้เลยไหม?<br><span class="small muted">ทำครั้งเดียว ครั้งต่อไประบบใช้รูปจากเครื่องทันที ไม่ต้องดาวน์โหลดซ้ำ · หรือจะคัดลอกรูปใส่โฟลเดอร์เองก็ได้</span>`,
      '☁️⬇️ นำเข้าเลย');
    if (ok) { if (CFG.drive_folder) startSync(true); else { await showPage('settings'); toast('🔗', 'วางลิงก์โฟลเดอร์ Google Drive ก่อน', 'ที่การ์ด 💻 โฟลเดอร์รูปต้นฉบับ → ☁️ นำเข้ารูปจาก Google Drive', 'warn', 9000); } }
  }
}
setInterval(() => refreshStatus().catch(() => {}), 15000);

/* ================================================================== dashboard */
function bars(el, values, labels, peakIdx, fmt = v => v || '') {
  const max = Math.max(1, ...values);
  el.innerHTML = values.map((v, i) => `<div class="b"><em>${fmt(v)}</em><i class="${i === peakIdx && v ? 'peak' : v ? '' : 'dim'}" style="height:0%" data-h="${Math.max(2, 100*v/max)}"></i><span>${labels[i]}</span></div>`).join('');
  requestAnimationFrame(() => $$('i', el).forEach(i => i.style.height = i.dataset.h + '%'));
}
async function loadDash() {
  const day = $('#dDay').value || ymd(new Date()); $('#dDay').value = day;
  const d = await api.get('/api/dashboard?day=' + day);
  $('#dEntries').textContent = d.entries; $('#dUnique').textContent = d.unique;
  $('#dRate').textContent = d.staff_total ? Math.round(100 * d.unique / d.staff_total) + '%' : '0%';
  $('#dPeak').textContent = d.peak_hour != null ? `${pad(d.peak_hour)}:00` : '-';
  $('#dFirst').textContent = d.first ? `${d.first.name.replace(/^(นางสาว|นาง|นาย)/, '')} ${hm(d.first.ts)}` : '-';
  $('#dUnknown').textContent = d.unknowns;
  $('#dDayLabel').textContent = thDate(new Date(day + 'T00:00:00'));
  const act = d.hourly.map((v, h) => v ? h : null).filter(h => h != null);
  const h0 = Math.min(6, ...act), h1 = Math.max(19, ...act);
  const hrs = d.hourly.slice(h0, h1 + 1);
  bars($('#hourBars'), hrs, hrs.map((_, i) => pad(i + h0)), d.peak_hour != null ? d.peak_hour - h0 : -1);
  bars($('#weekBars'), d.week.map(w => w.n), d.week.map(w => thShort(w.day)), 6);
  $('#todayCount').textContent = `${d.people_today.length} คน`;
  $('#todayTable').innerHTML = `<tr><th></th><th>ชื่อ-สกุล</th><th>ฝ่าย</th><th>เข้าครั้งแรก</th><th>ล่าสุด</th><th>จำนวนครั้ง</th></tr>` +
    (d.people_today.map(r => `<tr><td>${r.thumb ? `<img class="snap" src="${faceUrl(r.thumb)}">` : ''}</td><td><b>${esc(r.name)}</b></td>
      <td>${deptEmoji(r.dept)} ${esc(r.dept)}</td><td>${hm(r.first)}</td><td>${hm(r.last)}</td><td><span class="badge">${r.n} ครั้ง</span></td></tr>`).join('')
     || `<tr><td colspan="6"><div class="empty"><div class="e">📭</div>ไม่มีข้อมูลวันนี้</div></td></tr>`);
  const medals = ['🥇','🥈','🥉'], mx = Math.max(1, ...d.month_top.map(r => r.n));
  $('#leader').innerHTML = d.month_top.map((r, i) => `<div class="lb-row"><div class="rk">${medals[i] || i + 1}</div>
     ${r.thumb ? `<img class="avatar" src="${faceUrl(r.thumb)}">` : `<div class="avatar"></div>`}
     <div style="flex:1;min-width:0"><div style="font-weight:600;font-size:14px">${esc(r.name)}</div>
     <div class="bar" style="width:${100*r.n/mx}%"></div></div><b style="color:var(--o2)">${r.n}</b></div>`).join('')
     || '<div class="empty"><div class="e">🏆</div>ยังไม่มีข้อมูลเดือนนี้</div>';
  const dm = Math.max(1, ...d.depts.map(r => r.n));
  $('#deptBars').innerHTML = d.depts.map((r, i) => `<div class="dept-row"><span>${deptEmoji(r.dept)} ${esc(r.dept || '-')}</span>
     <div class="track"><i style="width:${100*r.n/dm}%;background:${DEPT_COLORS[i % DEPT_COLORS.length]}"></i></div><b>${r.n}</b></div>`).join('')
     || '<div class="empty">—</div>';
  const mm = Math.max(1, ...(d.moods || []).map(r => r.n));
  $('#happyAvg').textContent = d.happy_avg != null ? `ความสุขเฉลี่ย ${d.happy_avg}%` : '';
  $('#moodBars').innerHTML = (d.moods || []).map(r => `<div class="dept-row"><span>${esc(r.emotion)}</span>
     <div class="track"><i style="width:${100*r.n/mm}%;background:linear-gradient(90deg,#FBBF24,#F26522)"></i></div><b>${r.n}</b></div>`).join('')
     || '<div class="empty"><div class="e">😊</div>ยังไม่มีข้อมูลอารมณ์วันนี้</div>';
}
$('#dDay').onchange = loadDash;
$('#dToday').onclick = () => { $('#dDay').value = ymd(new Date()); loadDash(); };
const shiftDay = n => { const d = new Date(($('#dDay').value || ymd(new Date())) + 'T00:00:00'); d.setDate(d.getDate() + n); $('#dDay').value = ymd(d); loadDash(); };
$('#dPrev').onclick = () => shiftDay(-1); $('#dNext').onclick = () => shiftDay(1);

/* ================================================================== people */
let pDept = '', pSort = 'dept';
async function loadPeople() {
  PERSONS = await api.get('/api/persons');
  const depts = [...new Set(PERSONS.map(p => p.dept))];
  $('#pDepts').innerHTML = [`<button class="fchip ${!pDept ? 'on' : ''}" data-d="">🌈 ทั้งหมด (${PERSONS.length})</button>`]
    .concat(depts.map(d => `<button class="fchip ${pDept === d ? 'on' : ''}" data-d="${esc(d)}">${deptEmoji(d)} ${esc(d)} (${PERSONS.filter(p => p.dept === d).length})</button>`)).join('');
  $$('#pDepts .fchip').forEach(b => b.onclick = () => { pDept = b.dataset.d; loadPeople(); });
  renderPeople();
}
function renderPeople() {
  const q = $('#pSearch').value.trim();
  let list = PERSONS.filter(p => (!pDept || p.dept === pDept) && (!q || p.name.includes(q) || (p.klass || '') === q || (p.subtitle || '').includes(q)));
  if (pSort === 'today') list.sort((a, b) => b.today - a.today || b.total - a.total);
  else if (pSort === 'total') list.sort((a, b) => b.total - a.total);
  else if (pSort === 'name') list.sort((a, b) => a.name.replace(/^(นางสาว|นาง|นาย)/, '').localeCompare(b.name.replace(/^(นางสาว|นาง|นาย)/, ''), 'th'));
  $('#pCount').textContent = list.length;
  const MAX = 400, more = list.length - MAX;      // thousands of students: draw the first 400, search for the rest
  if (more > 0) list = list.slice(0, MAX);
  $('#people').innerHTML = (more > 0 ? `<div class="small muted" style="grid-column:1/-1">แสดง ${MAX} คนแรก จาก ${MAX + more} คน · พิมพ์ชื่อหรือห้อง (เช่น ม.1/2) ในช่องค้นหา</div>` : '') + list.map(p => `<div class="pcard ${p.enabled === false ? 'off' : ''}" data-pid="${esc(p.pid)}">
    <div class="ph">${p.thumb ? `<img loading="lazy" src="${faceUrl(p.thumb)}">` : `<div class="ini">${initials(p.name)}</div>`}
      <div class="tag">${!p.faces ? '<span class="badge r">⚠️ ไม่พบใบหน้า</span>' : ''}${p.outliers?.length ? '<span class="badge y">🧐 รูปแปลก</span>' : ''}${p.enabled === false ? '<span class="badge">⏸️ ปิด</span>' : ''}</div>
      ${p.today ? `<div class="today">🚪 วันนี้ ${p.today}</div>` : ''}</div>
    <div class="bd"><div class="nm">${esc(p.name)}</div><div class="dp">${p.subtitle ? esc(p.subtitle) : `${deptEmoji(p.dept)} ${esc(p.dept)}`}</div>
      <div class="st"><span>🖼️ ${p.faces}/${p.photos}</span><span>🏆 ${p.total} ครั้ง</span>${p.last ? `<span>🕒 ${new Date(p.last*1000).toLocaleDateString('th-TH',{day:'numeric',month:'short'})}</span>` : ''}</div></div></div>`).join('')
    || '<div class="empty" style="grid-column:1/-1"><div class="e">🔍</div>ไม่พบบุคลากร — ลองกด 🔄 ซิงก์จาก Drive</div>';
  $$('#people .pcard').forEach(c => c.onclick = () => personModal(c.dataset.pid));
}
$('#pSearch').oninput = renderPeople;
$$('#pSort button').forEach(b => b.onclick = () => { pSort = b.dataset.s; $$('#pSort button').forEach(x => x.classList.toggle('on', x === b)); renderPeople(); });
async function personModal(pid) {
  const d = await api.get('/api/persons/' + encodeURIComponent(pid));
  const p = d.person;
  const photos = d.photos.map(m => `<div class="pg" title="${esc(m.file)}">${m.thumb ? `<img loading="lazy" src="${faceUrl(m.thumb)}">` : '<div class="ini" style="display:flex;align-items:center;justify-content:center;height:100%">🚫</div>'}
      <span class="flag">${!m.has_emb ? '⚠️' : m.outlier ? '🧐' : m.id.startsWith('cam:') ? '📷' : ''}</span></div>`).join('');
  const evs = d.events.slice(0, 30).map(e => `<tr><td>${new Date(e.ts*1000).toLocaleDateString('th-TH',{day:'numeric',month:'short',year:'2-digit'})}</td><td>${hms(e.ts)}</td>
      <td>${e.count_today}</td><td>${e.score ? (e.score*100).toFixed(0) + '%' : '✋'}</td><td>${esc(e.emotion || '-')}</td><td>${e.snapshot ? `<img class="snap" src="${snapUrl(e.snapshot)}">` : ''}</td></tr>`).join('');
  const pr = modal(`${deptEmoji(p.dept)} ${esc(p.name)}`, `
    <div class="row" style="align-items:flex-start;gap:18px">
      ${p.thumb ? `<img src="${faceUrl(p.thumb)}" style="width:150px;height:150px;border-radius:20px;object-fit:cover">` : ''}
      <div style="flex:1">
        <div class="row" style="gap:6px"><span class="badge">${esc(p.dept)}</span>${p.code ? `<span class="badge b">รหัส ${esc(p.code)}</span>` : ''}
          <span class="badge g">ใช้ได้ ${p.faces}/${p.photos} รูป</span></div>
        <div class="kpis" style="margin-top:12px"><div class="kpi k1"><div class="v">${d.events.filter(e => e.day === ymd(new Date())).length}</div><div class="l">วันนี้</div></div>
          <div class="kpi k3"><div class="v">${d.events.length}</div><div class="l">สะสมทั้งหมด</div></div></div>
        <div class="row" style="margin-top:12px">
          <button class="btn sm pri" data-a="enroll">📸 เพิ่มใบหน้าจากกล้อง</button>
          <button class="btn sm" data-a="upload">📤 เพิ่มรูปจากไฟล์</button>
          <button class="btn sm" data-a="manual">✋ บันทึกเข้า</button>
          <button class="btn sm ghost" data-a="toggle">${p.enabled === false ? '▶️ เปิดการจดจำ' : '⏸️ ปิดการจดจำ'}</button>
          <button class="btn sm ghost" data-a="resetcam">♻️ ล้างภาพจากกล้อง</button></div>
      </div></div>
    ${p.outliers?.length ? `<p class="small" style="color:#B45309">🧐 รูปที่อาจไม่ใช่บุคคลนี้ (ระบบไม่นำไปใช้): ${p.outliers.map(esc).join(', ')}</p>` : ''}
    ${p.no_face?.length ? `<p class="small" style="color:#DC2626">⚠️ ไม่พบใบหน้าในรูป: ${p.no_face.map(esc).join(', ')}</p>` : ''}
    <h4>🖼️ รูปที่ใช้เรียนรู้</h4><div class="photo-grid">${photos}</div>
    <h4>📜 ประวัติล่าสุด</h4><div class="tbl-wrap" style="max-height:260px"><table class="t"><tr><th>วันที่</th><th>เวลา</th><th>ครั้งที่</th><th>มั่นใจ</th><th>อารมณ์</th><th>ภาพ</th></tr>${evs || '<tr><td colspan=6 class="muted">ยังไม่มีประวัติ</td></tr>'}</table></div>`);
  const bg = modal.last;
  $$('[data-a]', bg).forEach(b => b.onclick = async () => {
    const a = b.dataset.a;
    if (a === 'enroll') { bg._close(); enrollDialog(pid); }
    if (a === 'upload') { bg._close(); uploadDialog(pid); }
    if (a === 'manual') { const ev = await api.post('/api/events/manual', {pid}); bg._close(); toast('✋', 'บันทึกเข้าแล้ว', esc(ev.name), 'ok'); }
    if (a === 'toggle') { await api.post(`/api/persons/${encodeURIComponent(pid)}/enabled`, {enabled: p.enabled === false}); bg._close(); loadPeople(); toast('👌', 'อัปเดตแล้ว'); }
    if (a === 'resetcam') { if (await confirmBox('♻️', 'ล้างภาพจากกล้อง?', 'ลบใบหน้าที่ลงทะเบียน/เรียนรู้จากกล้องของบุคคลนี้', 'ล้าง', true)) {
      await api.post(`/api/persons/${encodeURIComponent(pid)}/reset_camera`); toast('🧹', 'ล้างเรียบร้อย'); loadPeople(); } }
  });
  await pr;
}
$('#btnNewPerson').onclick = () => enrollDialog();

/* ================================================================== history */
async function loadHistory() {
  if (!$('#hFrom').value) { const d = new Date(); $('#hTo').value = ymd(d); d.setDate(d.getDate() - 6); $('#hFrom').value = ymd(d); }
  if ($('#hPerson').options.length < 2) {
    if (!PERSONS.length) PERSONS = await api.get('/api/persons');
    $('#hPerson').innerHTML = '<option value="">👥 ทุกคน</option>' + personOptions();
  }
  const qs = `since=${$('#hFrom').value}&until=${$('#hTo').value}${$('#hPerson').value ? '&pid=' + encodeURIComponent($('#hPerson').value) : ''}`;
  const evs = await api.get('/api/events?limit=3000&' + qs);
  $('#hCount').textContent = `${evs.length} รายการ`;
  $('#hTable').innerHTML = `<tr><th>ภาพ</th><th>วันที่</th><th>เวลา</th><th>ชื่อ-สกุล</th><th>ฝ่าย</th><th>ครั้งที่ (วัน)</th><th>มั่นใจ</th><th>อารมณ์</th><th></th></tr>` +
    (evs.map(e => `<tr><td>${e.snapshot ? `<img class="snap" src="${snapUrl(e.snapshot)}" data-big="${snapUrl(e.snapshot)}">` : '✋'}</td>
      <td>${thShort(e.day)}</td><td>${hms(e.ts)}</td><td><b>${esc(e.name)}</b></td><td>${deptEmoji(e.dept)} ${esc(e.dept)}</td>
      <td><span class="badge">${e.count_today}</span></td><td>${e.score ? `<span class="badge ${e.score > .5 ? 'g' : 'y'}">${(e.score*100).toFixed(0)}%</span>` : '<span class="badge b">ด้วยมือ</span>'}</td>
      <td>${e.emotion ? esc(e.emotion) : '<span class="muted">-</span>'}</td>
      <td><button class="btn sm danger" data-del="${e.id}">🗑️</button></td></tr>`).join('') || '<tr><td colspan=9><div class="empty"><div class="e">📭</div>ไม่มีข้อมูล</div></td></tr>');
  $$('[data-del]').forEach(b => b.onclick = async () => {
    if (await confirmBox('🗑️', 'ลบรายการนี้?', 'ใช้กรณีระบบนับผิด รายการจะถูกลบถาวร', 'ลบ', true)) { await api.del('/api/events/' + b.dataset.del); loadHistory(); loadToday(); toast('🗑️', 'ลบแล้ว'); }
  });
  $$('[data-big]').forEach(i => i.onclick = () => modal('📸 ภาพขณะเข้าห้อง', `<img src="${i.dataset.big}" style="width:100%;border-radius:16px">`));
  const unk = await api.get('/api/unknowns');
  $('#unkGrid').innerHTML = unk.slice(0, 60).map(u => `<div class="pg" title="${new Date(u.ts*1000).toLocaleString('th-TH')}">${u.snapshot ? `<img src="${snapUrl(u.snapshot)}">` : '❓'}<span class="flag">${thShort(u.day)} ${hm(u.ts)}</span></div>`).join('')
    || '<div class="empty"><div class="e">😇</div>ยังไม่พบคนแปลกหน้า</div>';
}
$('#hLoad').onclick = loadHistory;
$('#hCsv').onclick = () => location.href = `/api/export.csv?since=${$('#hFrom').value}&until=${$('#hTo').value}`;
$('#hCsvSum').onclick = () => location.href = `/api/export.csv?summary=true&since=${$('#hFrom').value}&until=${$('#hTo').value}`;
$('#hPrint').onclick = () => window.print();

/* ================================================================== insight */
async function loadInsight() {
  const d = await api.get('/api/insights');
  const sec = (e, t, items, f) => `<h4>${e} ${t} <span class="badge ${items.length ? 'y' : 'g'}">${items.length}</span></h4>` +
    (items.length ? `<ul class="small">${items.map(f).join('')}</ul>` : '<p class="small muted">✅ ไม่มีปัญหา</p>');
  $('#insight').innerHTML = `<div class="kpis" style="grid-template-columns:repeat(3,1fr)">
      <div class="kpi k1"><div class="v">${d.stats.persons}</div><div class="l">บุคลากร</div></div>
      <div class="kpi k2"><div class="v">${d.stats.embeddings}</div><div class="l">ลายเซ็นใบหน้า</div></div>
      <div class="kpi k4"><div class="v">${d.stats.adaptive}</div><div class="l">เรียนรู้เพิ่มจากกล้อง</div></div></div>` +
    sec('🚫', 'บุคลากรที่ยังไม่มีใบหน้าที่ใช้ได้', d.zero_face, x => `<li>${esc(x.name)} — แนะนำ 📸 ลงทะเบียนจากกล้อง</li>`) +
    sec('⚠️', 'รูปที่หาใบหน้าไม่เจอ', d.no_face, x => `<li><b>${esc(x.name)}</b>: ${x.files.map(esc).join(', ')}</li>`) +
    sec('🧐', 'รูปที่อาจใส่ชื่อผิดคน', d.outliers, x => `<li><b>${esc(x.name)}</b>: ${x.files.map(esc).join(', ')}</li>`) +
    sec('👯', 'คู่ที่หน้าคล้ายกันมาก (ระวังสับสน/ชื่อซ้ำ)', d.similar, x => `<li>${esc(x.a_name)} ↔ ${esc(x.b_name)} <span class="badge y">${(x.sim*100).toFixed(0)}%</span></li>`);
}
$('#insReload').onclick = loadInsight;
const drop = $('#drop');
drop.onclick = () => $('#dropFile').click();
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); if (e.dataTransfer.files[0]) identify(e.dataTransfer.files[0]); };
$('#dropFile').onchange = e => e.target.files[0] && identify(e.target.files[0]);
async function identify(file) {
  $('#idResult').innerHTML = '⏳ กำลังวิเคราะห์ ...';
  let r;
  try {
    const resp = await authFetch('/api/identify', {method: 'POST', body: file});
    if (!resp.ok) throw new Error(await errText(resp));
    r = await resp.json();
  } catch (e) { $('#idResult').innerHTML = `<p style="color:var(--red)">❌ ${esc(e.message)}</p>`; return; }
  const url = URL.createObjectURL(file);
  const boxes = r.faces.map(f => {
    const m = f.matches[0], ok = m && m.score >= r.threshold;
    const [x1, y1, x2, y2] = f.bbox;
    return `<div class="bx" style="left:${100*x1/r.w}%;top:${100*y1/r.h}%;width:${100*(x2-x1)/r.w}%;height:${100*(y2-y1)/r.h}%;border-color:${ok ? '#16A34A' : '#DC2626'}">
      <span style="background:${ok ? '#16A34A' : '#DC2626'}">${ok ? '✅ ' + esc(m.name) : '❓ ไม่รู้จัก'}</span></div>`;
  }).join('');
  const list = r.faces.map((f, i) => `<div class="card" style="padding:10px;margin-top:8px"><b>ใบหน้า #${i + 1}</b> ${f.matches.map((m, j) =>
    `<div class="row small" style="margin-top:4px">${m.thumb ? `<img class="snap" src="${faceUrl(m.thumb)}">` : ''} ${j === 0 ? '🥇' : j === 1 ? '🥈' : '🥉'} ${esc(m.name)}
      <span class="badge ${m.score >= r.threshold ? 'g' : 'r'}">${(m.score*100).toFixed(1)}%</span></div>`).join('')}</div>`).join('');
  $('#idResult').innerHTML = `<div class="idres"><img src="${url}">${boxes}</div>${list || '<p>😶 ไม่พบใบหน้าในรูป</p>'}`;
}

/* ================================================================== settings */
function fillSettings() {
  $$('#page-settings [data-k]').forEach(el => {
    const v = CFG[el.dataset.k];
    if (el.type === 'checkbox') el.checked = !!v; else el.value = v ?? '';
    const lab = $('#v_' + el.dataset.k); if (lab) lab.textContent = v;
  });
  segSet('#sImportMode', CFG.import_mode || 'public'); segSet('#sCamMode', CFG.camera_mode); segSet('#sModel', CFG.rec_model); segSet('#sDet', String(CFG.det_size));
  modeVis();
  $('#lnkSheet').href = CFG.sheet_url || '#';
  $('#photoDir').textContent = CFG.photo_dir || '-';
  const sec = STATUS.second || {};
  $('#secondHint').textContent = CFG.rec_model !== 'accurate' ? 'ใช้ได้เมื่อเลือกโมเดลแม่นยำสูง'
    : CFG.second_model === false ? 'ปิดอยู่ · ใช้ ArcFace ตัวเดียว'
    : sec.on ? `✅ ทำงานร่วมกันอยู่ · วิเคราะห์รูปด้วยโมเดลที่สองแล้ว ${STATUS.gallery.second || 0}/${STATUS.gallery.embeddings} ลายเซ็น`
    : '⏳ กำลังดาวน์โหลดหรือเตรียมโมเดลที่สอง (304 MB ครั้งเดียว) · ระหว่างนี้ใช้ ArcFace ตัวเดียว';
  $('#emoHint').textContent = STATUS.emotion_ready ? '✅ โมเดลอารมณ์พร้อมใช้งาน · เป็นการประเมินจากสีหน้าเท่านั้น' : '⏳ ยังไม่มีโมเดลอารมณ์ (ระบบกำลังดาวน์โหลด ต้องใช้อินเทอร์เน็ตครั้งแรก)';
  const s = STATUS.sheet || {};
  $('#sheetStatus').innerHTML = `📬 ส่งแล้ว ${s.sent || 0} · รอส่ง ${s.pending || 0} · ล้มเหลว ${s.failed || 0}${s.last_error ? `<br>⚠️ ${esc(s.last_error)}` : ''}`;
  const sy = STATUS.sync || {};
  $('#syncMsg').textContent = sy.message || 'พร้อม';
  $('#rosterUrls').value = (CFG.roster_urls || []).join('\n');
  loadRoster();
}
function segSet(id, v) { $$(id + ' button').forEach(b => b.classList.toggle('on', b.dataset.v === v)); }
function segGet(id) { return $(id + ' button.on')?.dataset.v; }
['#sImportMode', '#sCamMode', '#sModel', '#sDet'].forEach(id => $$(id + ' button').forEach(b => b.onclick = () => { segSet(id, b.dataset.v); modeVis(); }));
function modeVis() {
  const m = segGet('#sImportMode'), c = segGet('#sCamMode');
  $$('[data-mode]').forEach(el => el.classList.toggle('hidden', !el.dataset.mode.split(' ').includes(m)));
  $$('[data-cam]').forEach(el => el.classList.toggle('hidden', el.dataset.cam !== c));
}
$$('#page-settings input[type=range]').forEach(r => r.oninput = () => { const l = $('#v_' + r.dataset.k); if (l) l.textContent = r.value; });
function collectSettings() {
  const b = {};
  $$('#page-settings [data-k]').forEach(el => {
    const k = el.dataset.k;
    b[k] = el.type === 'checkbox' ? el.checked : (el.type === 'number' || el.type === 'range') ? Number(el.value) : el.value;
  });
  b.roster_urls = $('#rosterUrls').value.split(/\s+/).filter(u => u.startsWith('http'));
  b.import_mode = segGet('#sImportMode'); b.camera_mode = segGet('#sCamMode'); b.rec_model = segGet('#sModel'); b.det_size = Number(segGet('#sDet'));
  return b;
}
async function saveSettings(quiet) {
  const b = collectSettings();
  if (b.rec_model !== CFG.rec_model && !(await confirmBox('🧠', 'เปลี่ยนโมเดล AI?', 'ระบบจะวิเคราะห์รูปบุคลากรทั้งหมดใหม่ อาจใช้เวลาหลายนาที', 'เปลี่ยนเลย'))) b.rec_model = CFG.rec_model;
  const r = await api.post('/api/config', b); CFG = r.config;
  if (!quiet) toast('💾', 'บันทึกการตั้งค่าแล้ว', '', 'ok');
  await refreshStatus();
}
$('#btnSave').onclick = () => saveSettings();
async function startSync(download) {
  if (PAGE === 'settings') await saveSettings(true);
  const r = await api.post('/api/sync?download=' + download);
  if (!r.ok) toast('⏳', r.message, '', 'warn');
  else toast(download ? '☁️' : '🔄', download ? 'เริ่มนำเข้ารูปจาก Google Drive' : 'เริ่มสแกนโฟลเดอร์รูป', 'ดูความคืบหน้าที่ ⚙️ ตั้งค่า', 'ok');
}
$('#btnSync').onclick = () => startSync(false);
$('#btnSync2').onclick = () => startSync(false);
$('#btnImport').onclick = () => startSync(true);
$('#btnOpenFolder').onclick = async () => {
  const r = await api.post('/api/photos/open');
  r.ok ? toast('📂', 'เปิดโฟลเดอร์แล้ว', esc(r.path), 'ok') : toast('📂', 'ตำแหน่งโฟลเดอร์', esc(r.path), 'warn', 9000);
};
$('#btnUpload').onclick = () => uploadDialog();
$('#btnUpload2').onclick = () => uploadDialog();
async function uploadDialog(pid) {
  const p = PERSONS.find(x => x.pid === pid);
  const depts = [...new Set(PERSONS.map(x => x.dept).filter(Boolean))];
  const body = `<p class="small muted" style="margin-top:0">รูปจะถูกบันทึกลงโฟลเดอร์ต้นฉบับในเครื่อง แล้ววิเคราะห์ทันที 🧠 · ใช้รูปหน้าตรง ชัด เห็นใบหน้าเต็ม</p>
    <div class="field"><label>ชื่อ-สกุล (ตามรูปแบบไฟล์ เช่น 0301นางสาวใจดี  มีสุข)</label><input type="text" id="upName" value="${esc(p ? (p.code || '') + p.name : '')}"></div>
    <div class="field"><label>กลุ่มสาระ/ฝ่าย (= โฟลเดอร์ย่อย)</label><input type="text" id="upDept" list="upDepts" value="${esc(p ? p.dept : '')}">
      <datalist id="upDepts">${depts.map(d => `<option value="${esc(d)}">`).join('')}</datalist></div>
    <div class="drop" id="upDrop" style="padding:22px">🖼️ ลากรูปมาวาง หรือคลิกเพื่อเลือก (เลือกได้หลายรูป)<input type="file" id="upFile" accept="image/*" multiple hidden></div>
    <div id="upList" class="small" style="margin-top:8px"></div>`;
  const pr = modal(p ? `📤 เพิ่มรูปของ ${esc(p.name)}` : '📤 เพิ่มรูปบุคลากร', body,
    [{label:'ปิด', cls:'ghost', value:null}, {label:'💾 บันทึกรูป', cls:'pri', value:'ok', keep: true}]);
  const bg = modal.last; let files = [];
  const show = () => $('#upList', bg).innerHTML = files.map(f => `📄 ${esc(f.name)}`).join('<br>');
  const dz = $('#upDrop', bg), fi = $('#upFile', bg);
  dz.onclick = () => fi.click(); fi.onchange = () => { files = [...fi.files]; show(); };
  dz.ondragover = e => { e.preventDefault(); dz.classList.add('over'); }; dz.ondragleave = () => dz.classList.remove('over');
  dz.ondrop = e => { e.preventDefault(); dz.classList.remove('over'); files = [...e.dataTransfer.files].filter(f => f.type.startsWith('image/')); show(); };
  const okBtn = [...bg.querySelectorAll('button')].find(b => b.textContent.includes('บันทึกรูป'));
  okBtn.onclick = async () => {
    const name = $('#upName', bg).value.trim(), dept = $('#upDept', bg).value.trim();
    if (!name || !files.length) { toast('✍️', 'กรุณาใส่ชื่อและเลือกรูป', '', 'warn'); return; }
    okBtn.disabled = true; let ok = 0;
    for (const f of files) {
      const r = await (await authFetch(`/api/photos/upload?name=${encodeURIComponent(name)}&dept=${encodeURIComponent(dept)}`, {method: 'POST', body: f})).json();
      if (r.ok) ok++; else toast('😶', esc(f.name), esc(r.message || r.detail || 'ผิดพลาด'), 'err', 7000);
    }
    okBtn.disabled = false;
    if (ok) { toast('🎉', `บันทึกรูปแล้ว ${ok} รูป`, 'กำลังวิเคราะห์ใบหน้า ...', 'ok'); bg._close(null); }
  };
  await pr;
}
$('#btnScanCam').onclick = async () => { toast('🔍', 'กำลังค้นหากล้อง ...'); const r = await api.get('/api/cameras');
  toast(r.cameras.length ? '📷' : '😢', r.cameras.length ? `พบกล้องหมายเลข ${r.cameras.join(', ')}` : 'ไม่พบกล้อง USB', '', r.cameras.length ? 'ok' : 'warn'); };
$('#btnSheetTest').onclick = async () => { await saveSettings(true); const r = await api.post('/api/sheet/test');
  r.ok ? toast('📗', 'เชื่อมต่อ Google Sheet สำเร็จ', esc(r.result.sheet || ''), 'ok') : toast('❌', 'เชื่อมต่อไม่สำเร็จ', esc(r.message), 'err', 8000); };
$('#btnRoster').onclick = async () => { const r = await api.post('/api/sheet/roster'); r.ok ? toast('📤', 'ส่งรายชื่อแล้ว', '', 'ok') : toast('❌', 'ส่งไม่สำเร็จ', esc(r.message), 'err'); };
$('#btnResetAdaptive').onclick = async () => { if (await confirmBox('♻️', 'ล้างข้อมูลที่เรียนรู้เพิ่ม?', 'ระบบจะกลับไปใช้เฉพาะรูปจาก Drive และกล้องที่ลงทะเบียน', 'ล้าง', true)) { await api.post('/api/adaptive/reset'); toast('🧹', 'ล้างแล้ว'); } };
$('#btnTestWelcome').onclick = () => {
  const p = PERSONS[Math.random() * PERSONS.length | 0] || {name: 'คุณครูทดสอบ ใจดี', dept: 'กลุ่มงานบริหารทั่วไป'};
  onEvent({type: 'entry', name: p.name, dept: p.dept, thumb: p.thumb, ts: Date.now()/1000, count_today: 1 + (Math.random()*3|0), count_total: 12, score: .72, first_of_day: true, demo: true, pid: '__demo', day: ''});
};


/* ================================================================== v1.4 scan mode menu */
const MODE_TH = {activity: '📋 เช็คชื่อกิจกรรม', room: '🚪 ใครเข้าห้องบ้าง', smile: '😊 วันนี้คุณยิ้มหรือยัง?'};
function applyMode() {
  const m = CFG.scan_mode || 'room';
  $$('#modeBar button').forEach(b => b.classList.toggle('on', b.dataset.m === m));
  $$('[data-side]').forEach(el => el.classList.toggle('hidden', el.dataset.side !== m));
  $('#hudMode').textContent = $('#fsMode').textContent = modeTitle(m);
  if (applyMode.last && applyMode.last !== m) { clearTimeout(welcomeTimer); $('#welcome').classList.remove('show'); speechSynthesis?.cancel(); }
  applyMode.last = m;
  stageHint(); fsKpi();
  if (m === 'activity') loadSessionPanel();
  if (m === 'smile') loadSmiles();
}
$$('#modeBar button').forEach(b => b.onclick = async () => {
  try {
    const r = await api.post('/api/mode', {mode: b.dataset.m});
    CFG.scan_mode = r.mode; applyMode();
    const t = modeTitle(r.mode), sp = t.indexOf(' ');
    toast(t.slice(0, sp), 'เปลี่ยนเป็น ' + t.slice(sp + 1), r.mode === 'activity' ? 'เลือกกิจกรรมและห้อง แล้วกด ▶️ เริ่มเช็คชื่อ' : '', 'ok');
  } catch (e) { toast('🔒', 'เปลี่ยนโหมดไม่ได้', esc(e.message), 'err'); }
});

/* ---- 1. activity check-in */
let SESSION = null, actTab = 'present';
$$('#actTab button').forEach(b => b.onclick = () => { actTab = b.dataset.v; segSet('#actTab', actTab); renderSession(); });
async function loadSessionPanel() {
  const r = await api.get('/api/session').catch(() => null);
  if (!r) return;
  SESSION = r.session;
  $('#classList').innerHTML = [...new Set(r.classes.map(c => c.split('/')[0]))].concat(r.classes).map(c => `<option value="${esc(c)}">`).join('');
  renderSession();
}
function renderSession() {
  const run = !!SESSION;
  $('#actForm').classList.toggle('hidden', run); $('#actRun').classList.toggle('hidden', !run);
  stageHint(); fsKpi();
  if (!run) return;
  const att = SESSION.attendance || [], absent = SESSION.absent || [], exp = SESSION.expected || 0;
  $('#actName').textContent = `📋 ${SESSION.kind || ''}${SESSION.title ? ' · ' + SESSION.title : ''}`;
  $('#actInfo').textContent = `เริ่ม ${hm(SESSION.started)} น.` + (SESSION.classes?.length ? ` · ชั้น ${SESSION.classes.join(', ')} (${exp} คน)` : ' · ทุกคนที่กล้องเห็น');
  $('#actPresent').textContent = att.length;
  $('#actAbsent').textContent = exp ? absent.length : '-';
  $('#actBar').style.width = exp ? `${Math.min(100, 100 * (exp - absent.length) / exp)}%` : '0%';
  const item = (a, ab) => `<div class="feed-item ${ab ? 'absent' : ''}" data-pid="${esc(a.pid)}" data-name="${esc(a.name)}" data-klass="${esc(a.klass || '')}" data-no="${esc(a.no || '')}">
      ${a.thumb ? `<img loading="lazy" src="${faceUrl(a.thumb)}">` : `<div class="avatar" style="display:flex;align-items:center;justify-content:center;font-size:20px">${initials(bareName(a.name))}</div>`}
      <div style="min-width:0"><div class="n">${a.no ? `<span class="muted">${esc(a.no)}.</span> ` : ''}${esc(a.name)}</div>
        <div class="s">${a.klass ? '🎒 ' + esc(a.klass) : esc(a.dept || '')}${ab ? (a.has_face ? '' : ' · ⚠️ ยังไม่มีรูป') : ` · 🕒 ${hm(a.ts)}${a.manual ? ' · ✋' : ''}`}</div></div>
      <div class="tick">${ab ? '✋ แตะเพื่อเช็คเอง' : '✅'}</div></div>`;
  const list = actTab === 'present' ? [...att].reverse().map(a => item(a, false)) : absent.map(a => item(a, true));
  $('#actList').innerHTML = list.join('') || `<div class="empty"><div class="e">${actTab === 'present' ? '👀' : '🎉'}</div>${actTab === 'present' ? 'ให้ทุกคนมองกล้องสักครู่' : exp ? 'มาครบทุกคนแล้ว!' : 'ไม่ได้ระบุห้อง จึงไม่มีรายชื่อที่ต้องมา'}</div>`;
  $$('#actList .feed-item:not(.absent)').forEach(el => el.onclick = async () => {
    if (!(await confirmBox('↩️', 'ยกเลิกการเช็คชื่อคนนี้?', `${esc(el.dataset.name)} ${esc(el.dataset.klass)}<br><span class="small muted">ใช้เมื่อระบบหรือผู้ใช้เช็คชื่อผิดคน · จะกลับไปอยู่ในรายชื่อ "ยังไม่พบ"</span>`, 'ยกเลิกเช็คชื่อ', true))) return;
    try { const r = await api.post('/api/session/manual', {pid: el.dataset.pid, remove: true}); SESSION = r.session; renderSession(); }
    catch (e) { toast('❌', 'ทำไม่ได้', esc(e.message), 'err'); }
  });
  $$('#actList .feed-item.absent').forEach(el => el.onclick = async () => {
    if (!(await confirmBox('✋', 'เช็คชื่อด้วยตนเอง?', `${esc(el.dataset.name)} ${esc(el.dataset.klass)}`, '✅ มาแล้ว'))) return;
    const r = await api.post('/api/session/manual', {pid: el.dataset.pid, name: el.dataset.name, klass: el.dataset.klass, no: el.dataset.no});
    SESSION = r.session; renderSession();
  });
}
$('#actStart').onclick = async () => {
  // "ม. 1/2" / "ม 1/2" / "ม1/2" -> "ม.1/2" before splitting on commas and spaces
  const classes = $('#actClasses').value.replace(/ม\.?\s*(?=\d)/g, 'ม.').split(/[,\s]+/).filter(c => /\d/.test(c));
  try {
    const r = await api.post('/api/session/start', {kind: segGet('#actKind'), title: $('#actTitle').value.trim(), classes});
    SESSION = r.session; actTab = 'present'; segSet('#actTab', 'present'); renderSession(); chime('ok');
    toast('📋', 'เริ่มเช็คชื่อแล้ว', 'ให้นักเรียนหันหน้าเข้าหากล้อง ระบบจะเช็คชื่อให้อัตโนมัติ', 'ok');
  } catch (e) { toast('❌', 'เริ่มเช็คชื่อไม่ได้', esc(e.message), 'err'); }
};
$('#actStop').onclick = async () => {
  if (!(await confirmBox('⏹️', 'จบการเช็คชื่อ?', `มาแล้ว ${SESSION?.attendance?.length || 0} คน · ดาวน์โหลด CSV ได้ทั้งก่อนและหลังจบ`, 'จบเลย'))) return;
  const sid = SESSION.id, r = await api.post('/api/session/stop');
  SESSION = null; renderSession();
  $('#actLast').innerHTML = `ครั้งล่าสุด: มา ${r.session?.present ?? 0} คน · <a href="/api/sessions/${sid}/export.csv">⬇️ ดาวน์โหลด CSV</a>`;
};
$('#actCsv').onclick = () => { if (SESSION) location.href = `/api/sessions/${SESSION.id}/export.csv`; };
let attTimer;
function onAttend(ev) {
  if (!SESSION || ev.session_id !== SESSION.id) return;
  const now = Date.now(); if (now - (onAttend.t || 0) > 350) { onAttend.t = now; chime('ok'); }   // a crowd: one chime, not 30
  tick2(ev, ev.klass ? '🎒 ' + ev.klass : '✅');
  if (CFG.activity_voice) speak(spokenName(ev), true);
  SESSION.attendance = [...(SESSION.attendance || []), ev];
  SESSION.absent = (SESSION.absent || []).filter(a => a.pid !== ev.pid);
  clearTimeout(attTimer); attTimer = setTimeout(renderSession, 250);    // a crowd checks in many at once
}

/* ---- 3. smile */
let SMILES = [];
async function loadSmiles() {
  const r = await api.get('/api/smiles').catch(() => null);
  if (!r) return;
  SMILES = r.smiles; renderSmiles(r); fsKpi();
}
function renderSmiles(r) {
  $('#smCount').textContent = r ? r.count : SMILES.length;
  if (r) $('#smAvg').textContent = r.happy_avg != null ? r.happy_avg + '%' : '-';
  $('#smFeed').innerHTML = SMILES.slice(0, 60).map(e => `<div class="feed-item">${e.snapshot ? `<img src="${snapUrl(e.snapshot)}">` : e.thumb ? `<img src="${faceUrl(e.thumb)}">` : '<div class="avatar"></div>'}
      <div style="min-width:0"><div class="n">${esc(e.name)}</div><div class="s">${e.role === 'student' ? '🎒 ' + esc(e.klass || 'นักเรียน') : esc(e.dept || '')} · 🕒 ${hm(e.ts)}</div></div>
      <div class="c"><b>${e.happy ?? '-'}</b><span>% สุข</span></div></div>`).join('')
    || '<div class="empty"><div class="e">😊</div>ยังไม่มีใครยิ้มให้กล้องวันนี้</div>';
}
function onSmile(ev) {
  const el = $('#welcome'); clearTimeout(welcomeTimer);
  el.className = 'welcome smile';
  el.innerHTML = `<div class="emo">${ev.emo?.emoji || '😄'}</div>
    <div class="pics">${ev.thumb ? `<img src="${faceUrl(ev.thumb)}">` : ''}${ev.snapshot ? `<img class="live" src="${snapUrl(ev.snapshot)}">` : ''}</div>
    <div style="min-width:0"><div class="greet">ยิ้มสวยมาก! 😊</div><div class="nm">${esc(ev.name)}</div>
      <div class="dp">${esc(subtitleOf(ev))}</div>
      ${ev.emo ? `<div class="mood" style="--mc:${ev.emo.color}"><span class="me">${ev.emo.emoji}</span><span>ระดับความสุข</span>
        <span class="hb"><i style="width:${ev.emo.happy}%"></i></span><span class="hp">${ev.emo.happy}%</span></div>` : ''}
      <div class="dp" style="color:#DB2777">${ev.first_today ? `รอยยิ้มที่ ${ev.smiles_today} ของวันนี้ 🌈` : 'ยิ้มอีกแล้ว ใจดีจัง 💛'}</div></div>`;
  requestAnimationFrame(() => el.classList.add('show'));
  welcomeTimer = setTimeout(() => el.classList.remove('show'), 5000);
  chime('first'); if (ev.first_today) confetti(70);
  emojiRain(); tick2(ev, `😄 ${ev.happy ?? ''}%`);
  // smile first, then the name
  speak(`ยิ้มสวยมากค่ะ ${spokenName(ev)}`, true);
  if (ev.first_today) { SMILES.unshift({...ev}); renderSmiles({count: ev.smiles_today, happy_avg: null}); loadSmiles(); }
}

/* ---- roster settings */
async function loadRoster() {
  const r = await api.get('/api/roster').catch(() => null);
  if (!r) return;
  const s = r.stats, l = r.linked;
  $('#rosterStatus').innerHTML = `📚 ในรายชื่อ: นักเรียน <b>${s.students}</b> คน (${s.classes} ห้อง) · บุคลากร <b>${s.staff}</b> คน<br>
    🔗 ใบหน้าในระบบ ${l.persons} คน · จับคู่กับรายชื่อได้ <b>${l.in_roster}</b> คน · เป็นนักเรียน ${l.students} คน` +
    (s.updated ? `<br>🕒 อัปเดต ${new Date(s.updated * 1000).toLocaleString('th-TH')}` : '');
  loadRoster.miss = r.not_in_roster;
}
$('#btnRosterImport').onclick = async () => {
  const urls = $('#rosterUrls').value.split(/\s+/).filter(u => u.startsWith('http'));
  if (!urls.length) { toast('✍️', 'กรุณาวางลิงก์ Google Sheet ก่อน', '', 'warn'); return; }
  toast('⬇️', 'กำลังนำเข้ารายชื่อ ...');
  try {
    const r = await api.post('/api/roster/import', {urls});
    toast('🎉', 'นำเข้ารายชื่อแล้ว', `นักเรียน ${r.students} · บุคลากร ${r.staff} · จับคู่กับใบหน้าได้ ${r.linked.in_roster} คน` +
      (r.errors.length ? `<br>⚠️ ${esc(r.errors.join(' | '))}` : ''), r.errors.length ? 'warn' : 'ok', 9000);
    loadRoster();
  } catch (e) { toast('❌', 'นำเข้าไม่สำเร็จ', esc(e.message), 'err', 12000); }
};
$('#btnRosterUpload').onclick = () => $('#rosterFile').click();
$('#rosterFile').onchange = async () => {
  for (const f of $('#rosterFile').files) {
    const r = await authFetch(`/api/roster/upload?filename=${encodeURIComponent(f.name)}`, {method: 'POST', body: f});
    if (r.ok) { const j = await r.json(); toast('🎉', `นำเข้า ${esc(f.name)}`, `นักเรียน ${j.students} · บุคลากร ${j.staff} · จับคู่กับใบหน้าได้ ${j.linked.in_roster} คน`, 'ok', 8000); }
    else toast('❌', esc(f.name), esc(await errText(r)), 'err', 9000);
  }
  $('#rosterFile').value = ''; loadRoster();
};
$('#btnRosterMiss').onclick = () => {
  const m = loadRoster.miss || [];
  modal('🔎 ใบหน้าที่ยังไม่พบในรายชื่อ', m.length ? `<p class="small muted">ตรวจการสะกดชื่อไฟล์รูปให้ตรงกับในรายชื่อ (ไม่ต้องตรงคำนำหน้า/ช่องว่าง)</p><div class="small" style="columns:2">${m.map(esc).join('<br>')}</div>`
    : '<p>🎉 ทุกใบหน้าจับคู่กับรายชื่อได้แล้ว</p>', [{label: 'ปิด', cls: 'ghost'}]);
};
$('#btnImportStudents').onclick = async () => {
  await saveSettings(true);
  try {
    const r = await api.post('/api/sync/students');
    r.ok ? toast('☁️', 'เริ่มนำเข้ารูปนักเรียน', 'ดูความคืบหน้าด้านบน · หลายพันรูปอาจใช้เวลานาน', 'ok') : toast('⏳', esc(r.message), '', 'warn');
  } catch (e) { toast('❌', 'นำเข้าไม่ได้', esc(e.message), 'err'); }
};


/* ================================================================== v1.6 big camera, full screen, extras */
const stageEl = $('#stage');
function toggleFull(on) {
  const isOn = stageEl.classList.contains('fs');
  on = on ?? !isOn;
  if (on) {
    stageEl.classList.add('fs');
    const req = stageEl.requestFullscreen || stageEl.webkitRequestFullscreen;
    if (req) Promise.resolve(req.call(stageEl)).catch(() => {});    // no API: the page-wide view (.fs) still works
  } else {
    stageEl.classList.remove('fs');
    if (document.fullscreenElement || document.webkitFullscreenElement) (document.exitFullscreen || document.webkitExitFullscreen).call(document)?.catch?.(() => {});
  }
  $('#btnFull').textContent = on ? '✕ ออกจากเต็มจอ' : '⛶ เต็มจอ';
  fsKpi(); wakeLock();
}
$('#btnFull').onclick = () => toggleFull();
['fullscreenchange', 'webkitfullscreenchange'].forEach(ev => document.addEventListener(ev, () => {
  if (!(document.fullscreenElement || document.webkitFullscreenElement) && stageEl.classList.contains('fs')) toggleFull(false);
}));
stageEl.addEventListener('dblclick', () => toggleFull());
function fsKpi() {
  const m = CFG.scan_mode || 'room', box = (v, l) => `<div><b>${v}</b><span>${l}</span></div>`;
  let h = '';
  if (m === 'activity') h = SESSION ? box((SESSION.attendance || []).length, 'มาแล้ว') + (SESSION.expected ? box((SESSION.absent || []).length, 'ยังไม่พบ') : '') : box('–', 'ยังไม่เริ่มเช็คชื่อ');
  else if (m === 'smile') h = box($('#smCount').textContent, 'คนยิ้มวันนี้') + box($('#smAvg').textContent, 'ความสุขเฉลี่ย');
  else h = box($('#kEntries').textContent, 'ครั้งที่เข้าวันนี้') + box($('#kUnique').textContent, 'คน (ไม่ซ้ำ)');
  $('#fsKpi').innerHTML = h;
}
function stageHint() {
  const el = $('#stageHint'), m = CFG.scan_mode;
  let t = '';
  if (STATUS.paused) t = '⏸️ หยุดการจดจำชั่วคราว · กด ▶️ ทำงานต่อ (หรือ Space)';
  else if (m === 'activity' && !SESSION) t = '📋 ยังไม่ได้เริ่มเช็คชื่อ · เลือกกิจกรรมทางขวา แล้วกด ▶️ เริ่มเช็คชื่อ';
  el.textContent = t; el.classList.toggle('hidden', !t);
}
// name ticker at the bottom of the full-screen view
function tick2(ev, extra) {
  const el = $('#ticker'), d = document.createElement('div');
  d.className = 'tk';
  d.innerHTML = `${ev.thumb ? `<img src="${faceUrl(ev.thumb)}">` : ''}<b>${esc(bareName(ev.name))}</b> <small>${esc(extra || '')}</small>`;
  el.prepend(d);
  while (el.children.length > 10) el.lastChild.remove();
}
// sparkles when a face is confirmed, emoji rain when someone smiles
const sparks = [];
function burst(x, y, st) {
  const cols = ['#22C55E', '#FDE047', '#fff', '#F7893F'];
  for (let i = 0; i < 18; i++) { const a = Math.random() * Math.PI * 2, v = 2 + Math.random() * 4;
    sparks.push({x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 2, life: 1, c: cols[i % 4], s: 2 + Math.random() * 3}); }
}
function emojiRain() {
  const W = canvas.width, H = canvas.height, em = ['😄', '😊', '💛', '✨', '🌈', '😁'];
  for (let i = 0; i < 26; i++) sparks.push({x: Math.random() * W, y: H + Math.random() * 120, vx: (Math.random() - .5) * 1.5,
    vy: -(4 + Math.random() * 5), life: 1.6, e: em[i % em.length], s: 26 + Math.random() * 22});
}
function drawSparks() {
  for (let i = sparks.length - 1; i >= 0; i--) {
    const p = sparks[i];
    p.x += p.vx; p.y += p.vy; p.vy += p.e ? 0.02 : 0.15; p.life -= p.e ? 0.012 : 0.03;
    if (p.life <= 0) { sparks.splice(i, 1); continue; }
    ctx.globalAlpha = Math.min(1, p.life);
    if (p.e) { ctx.font = `${p.s}px serif`; ctx.textBaseline = 'middle'; ctx.fillText(p.e, p.x, p.y); }
    else { ctx.fillStyle = p.c; ctx.beginPath(); ctx.arc(p.x, p.y, p.s, 0, 7); ctx.fill(); }
  }
  ctx.globalAlpha = 1;
}
// voice on/off for this screen only
function muteBtn() { $('#btnMute').textContent = MUTED ? '🔇' : '🔊'; }
$('#btnMute').onclick = () => {
  MUTED = !MUTED; localStorage.setItem('fp_mute', MUTED ? '1' : '0'); muteBtn();
  if (MUTED) speechSynthesis?.cancel();
  toast(MUTED ? '🔇' : '🔊', MUTED ? 'ปิดเสียงอ่านชื่อบนจอนี้' : 'เปิดเสียงอ่านชื่อแล้ว');
};
muteBtn();
// save what is on screen (camera + boxes + names) as a picture
$('#btnSnap').onclick = () => {
  const d = new Date(), name = `facepwk_${ymd(d).replace(/-/g, '')}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}.png`;
  canvas.toBlob(b => { if (!b) return; const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000); toast('📸', 'บันทึกภาพแล้ว', esc(name), 'ok'); }, 'image/png');
  stageEl.animate([{filter: 'brightness(2.2)'}, {filter: 'none'}], {duration: 260});
};
// keep the screen awake while the scanner is showing (no sleeping kiosk)
let WL = null;
async function wakeLock() {
  try {
    if (PAGE === 'live' && document.visibilityState === 'visible' && navigator.wakeLock && !WL) {
      WL = await navigator.wakeLock.request('screen'); WL.addEventListener('release', () => { WL = null; });
    }
  } catch (e) { WL = null; }
}
document.addEventListener('visibilitychange', wakeLock);
function showKeys() {
  const rows = [['F / ดับเบิลคลิกภาพ', 'เต็มหน้าจอ / ออก'], ['1 · 2 · 3', 'เช็คชื่อ · เข้าห้อง · ยิ้มหรือยัง'], ['Space', 'หยุดชั่วคราว / ทำงานต่อ'],
    ['V', 'ปิด/เปิดเสียงอ่านชื่อ'], ['P', 'บันทึกภาพหน้าจอกล้อง'], ['F2', 'โหมด Kiosk'], ['?', 'ปุ่มลัดทั้งหมด']];
  modal('⌨️ ปุ่มลัด', `<table class="keys">${rows.map(([k, v]) => `<tr><td><kbd>${k}</kbd></td><td>${v}</td></tr>`).join('')}</table>`, [{label: 'ปิด', cls: 'ghost'}]);
}
$('#lnkKeys').onclick = e => { e.preventDefault(); showKeys(); };
document.body.classList.add('on-live');

/* ================================================================== theme + kiosk */
$('#btnTheme').onclick = async () => { CFG.theme = CFG.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = CFG.theme;
  $('#btnTheme').textContent = CFG.theme === 'dark' ? '☀️' : '🌙'; await api.post('/api/config', {theme: CFG.theme}); };
$('#btnKiosk').onclick = () => {
  document.body.classList.toggle('kiosk'); showPage('live');
  if (document.body.classList.contains('kiosk')) { document.documentElement.requestFullscreen?.().catch(() => {}); toast('🖥️', 'โหมด Kiosk', 'กด Esc เพื่อออก'); }
  else document.exitFullscreen?.().catch(() => {});
};
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement) document.body.classList.remove('kiosk'); });
document.addEventListener('keydown', e => {
  if (e.key === 'F2') { $('#btnKiosk').click(); return; }
  if (e.target.closest('input,textarea,select,[contenteditable]') || e.ctrlKey || e.metaKey || e.altKey || document.querySelector('.modal-bg')) return;
  if (PAGE !== 'live') return;
  const k = e.key.toLowerCase();
  if (k === 'f') toggleFull();
  else if (k === 'escape' && $('#stage').classList.contains('fs') && !document.fullscreenElement) toggleFull(false);
  else if (['1', '2', '3'].includes(k)) $$('#modeBar button:not(.hidden)')[+k - 1]?.click();
  else if (k === ' ') { e.preventDefault(); $('#btnPause').click(); }
  else if (k === 'v') $('#btnMute').click();
  else if (k === 'p') $('#btnSnap').click();
  else if (k === '?') showKeys();
});

/* ================================================================== boot */
(async function boot() {
  await loadSession();
  try { await refreshStatus(); } catch (e) { toast('❌', 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้', esc(e.message), 'err'); }
  connectWS();
  loadToday().catch(() => {});
  // a new day: reload today's lists (checks the date itself, so a sleeping laptop or a slow timer cannot miss it)
  let today = ymd(new Date());
  setInterval(() => { const d = ymd(new Date()); if (d !== today) { today = d; loadToday().catch(() => {}); loadSmiles(); if (PAGE === 'dash') { $('#dDay').value = d; loadDash(); } } }, 30000);
  const [g, e] = greeting();
  setTimeout(() => toast(e, `${g}ค่ะ 😊`, 'ระบบ Face PWK intelligent พร้อมทำงาน', 'ok'), 600);
})();

/* ================================================================== PWK Admin Standard: เข้าสู่ระบบ / บัญชีผู้ใช้ */
let ME = null, SETUP_NEEDED = false;
const ROLE_TH = {staff: 'เจ้าหน้าที่', head: 'หัวหน้ากลุ่ม', admin: 'ผู้ดูแลระบบ'};
const PASSWORD_RULE = '8–64 ตัวอักษร มีทั้งตัวอักษรภาษาอังกฤษและตัวเลข ไม่มีช่องว่าง';
function passwordProblem(pw) {
  if (pw.length < 8 || pw.length > 64) return 'รหัสผ่านต้องมีความยาว 8–64 ตัวอักษร';
  if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return 'รหัสผ่านต้องมีทั้งตัวอักษรภาษาอังกฤษและตัวเลข';
  if (/\s/.test(pw)) return 'รหัสผ่านต้องไม่มีช่องว่าง';
  return '';
}
async function loadSession() {
  try { const s = await (await fetch('/api/auth/session', {credentials: 'same-origin'})).json(); ME = s.user; SETUP_NEEDED = s.setup_needed; }
  catch { ME = null; }
  renderUserBox();
}
function renderUserBox() {
  const box = $('#userBox'); if (!box) return;
  box.innerHTML = ME
    ? `<span class="chip ub-who" title="${esc(ME.username)}">${ME.is_owner ? '👑' : '👤'} <b>${esc(ME.display_name)}</b> <small>${ME.is_owner ? 'Admin424' : ROLE_TH[ME.role]}</small></span>
       <button class="icon-btn" data-ub="pw" title="เปลี่ยนรหัสผ่าน">🔑</button><button class="icon-btn" data-ub="out" title="ออกจากระบบ">🚪</button>`
    : `<button class="btn ghost ub-login" data-ub="in">🔐 เข้าสู่ระบบ</button>`;
}
document.addEventListener('click', async e => {
  const a = e.target.closest('[data-ub]')?.dataset.ub; if (!a) return;
  if (a === 'in') loginDialog();
  if (a === 'pw') changePassword();
  if (a === 'out') { await fetch('/api/auth/logout', {method: 'POST', credentials: 'same-origin'}); ME = null; renderUserBox(); showPage('live'); toast('🚪', 'ออกจากระบบแล้ว'); }
});
/** หน้าต่างกรอกฟอร์มที่ตรวจข้อมูลก่อนปิด: check(root) คืนข้อความผิดพลาด หรือ '' เมื่อสำเร็จ */
function formModal(title, body, okLabel, check, focus) {
  return new Promise(res => {
    const p = modal(title, `<form class="auth-form" novalidate>${body}<div class="auth-err" role="alert"></div></form>`,
      [{label: 'ยกเลิก', cls: 'ghost', value: false}, {label: okLabel, cls: 'pri', value: 'ok'}], 'dialog auth');
    const bg = modal.last, form = bg.querySelector('form'), err = bg.querySelector('.auth-err');
    const okBtn = [...bg.querySelectorAll('.mf .btn')].pop();
    const submit = async ev => {
      ev?.preventDefault(); err.textContent = ''; okBtn.disabled = true;
      let m = ''; try { m = await check(bg); } catch (x) { m = x.message; }
      okBtn.disabled = false;
      if (m) { err.textContent = '⚠️ ' + m; form.classList.remove('shake'); void form.offsetWidth; form.classList.add('shake'); return; }
      bg._close(true);
    };
    okBtn.onclick = submit; form.onsubmit = submit;
    form.addEventListener('keydown', ev => { if (ev.key === 'Enter') submit(ev); });
    p.then(v => res(v === true));
    setTimeout(() => bg.querySelector(focus || 'input')?.focus(), 30);
  });
}
const pwInput = (id, label, ac) => `<label for="${id}">${label}</label><div class="pw"><input id="${id}" type="password" autocomplete="${ac}" maxlength="64"><button type="button" class="eye" tabindex="-1" title="แสดง/ซ่อนรหัสผ่าน">👁️</button></div>`;
document.addEventListener('click', e => {
  const b = e.target.closest('.auth .eye'); if (!b) return;
  const i = b.previousElementSibling; i.type = i.type === 'password' ? 'text' : 'password'; b.textContent = i.type === 'password' ? '👁️' : '🙈';
});
let loginOpen = null;
async function loginDialog(message = '') {
  if (loginOpen) return loginOpen;
  loginOpen = (async () => {
    await loadSession();
    if (ME) return true;
    if (SETUP_NEEDED) {
      const ok = await formModal('🛡️ ตั้งค่าครั้งแรก — บัญชีผู้ดูแลหลัก',
        `<p class="small muted" style="margin-top:0">ตามมาตรฐาน PWK Admin Standard บัญชีผู้ดูแลหลักใช้ชื่อผู้ใช้ <b>Admin424</b> (ลบ/ระงับไม่ได้) กรุณาตั้งรหัสผ่าน</p>
         <label>ชื่อผู้ใช้ (Username)</label><input value="Admin424" disabled>
         ${pwInput('suPw', `รหัสผ่าน (Password) <span class="hint">${PASSWORD_RULE}</span>`, 'new-password')}${pwInput('suPw2', 'ยืนยันรหัสผ่าน', 'new-password')}`,
        '✅ สร้างบัญชีผู้ดูแลหลัก', async bg => {
          const pw = bg.querySelector('#suPw').value;
          const m = passwordProblem(pw) || (pw !== bg.querySelector('#suPw2').value ? 'ยืนยันรหัสผ่านไม่ตรงกัน' : '');
          if (m) return m;
          const r = await fetch('/api/auth/setup', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({password: pw})});
          if (!r.ok) return await errText(r);
          const l = await fetch('/api/auth/login', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username: 'Admin424', password: pw})});
          return l.ok ? '' : await errText(l);
        });
      await loadSession();
      if (ok) toast('👑', 'สร้างบัญชีผู้ดูแลหลัก Admin424 แล้ว', 'เพิ่มบัญชีทีมงานได้ที่ ⚙️ ตั้งค่า', 'ok');
      return ok && !!ME;
    }
    const last = localStorage.getItem('last_username') || '';
    const ok = await formModal('🔐 เข้าสู่ระบบ',
      `<p class="small muted" style="margin-top:0">${esc(message || 'สำหรับผู้ดูแลระบบและทีมงาน · หน้าสแกนสดใช้งานได้โดยไม่ต้องเข้าสู่ระบบ')}</p>
       <label for="lgUser">👤 ชื่อผู้ใช้ (Username)</label><input id="lgUser" autocomplete="username" autocapitalize="none" spellcheck="false" placeholder="กรอกชื่อผู้ใช้" value="${esc(last)}">
       ${pwInput('lgPw', '🔒 รหัสผ่าน (Password)', 'current-password')}
       <p class="small muted auth-std">💡 ลืมรหัสผ่าน ติดต่อผู้ดูแลระบบ · 🛡️ PWK Admin Standard · ผิดหลายครั้งระงับชั่วคราว</p>`,
      '➡️ เข้าสู่ระบบ', async bg => {
        const username = bg.querySelector('#lgUser').value.trim(), password = bg.querySelector('#lgPw').value;
        if (!username) return 'กรุณากรอกชื่อผู้ใช้';
        if (!password) return 'กรุณากรอกรหัสผ่าน';
        const r = await fetch('/api/auth/login', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username, password})});
        if (!r.ok) { bg.querySelector('#lgPw').select(); return await errText(r); }
        localStorage.setItem('last_username', username);
        return '';
      }, last ? '#lgPw' : '#lgUser');
    await loadSession();
    if (ok && ME) toast(ME.is_owner ? '👑' : '👋', `ยินดีต้อนรับ ${ME.display_name}`, '', 'ok');
    return ok && !!ME;
  })();
  try { return await loginOpen; } finally { loginOpen = null; }
}
async function changePassword() {
  const ok = await formModal('🔑 เปลี่ยนรหัสผ่านของฉัน',
    `<p class="small muted" style="margin-top:0">บัญชี <b>${esc(ME.is_owner ? 'Admin424' : ME.username)}</b> · รหัสผ่านใหม่ ${PASSWORD_RULE}</p>
     ${pwInput('cpCur', 'รหัสผ่านปัจจุบัน', 'current-password')}${pwInput('cpNew', 'รหัสผ่านใหม่', 'new-password')}${pwInput('cpNew2', 'ยืนยันรหัสผ่านใหม่', 'new-password')}`,
    '💾 บันทึกรหัสผ่านใหม่', async bg => {
      const cur = bg.querySelector('#cpCur').value, pw = bg.querySelector('#cpNew').value;
      if (!cur) return 'กรุณากรอกรหัสผ่านปัจจุบัน';
      const m = passwordProblem(pw) || (pw !== bg.querySelector('#cpNew2').value ? 'ยืนยันรหัสผ่านใหม่ไม่ตรงกัน' : '');
      if (m) return m;
      await api.post('/api/auth/password', {current: cur, password: pw}); return '';
    });
  if (ok) toast('✅', 'เปลี่ยนรหัสผ่านแล้ว', 'เครื่องอื่นที่ใช้บัญชีนี้ถูกออกจากระบบ', 'ok');
}
let USERS = [];
async function loadUsers() {
  const card = $('#usersCard'); if (!card) return;
  card.classList.toggle('hidden', ME?.role !== 'admin');
  if (ME?.role !== 'admin') return;
  USERS = await api.get('/api/auth/users');
  $('#usersBody').innerHTML = USERS.map(u => {
    const name = esc(u.is_owner ? 'Admin424' : u.username);
    const acts = u.is_owner
      ? (u.id === ME.id ? `<button class="btn sm" data-ua="edit">✏️</button> <button class="btn sm" data-ua="mypw">🔑 เปลี่ยนรหัสผ่าน</button>` : '<span class="small muted">🔒 บัญชีผู้ดูแลหลัก</span>')
      : `<button class="btn sm" data-ua="edit" title="แก้ไข">✏️</button> <button class="btn sm" data-ua="pw" title="ตั้งรหัสผ่านใหม่">🔑</button>
         ${u.id === ME.id ? '' : `<button class="btn sm" data-ua="toggle">${u.active ? '⏸️ ระงับ' : '▶️ เปิดใช้'}</button> <button class="btn sm danger" data-ua="del" title="ลบ">🗑️</button>`}`;
    return `<tr data-id="${u.id}" class="${u.active ? '' : 'off'}"><td>${u.is_owner ? '👑 ' : ''}<b>${name}</b>${u.id === ME.id ? ' <span class="small muted">(คุณ)</span>' : ''}</td>
      <td>${esc(u.display_name)}</td><td>${ROLE_TH[u.role]}</td><td>${u.active ? '🟢 ใช้งาน' : '⏸️ ระงับ'}</td>
      <td class="small">${u.last_login_at ? new Date(u.last_login_at).toLocaleString('th-TH', {dateStyle: 'medium', timeStyle: 'short'}) : '—'}</td><td class="nowrap">${acts}</td></tr>`;
  }).join('');
}
function userForm(u) {
  const roles = Object.entries(ROLE_TH).map(([k, v]) => `<option value="${k}" ${u?.role === k ? 'selected' : ''}>${v}</option>`).join('');
  return `${u ? `<p class="small muted" style="margin-top:0">ชื่อผู้ใช้: <b>${esc(u.is_owner ? 'Admin424' : u.username)}</b></p>`
      : `<label for="ufUser">ชื่อผู้ใช้ (Username) <span class="hint">ภาษาอังกฤษ ตัวเลข . _ - (3–40 ตัว)</span></label><input id="ufUser" maxlength="40" autocapitalize="none" spellcheck="false" autocomplete="off">`}
    <label for="ufName">ชื่อที่แสดง</label><input id="ufName" maxlength="120" value="${esc(u?.display_name || '')}">
    <label for="ufRole">บทบาท</label><select id="ufRole" ${u?.is_owner ? 'disabled' : ''}>${roles}</select>
    ${u ? '' : pwInput('ufPw', `รหัสผ่าน (Password) <span class="hint">${PASSWORD_RULE}</span>`, 'new-password') + pwInput('ufPw2', 'ยืนยันรหัสผ่าน', 'new-password')}`;
}
const pwPair = (bg, a, b) => { const pw = bg.querySelector(a).value; return passwordProblem(pw) || (pw !== bg.querySelector(b).value ? 'ยืนยันรหัสผ่านไม่ตรงกัน' : ''); };
document.addEventListener('click', async e => {
  if (e.target.closest('#btnUserAdd')) {
    const ok = await formModal('➕ เพิ่มบัญชีผู้ใช้/ทีมงาน', userForm(null), '✅ สร้างบัญชี', async bg => {
      const username = bg.querySelector('#ufUser').value.trim();
      if (!/^[A-Za-z0-9_.-]{3,40}$/.test(username)) return 'ชื่อผู้ใช้ต้องเป็นภาษาอังกฤษ ตัวเลข หรือ . _ - ยาว 3–40 ตัวอักษร';
      const m = pwPair(bg, '#ufPw', '#ufPw2'); if (m) return m;
      await api.post('/api/auth/users', {username, display_name: bg.querySelector('#ufName').value.trim(), role: bg.querySelector('#ufRole').value, password: bg.querySelector('#ufPw').value});
      return '';
    });
    if (ok) { toast('✅', 'สร้างบัญชีแล้ว', '', 'ok'); loadUsers(); }
    return;
  }
  const act = e.target.closest('[data-ua]')?.dataset.ua; if (!act) return;
  const u = USERS.find(x => x.id === Number(e.target.closest('tr').dataset.id));
  const name = esc(u.is_owner ? 'Admin424' : u.username);
  try {
    if (act === 'mypw') return changePassword();
    if (act === 'edit' && await formModal(`✏️ แก้ไขบัญชี ${name}`, userForm(u), '💾 บันทึก', async bg => {
      await api.patch(`/api/auth/users/${u.id}`, {display_name: bg.querySelector('#ufName').value.trim(), ...(u.is_owner ? {} : {role: bg.querySelector('#ufRole').value})}); return '';
    }, '#ufName')) toast('💾', 'บันทึกแล้ว');
    if (act === 'pw' && await formModal(`🔑 ตั้งรหัสผ่านใหม่ให้ ${name}`,
      `<p class="small muted" style="margin-top:0">${PASSWORD_RULE} · ผู้ใช้จะถูกออกจากระบบทุกเครื่อง แจ้งรหัสผ่านใหม่ให้ผู้ใช้โดยตรง</p>${pwInput('rpPw', 'รหัสผ่านใหม่', 'new-password')}${pwInput('rpPw2', 'ยืนยันรหัสผ่านใหม่', 'new-password')}`,
      '🔑 ตั้งรหัสผ่าน', async bg => { const m = pwPair(bg, '#rpPw', '#rpPw2'); if (m) return m; await api.post(`/api/auth/users/${u.id}/password`, {password: bg.querySelector('#rpPw').value}); return ''; }))
      toast('✅', 'ตั้งรหัสผ่านใหม่แล้ว', '', 'ok');
    if (act === 'toggle') {
      if (u.active && !(await confirmBox('⏸️', `ระงับบัญชี ${name}?`, 'ผู้ใช้จะถูกออกจากระบบทันที เปิดใช้ใหม่ได้ภายหลัง', 'ระงับ', true))) return;
      await api.patch(`/api/auth/users/${u.id}`, {active: !u.active}); toast(u.active ? '⏸️' : '▶️', u.active ? 'ระงับบัญชีแล้ว' : 'เปิดใช้บัญชีแล้ว');
    }
    if (act === 'del') {
      if (!(await confirmBox('🗑️', `ลบบัญชี ${name}?`, `${esc(u.display_name)} จะเข้าสู่ระบบไม่ได้อีก (ประวัติการใช้งานเดิมยังอยู่)`, 'ลบบัญชี', true))) return;
      await api.del(`/api/auth/users/${u.id}`); toast('🗑️', 'ลบบัญชีแล้ว');
    }
  } catch (x) { toast('❌', 'ดำเนินการไม่สำเร็จ', esc(x.message), 'err'); }
  loadUsers();
});

/* ================================================================== v1.8 admin: menus the admin manages */
const MODE_DEF = {activity: ['📋', 'เช็คชื่อ'], room: ['🚪', 'เข้าห้อง'], smile: ['😊', 'ยิ้มหรือยัง']};
function modeTitle(m) {
  const c = (CFG.scan_modes || []).find(x => x.id === m);
  if (!c || (c.label === MODE_DEF[m]?.[1] && c.icon === MODE_DEF[m]?.[0])) return MODE_TH[m] || '';
  return `${c.icon} ${c.label}`;
}
function applyMenus() {
  const key = JSON.stringify([CFG.nav_menus, CFG.scan_modes, CFG.activity_kinds, CFG.custom_links]);
  if (applyMenus.key === key) return;
  applyMenus.key = key;
  const links = $('#navLinks');
  for (const m of CFG.nav_menus || []) {
    const t = $(`.tab[data-page="${m.id}"]`); if (!t) continue;
    t.innerHTML = `<span class="ti">${esc(m.icon)}</span> <span class="tl">${esc(m.label)}</span>`; t.title = m.label;
    t.classList.toggle('hidden', !m.visible);
    links.before(t);                              // same order as the list
  }
  links.innerHTML = (CFG.custom_links || []).filter(l => l.visible !== false).map(l =>
    `<a class="tab link" href="${esc(l.url)}" target="_blank" rel="noopener" title="${esc(l.label)} · ${esc(l.url)}"><span class="ti">${esc(l.icon)}</span> <span class="tl">${esc(l.label)}</span></a>`).join('');
  const bar = $('#modeBar');
  for (const m of CFG.scan_modes || []) {
    const b = $(`button[data-m="${m.id}"]`, bar); if (!b) continue;
    b.innerHTML = `${esc(m.icon)} <span>${esc(m.label)}</span>`; b.classList.toggle('hidden', !m.visible);
    bar.appendChild(b);
  }
  const kinds = CFG.activity_kinds || [], cur = segGet('#actKind');
  $('#actKind').innerHTML = kinds.map(k => `<button data-v="${esc(k.label)}">${esc(k.icon)} ${esc(k.label.replace(/^(กิจกรรม|การเรียน)(?=.)/, ''))}</button>`).join('');
  segSet('#actKind', kinds.some(k => k.label === cur) ? cur : kinds[0]?.label);
  $$('#actKind button').forEach(b => b.onclick = () => segSet('#actKind', b.dataset.v));
  $('#hudMode').textContent = $('#fsMode').textContent = modeTitle(CFG.scan_mode || 'room');
}

/* ---- settings sub-pages */
function setTab(v) {
  setTab.cur = v; segSet('#setTabs', v);
  $$('#page-settings [data-stab]').forEach(el => el.classList.toggle('hidden', el.dataset.stab !== v));
  ({users: loadUsers, menus: renderMenuEditor, data: loadData, about: loadAbout}[v] || (() => {}))();
}
$$('#setTabs button').forEach(b => b.onclick = () => setTab(b.dataset.v));

/* ---- menu editor */
let MENU = null;
const clone = o => JSON.parse(JSON.stringify(o));
function renderMenuEditor(fresh = true) {
  if (fresh || !MENU) MENU = {nav: clone(CFG.nav_menus || []), modes: clone(CFG.scan_modes || []),
    kinds: clone(CFG.activity_kinds || []), links: clone(CFG.custom_links || [])};
  const LOCK = ['live', 'settings'];
  const sw = (on, i, list) => `<label class="switch" title="แสดง/ซ่อน"><input type="checkbox" data-vis="${list}:${i}" ${on ? 'checked' : ''}><i></i></label>`;
  const mv = (i, n, list) => `<button class="mv" data-mv="${list}:${i}:-1" ${i === 0 ? 'disabled' : ''} title="เลื่อนขึ้น">▲</button><button class="mv" data-mv="${list}:${i}:1" ${i === n - 1 ? 'disabled' : ''} title="เลื่อนลง">▼</button>`;
  const txt = (v, list, i, f, cls, ph = '') => `<input type="text" class="${cls}" value="${esc(v)}" data-ed="${list}:${i}:${f}" placeholder="${ph}">`;
  const del = (i, list) => `<button class="mv" data-del="${list}:${i}" title="ลบ">🗑️</button>`;
  $('#mNav').innerHTML = MENU.nav.map((m, i, a) => `<div class="mrow ${m.visible ? '' : 'off'}">${txt(m.icon, 'nav', i, 'icon', 'ic')}${txt(m.label, 'nav', i, 'label', 'lb')}
    ${LOCK.includes(m.id) ? '<span class="lock" title="ซ่อนไม่ได้">🔒</span>' : sw(m.visible, i, 'nav')}${mv(i, a.length, 'nav')}</div>`).join('');
  $('#mModes').innerHTML = MENU.modes.map((m, i, a) => `<div class="mrow ${m.visible ? '' : 'off'}">${txt(m.icon, 'modes', i, 'icon', 'ic')}${txt(m.label, 'modes', i, 'label', 'lb')}
    ${sw(m.visible, i, 'modes')}${mv(i, a.length, 'modes')}</div>`).join('');
  $('#mKinds').innerHTML = MENU.kinds.map((m, i, a) => `<div class="mrow">${txt(m.icon, 'kinds', i, 'icon', 'ic')}${txt(m.label, 'kinds', i, 'label', 'lb', 'ชื่อกิจกรรม')}
    ${mv(i, a.length, 'kinds')}${a.length > 1 ? del(i, 'kinds') : ''}</div>`).join('');
  $('#mLinks').innerHTML = MENU.links.map((m, i, a) => `<div class="mrow ${m.visible === false ? 'off' : ''}">${txt(m.icon, 'links', i, 'icon', 'ic')}${txt(m.label, 'links', i, 'label', 'lb', 'ชื่อเมนู')}
    ${txt(m.url, 'links', i, 'url', 'url', 'https://...')}${sw(m.visible !== false, i, 'links')}${mv(i, a.length, 'links')}${del(i, 'links')}</div>`).join('')
    || '<div class="small muted">ยังไม่มีเมนูลิงก์</div>';
  const card = $('#menusCard');
  $$('[data-ed]', card).forEach(el => el.oninput = () => { const [l, i, f] = el.dataset.ed.split(':'); MENU[l][+i][f] = el.value; });
  $$('[data-vis]', card).forEach(el => el.onchange = () => { const [l, i] = el.dataset.vis.split(':'); MENU[l][+i].visible = el.checked; renderMenuEditor(false); });
  $$('[data-mv]', card).forEach(el => el.onclick = () => { const [l, i, d] = el.dataset.mv.split(':'), a = MENU[l], j = +i + +d;
    [a[+i], a[j]] = [a[j], a[+i]]; renderMenuEditor(false); });
  $$('[data-del]', card).forEach(el => el.onclick = () => { const [l, i] = el.dataset.del.split(':'); MENU[l].splice(+i, 1); renderMenuEditor(false); });
}
$('#mKindAdd').onclick = () => { MENU.kinds.push({icon: '📌', label: ''}); renderMenuEditor(false); $$('#mKinds input.lb').pop()?.focus(); };
$('#mLinkAdd').onclick = () => { MENU.links.push({icon: '🔗', label: '', url: '', visible: true}); renderMenuEditor(false); $$('#mLinks input.lb').pop()?.focus(); };
$('#mSave').onclick = async () => {
  if (!MENU.modes.some(m => m.visible)) { toast('⚠️', 'ต้องเปิดอย่างน้อย 1 ระบบสแกน', '', 'warn'); return; }
  try {
    const r = await api.post('/api/config', {nav_menus: MENU.nav, scan_modes: MENU.modes,
      activity_kinds: MENU.kinds.filter(k => k.label.trim()), custom_links: MENU.links.filter(l => l.label.trim() || l.url.trim())});
    CFG = r.config; applyMenus(); applyMode(); renderMenuEditor(); toast('💾', 'บันทึกเมนูแล้ว', 'ทุกหน้าจอจะเห็นเมนูใหม่ภายใน 15 วินาที', 'ok');
  } catch (e) { toast('❌', 'บันทึกเมนูไม่ได้', esc(e.message), 'err', 8000); }
};
$('#mReset').onclick = async () => {
  if (!(await confirmBox('↩️', 'คืนค่าเมนูเริ่มต้น?', 'ชื่อ ไอคอน ลำดับ และการซ่อนเมนู กลับเป็นแบบเดิม (เมนูลิงก์ที่เพิ่มไว้จะถูกลบ)', 'คืนค่า'))) return;
  const d = await api.get('/api/admin/defaults');
  MENU = {nav: d.nav_menus.map(m => ({...m, visible: true})), modes: d.scan_modes.map(m => ({...m, visible: true})), kinds: clone(d.activity_kinds), links: []};
  renderMenuEditor(false); toast('↩️', 'คืนค่าแล้ว', 'กด 💾 บันทึกเมนู เพื่อใช้งาน', 'warn');
};

/* ---- data management */
async function loadData() {
  try {
    const d = await api.get('/api/admin/data');
    const st = (e, v, l) => `<div>${e} <b>${v}</b><span>${l}</span></div>`;
    $('#dataStats').innerHTML = `<div class="stat-grid">
      ${st('🚪', d.events.toLocaleString(), 'รายการเข้าห้อง' + (d.events_first ? ` ตั้งแต่ ${thShort(d.events_first)}` : ''))}
      ${st('📋', d.sessions.toLocaleString(), `ครั้งเช็คชื่อ · ${d.attendance.toLocaleString()} รายชื่อ`)}
      ${st('😊', d.smiles.toLocaleString(), 'รอยยิ้มที่บันทึก')}
      ${st('❓', d.unknowns.toLocaleString(), 'ใบหน้าไม่รู้จัก')}
      ${st('📸', d.snapshots.files.toLocaleString(), `ภาพ · ${d.snapshots.mb} MB`)}
      ${st('🧑‍🎓', d.persons.toLocaleString(), `ใบหน้าในระบบ · รายชื่อ ${d.roster.students + d.roster.staff}`)}</div>`;
  } catch (e) { $('#dataStats').textContent = '❌ ' + e.message; }
  loadSessions();
}
$('#dataReload').onclick = loadData;
$$('[data-clean]').forEach(b => b.onclick = async () => {
  const what = b.dataset.clean, days = +$('#cleanDays').value || 90;
  const name = b.parentElement.querySelector('b').textContent;
  const msg = what === 'outbox' ? 'ลบคิวที่ส่งเข้า Google Sheet สำเร็จแล้ว' : `ลบข้อมูลที่เก่ากว่า <b>${days} วัน</b> · ลบแล้วกู้คืนไม่ได้ (ยกเว้นจากไฟล์สำรอง)`;
  if (!(await confirmBox(what === 'events' ? '🗑️' : '🧹', `ล้าง${name}?`, msg, 'ล้างเลย', true))) return;
  try { const r = await api.post('/api/admin/cleanup', {what, days}); toast('🧹', `ล้างแล้ว ${r.deleted.toLocaleString()} รายการ`, esc(name), 'ok'); loadData(); }
  catch (e) { toast('❌', 'ล้างไม่ได้', esc(e.message), 'err'); }
});
async function loadSessions() {
  const rows = await api.get('/api/sessions').catch(() => []);
  $('#sesCount').textContent = `${rows.length} ครั้งล่าสุด`;
  $('#sesTable').innerHTML = `<tr><th>วันที่</th><th>เวลา</th><th>กิจกรรม</th><th>ชั้น/ห้อง</th><th>มา</th><th></th></tr>` + (rows.map(r => `<tr>
    <td>${thShort(r.day)}</td><td>${hm(r.started)}${r.ended ? '–' + hm(r.ended) : ' <span class="badge g">กำลังเช็ค</span>'}</td>
    <td><b>${esc(r.kind || '')}</b>${r.title ? ' · ' + esc(r.title) : ''}</td><td>${esc((r.classes || []).join(', ') || 'ทุกคน')}</td>
    <td><span class="badge">${r.present} คน</span></td>
    <td style="white-space:nowrap"><button class="btn sm" data-sv="${r.id}">👁️ ดู</button> <a class="btn sm" href="/api/sessions/${r.id}/export.csv">⬇️ CSV</a>
      <button class="btn sm danger" data-sd="${r.id}">🗑️</button></td></tr>`).join('')
    || '<tr><td colspan="6"><div class="empty"><div class="e">📋</div>ยังไม่มีการเช็คชื่อ</div></td></tr>');
  $$('[data-sv]').forEach(b => b.onclick = () => sessionModal(+b.dataset.sv));
  $$('[data-sd]').forEach(b => b.onclick = async () => {
    if (!(await confirmBox('🗑️', 'ลบการเช็คชื่อครั้งนี้?', 'รายชื่อคนที่มาในครั้งนี้จะถูกลบถาวร แนะนำดาวน์โหลด CSV ก่อน', 'ลบ', true))) return;
    try { await api.del('/api/sessions/' + b.dataset.sd); toast('🗑️', 'ลบแล้ว'); loadSessions(); if (SESSION?.id === +b.dataset.sd) { SESSION = null; renderSession(); } }
    catch (e) { toast('❌', 'ลบไม่ได้', esc(e.message), 'err'); }
  });
}
async function sessionModal(sid) {
  const v = await api.get('/api/sessions/' + sid);
  const row = (a, ab) => `<tr><td>${esc(a.klass || '')}</td><td>${esc(a.no || '')}</td><td>${esc(a.name)}</td>
    <td>${ab ? '<span class="badge r">ไม่พบ</span>' : `<span class="badge g">มา ${hm(a.ts)}</span>${a.manual ? ' ✋' : ''}`}</td></tr>`;
  modal(`📋 ${esc(v.kind || '')}${v.title ? ' · ' + esc(v.title) : ''}`, `<p class="small muted">${thDate(new Date(v.started * 1000))} · ${hm(v.started)} น. ·
    มา ${v.attendance.length} คน${v.expected ? ` จาก ${v.expected} · ไม่พบ ${v.absent.length}` : ''}</p>
    <div class="tbl-wrap" style="max-height:60vh"><table class="t"><tr><th>ชั้น</th><th>เลขที่</th><th>ชื่อ-สกุล</th><th>สถานะ</th></tr>
    ${v.attendance.map(a => row(a, false)).join('')}${v.absent.map(a => row(a, true)).join('')}</table></div>`,
    [{label: 'ปิด', cls: 'ghost'}]);
}

/* ---- about / version */
async function loadAbout() {
  try {
    const a = await api.get('/api/admin/about');
    const up = a.system.uptime_s, upt = up > 86400 ? `${Math.floor(up / 86400)} วัน` : up > 3600 ? `${Math.floor(up / 3600)} ชม.` : `${Math.floor(up / 60)} นาที`;
    const kv = o => `<dl class="kv">${Object.entries(o).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>`;
    $('#aboutBox').innerHTML = `<div class="set-grid">
      <div class="card"><div class="about-hero"><img src="/static/logo.png" alt=""><div><div class="small muted">Face PWK intelligent</div>
        <div class="v">v${esc(a.version)}</div><div class="small">ออกเมื่อ ${thDate(new Date(a.release_date + 'T00:00:00'))}</div></div></div>
        <p class="small muted">ระบบจดจำใบหน้าอัจฉริยะ โรงเรียนประสาทวิทยาคาร · พัฒนาโดย BiGgy TeaCher · ประมวลผลในเครื่องนี้ 100% 🔒</p>
        <h4>🧠 โมเดล AI</h4>${kv({'จดจำใบหน้า': a.models.rec_model === 'accurate' ? (a.models.second ? 'ArcFace R50 + LVFace-S (ทำงานร่วมกัน)' : 'ArcFace R50 (แม่นยำสูง)') : 'MobileFaceNet (เร็ว)',
          'ตรวจจับใบหน้า': 'SCRFD-500M + SCRFD-10G', 'ตัวประมวลผล': a.models.providers.join(', '), 'วิเคราะห์อารมณ์': a.models.emotion ? '✅ พร้อม' : '—',
          'ใบหน้าในระบบ': `${a.gallery.persons} คน · ${a.gallery.embeddings} ลายเซ็น`})}
        <h4>💻 เครื่องนี้</h4>${kv({'ระบบปฏิบัติการ': `${a.system.os} (${a.system.machine})`, 'Python': a.system.python,
          'ONNX Runtime': a.system.onnxruntime, 'OpenCV': a.system.opencv, 'CPU': `${a.system.cpu} คอร์`, 'เปิดมาแล้ว': upt,
          'ฐานข้อมูล': `${a.system.db_mb} MB`, 'โฟลเดอร์ข้อมูล': a.system.data_dir, 'โฟลเดอร์รูป': a.system.photo_dir})}</div>
      <div class="card"><h3>🆕 ประวัติการอัปเดต</h3>${a.changelog.map((c, i) => `<div class="cl-item ${i === 0 ? 'now' : ''}">
        <b>v${esc(c.version)}</b> <span class="small muted">${thShort(c.date)} ${+c.date.slice(0, 4) + 543}</span>${i === 0 ? ' <span class="badge g">ใช้อยู่</span>' : ''}
        <ul>${c.items.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`).join('')}</div></div>`;
  } catch (e) { $('#aboutBox').innerHTML = `<div class="card">❌ ${esc(e.message)}</div>`; }
}
