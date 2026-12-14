/* Face PWK intelligent · by BiGgy TeaCher */
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api = {
  async get(u) { const r = await fetch(u); if (!r.ok) throw new Error(await r.text()); return r.json(); },
  async post(u, b) { const r = await fetch(u, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(b || {})});
    if (!r.ok) throw new Error((await r.text()).slice(0, 200)); return r.json(); },
  async del(u) { const r = await fetch(u, {method:'DELETE'}); return r.json(); },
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
function showPage(p) {
  PAGE = p;
  $$('.tab').forEach(t => t.classList.toggle('on', t.dataset.page === p));
  $$('.page').forEach(s => s.classList.toggle('hidden', s.id !== 'page-' + p));
  ({dash: loadDash, people: loadPeople, history: loadHistory, insight: loadInsight, settings: fillSettings}[p] || (()=>{}))();
}
$$('.tab').forEach(t => t.onclick = () => showPage(t.dataset.page));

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
function speak(text) {
  if (!CFG.voice || !('speechSynthesis' in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = 'th-TH'; if (thVoice) u.voice = thVoice; u.rate = CFG.voice_rate || 1;
  speechSynthesis.cancel(); speechSynthesis.speak(u);
}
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
  const sx = W / (lastRes.w || W), sy = H / (lastRes.h || H), scale = Math.max(0.8, W / 1280);
  const t = now / 1000, seen = new Set();
  for (const f of lastRes.faces) {
    if (f.lost) continue;
    seen.add(f.id);
    const tb = [f.bbox[0]*sx, f.bbox[1]*sy, f.bbox[2]*sx, f.bbox[3]*sy];
    let d = disp.get(f.id);
    if (!d) { d = {b: tb.slice(), born: now}; disp.set(f.id, d); }
    for (let i = 0; i < 4; i++) d.b[i] += (tb[i] - d.b[i]) * 0.45;
    const [x1, y1, x2, y2] = d.b, w = x2 - x1, h = y2 - y1;
    const col = STATUS_COL[f.status] || '#fff';
    const pop = Math.min(1, (now - d.born) / 250), pad = (1 - pop) * 20;
    drawCorners(ctx, x1 - pad, y1 - pad, w + pad*2, h + pad*2, col, 4*scale, t);
    // scanning line for detecting/verifying
    if (f.status === 'detecting' || f.status === 'verifying') {
      const yy = y1 + (Math.sin(t * 3.2) * 0.5 + 0.5) * h;
      const g = ctx.createLinearGradient(x1, yy - 14, x1, yy + 14);
      g.addColorStop(0, 'rgba(255,170,60,0)'); g.addColorStop(.5, col + 'cc'); g.addColorStop(1, 'rgba(255,170,60,0)');
      ctx.fillStyle = g; ctx.fillRect(x1 + 4, yy - 14, w - 8, 28);
      ctx.fillStyle = col;
      (f.kps || []).forEach(([kx, ky]) => { ctx.beginPath(); ctx.arc(kx*sx, ky*sy, 2.6*scale, 0, 7); ctx.fill(); });
    }
    if (f.status === 'verifying' || (f.status === 'detecting' && f.progress > 0)) {
      const R = Math.max(14, w * 0.12) , cx = x2 - R * 0.2, cy = y1 + R * 0.2;
      ctx.lineWidth = 5*scale; ctx.strokeStyle = 'rgba(0,0,0,.45)'; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.stroke();
      ctx.strokeStyle = col; ctx.beginPath(); ctx.arc(cx, cy, R, -Math.PI/2, -Math.PI/2 + Math.PI*2*f.progress); ctx.stroke();
    }
    let lines, bg;
    if (f.status === 'confirmed') {
      const ev = f.event && f.event.type === 'entry' ? ` · ครั้งที่ ${f.event.count_today}` : '';
      lines = [`✅ ${f.name || f.pid}`, `${deptEmoji(f.dept)} ${f.dept || ''} · ${(f.score*100).toFixed(0)}%${ev}`]; bg = 'rgba(22,163,74,.92)';
    } else if (f.status === 'verifying') {
      lines = [`🔎 กำลังยืนยันตัวตน ${Math.round(f.progress*100)}%`, f.name ? `อาจเป็น ${f.name}?` : 'กรุณามองกล้องสักครู่ 🙂']; bg = 'rgba(217,119,6,.92)';
    } else if (f.status === 'unknown') {
      lines = ['❓ ไม่พบในฐานข้อมูล', 'บุคคลภายนอก / ยังไม่ได้ลงทะเบียน']; bg = 'rgba(220,38,38,.92)';
    } else {
      const q = f.quality || {};
      const tip = q.size && q.size < (CFG.min_face || 56) ? 'เดินเข้ามาใกล้อีกนิด 👣' : q.frontal !== undefined && q.frontal < .3 ? 'หันหน้าตรงกล้อง 🙂' :
        q.bright !== undefined && q.bright < 40 ? 'แสงน้อยเกินไป 💡' : 'กำลังตรวจจับใบหน้า ...';
      lines = ['🟧 พบใบหน้า', tip]; bg = 'rgba(234,88,12,.9)';
    }
    label(ctx, x1 - 2, y1 - 2, lines, bg, scale, y2);
  }
  for (const k of [...disp.keys()]) if (!seen.has(k)) disp.delete(k);
}
requestAnimationFrame(render);

/* ================================================================== events */
const feedItems = [];
function feedRender() {
  const el = $('#feed');
  if (!feedItems.length) { el.innerHTML = '<div class="empty"><div class="e">🌤️</div>ยังไม่มีใครเข้าห้องวันนี้</div>'; return; }
  el.innerHTML = feedItems.slice(0, 60).map(e => `
    <div class="feed-item">${e.thumb ? `<img src="${faceUrl(e.thumb)}">` : `<div class="avatar" style="display:flex;align-items:center;justify-content:center;font-size:22px">${initials(e.name)}</div>`}
      <div style="min-width:0"><div class="n">${esc(e.name)}</div><div class="s">${deptEmoji(e.dept)} ${esc(e.dept||'')} · 🕒 ${hm(e.ts)}${e.manual ? ' · ✋' : ''}</div></div>
      <div class="c"><b>${e.count_today}</b><span>ครั้ง</span></div></div>`).join('');
}
async function loadToday() {
  const day = ymd(new Date());
  const [evs, persons] = await Promise.all([api.get(`/api/events?day=${day}&limit=200`), api.get('/api/persons')]);
  PERSONS = persons;
  const th = Object.fromEntries(persons.map(p => [p.pid, p.thumb]));
  feedItems.length = 0; evs.forEach(e => feedItems.push({...e, thumb: th[e.pid]}));
  feedRender(); updateKpis();
}
function updateKpis() {
  const day = ymd(new Date());
  const today = feedItems.filter(e => e.day === day);
  $('#kEntries').textContent = today.length;
  $('#kUnique').textContent = new Set(today.map(e => e.pid)).size;
}
let welcomeTimer;
const FUN = ['ขอให้เป็นวันที่ดีนะคะ 🌈','วันนี้ดูสดใสมาก ✨','ยิ้มสวยมากเลย 😊','พร้อมลุยงานแล้ว 💪','ดื่มน้ำเยอะ ๆ นะคะ 💧',
  'ขอบคุณที่ทุ่มเทเพื่อนักเรียน 🧡','งานราบรื่นตลอดวันนะคะ 🍀','สู้ ๆ นะคะ 🚀'];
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
        <div class="dp">${deptEmoji(ev.dept)} ${esc(ev.dept || '')} · 🕒 ${hms(ev.ts)}</div>
        <div class="dp" style="color:#E8590C">${FUN[Math.random()*FUN.length|0]}</div>
        ${ev.score ? `<div class="conf" title="ความมั่นใจ"><i style="width:${Math.min(100, ev.score*140).toFixed(0)}%"></i></div>` : ''}</div>
      <div class="cnt"><span>เข้าห้องวันนี้</span><b>${ev.count_today}</b><span>ครั้งที่ · สะสม ${ev.count_total}</span></div>`;
  }
  requestAnimationFrame(() => el.classList.add('show'));
  welcomeTimer = setTimeout(() => el.classList.remove('show'), unknown ? 4500 : 6000);
}
function onEvent(ev) {
  if (ev.type === 'entry') {
    if (!ev.demo) { feedItems.unshift(ev); feedRender(); updateKpis(); }
    showWelcome(ev);
    chime(ev.first_of_day ? 'first' : 'ok');
    if (ev.first_of_day) confetti();
    const nick = (ev.name || '').replace(/^(นางสาว|นาง|นาย|ว่าที่ร้อยตรี)\s*/, '').split(' ')[0];
    speak(ev.count_today === 1 ? `${greeting()[0]}ค่ะ คุณครู${nick}` : `ยินดีต้อนรับกลับค่ะ คุณครู${nick} ครั้งที่ ${ev.count_today}`);
    if (PAGE === 'dash' && !ev.demo) loadDash();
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
  $('#btnPause').textContent = r.paused ? '▶️ ทำงานต่อ' : '⏸️ หยุดชั่วคราว';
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
    await api.post('/api/events/manual', {pid: chosen || sel.value});
  }
};

/* ================================================================== status chips */
function setChip(id, st, txt) { const c = $(id); c.querySelector('.dot').className = 'dot ' + st; c.lastChild.textContent = txt; }
async function refreshStatus() {
  STATUS = await api.get('/api/status'); CFG = STATUS.config;
  document.documentElement.dataset.theme = CFG.theme || 'light';
  $('#btnTheme').textContent = CFG.theme === 'dark' ? '☀️' : '🌙';
  $('#ver').textContent = STATUS.version;
  $('#roomName').textContent = 'กลุ่มงานบริหารทั่วไป';
  $('#hudRoom').textContent = '📍 ' + (CFG.room_name || '');
  const g = STATUS.gallery;
  setChip('#chipAI', g.persons ? 'ok' : 'warn', g.persons ? `AI ${STATUS.model.toUpperCase()} · ${g.persons} คน` : 'AI · ยังไม่มีข้อมูลใบหน้า');
  const s = STATUS.sheet;
  setChip('#chipSheet', !s.enabled ? '' : s.last_error ? 'bad' : 'ok', !s.enabled ? 'Sheet ปิด' : s.pending ? `Sheet รอส่ง ${s.pending}` : 'Sheet ✓');
  if (CFG.camera_mode === 'browser') startBrowserCam(); else stopBrowserCam();
  if (!g.persons && !STATUS.sync.running && !refreshStatus.warned) {
    refreshStatus.warned = true;
    const ok = await confirmBox('🧑‍🏫', 'ยังไม่มีข้อมูลใบหน้าบุคลากร', 'ต้องการดึงรูปจาก Google Drive และให้ AI เรียนรู้ใบหน้าตอนนี้เลยไหม?', '🚀 เริ่มซิงก์เลย');
    if (ok) startSync(true);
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
  let list = PERSONS.filter(p => (!pDept || p.dept === pDept) && (!q || p.name.includes(q)));
  if (pSort === 'today') list.sort((a, b) => b.today - a.today || b.total - a.total);
  else if (pSort === 'total') list.sort((a, b) => b.total - a.total);
  else if (pSort === 'name') list.sort((a, b) => a.name.replace(/^(นางสาว|นาง|นาย)/, '').localeCompare(b.name.replace(/^(นางสาว|นาง|นาย)/, ''), 'th'));
  $('#pCount').textContent = list.length;
  $('#people').innerHTML = list.map(p => `<div class="pcard ${p.enabled === false ? 'off' : ''}" data-pid="${esc(p.pid)}">
    <div class="ph">${p.thumb ? `<img loading="lazy" src="${faceUrl(p.thumb)}">` : `<div class="ini">${initials(p.name)}</div>`}
      <div class="tag">${!p.faces ? '<span class="badge r">⚠️ ไม่พบใบหน้า</span>' : ''}${p.outliers?.length ? '<span class="badge y">🧐 รูปแปลก</span>' : ''}${p.enabled === false ? '<span class="badge">⏸️ ปิด</span>' : ''}</div>
      ${p.today ? `<div class="today">🚪 วันนี้ ${p.today}</div>` : ''}</div>
    <div class="bd"><div class="nm">${esc(p.name)}</div><div class="dp">${deptEmoji(p.dept)} ${esc(p.dept)}</div>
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
      <td>${e.count_today}</td><td>${e.score ? (e.score*100).toFixed(0) + '%' : '✋'}</td><td>${e.snapshot ? `<img class="snap" src="${snapUrl(e.snapshot)}">` : ''}</td></tr>`).join('');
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
          <button class="btn sm" data-a="manual">✋ บันทึกเข้า</button>
          <button class="btn sm ghost" data-a="toggle">${p.enabled === false ? '▶️ เปิดการจดจำ' : '⏸️ ปิดการจดจำ'}</button>
          <button class="btn sm ghost" data-a="resetcam">♻️ ล้างภาพจากกล้อง</button></div>
      </div></div>
    ${p.outliers?.length ? `<p class="small" style="color:#B45309">🧐 รูปที่อาจไม่ใช่บุคคลนี้ (ระบบไม่นำไปใช้): ${p.outliers.map(esc).join(', ')}</p>` : ''}
    ${p.no_face?.length ? `<p class="small" style="color:#DC2626">⚠️ ไม่พบใบหน้าในรูป: ${p.no_face.map(esc).join(', ')}</p>` : ''}
    <h4>🖼️ รูปที่ใช้เรียนรู้</h4><div class="photo-grid">${photos}</div>
    <h4>📜 ประวัติล่าสุด</h4><div class="tbl-wrap" style="max-height:260px"><table class="t"><tr><th>วันที่</th><th>เวลา</th><th>ครั้งที่</th><th>มั่นใจ</th><th>ภาพ</th></tr>${evs || '<tr><td colspan=5 class="muted">ยังไม่มีประวัติ</td></tr>'}</table></div>`);
  const bg = modal.last;
  $$('[data-a]', bg).forEach(b => b.onclick = async () => {
    const a = b.dataset.a;
    if (a === 'enroll') { bg._close(); enrollDialog(pid); }
    if (a === 'manual') { const ev = await api.post('/api/events/manual', {pid}); bg._close(); }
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
  $('#hTable').innerHTML = `<tr><th>ภาพ</th><th>วันที่</th><th>เวลา</th><th>ชื่อ-สกุล</th><th>ฝ่าย</th><th>ครั้งที่ (วัน)</th><th>มั่นใจ</th><th></th></tr>` +
    (evs.map(e => `<tr><td>${e.snapshot ? `<img class="snap" src="${snapUrl(e.snapshot)}" data-big="${snapUrl(e.snapshot)}">` : '✋'}</td>
      <td>${thShort(e.day)}</td><td>${hms(e.ts)}</td><td><b>${esc(e.name)}</b></td><td>${deptEmoji(e.dept)} ${esc(e.dept)}</td>
      <td><span class="badge">${e.count_today}</span></td><td>${e.score ? `<span class="badge ${e.score > .5 ? 'g' : 'y'}">${(e.score*100).toFixed(0)}%</span>` : '<span class="badge b">ด้วยมือ</span>'}</td>
      <td><button class="btn sm danger" data-del="${e.id}">🗑️</button></td></tr>`).join('') || '<tr><td colspan=8><div class="empty"><div class="e">📭</div>ไม่มีข้อมูล</div></td></tr>');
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
  const r = await (await fetch('/api/identify', {method: 'POST', body: file})).json();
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
  segSet('#sDriveMode', CFG.drive_mode); segSet('#sCamMode', CFG.camera_mode); segSet('#sModel', CFG.rec_model); segSet('#sDet', String(CFG.det_size));
  modeVis();
  $('#lnkSheet').href = CFG.sheet_url || '#';
  const s = STATUS.sheet || {};
  $('#sheetStatus').innerHTML = `📬 ส่งแล้ว ${s.sent || 0} · รอส่ง ${s.pending || 0} · ล้มเหลว ${s.failed || 0}${s.last_error ? `<br>⚠️ ${esc(s.last_error)}` : ''}`;
  const sy = STATUS.sync || {};
  $('#syncMsg').textContent = sy.message || 'พร้อม';
}
function segSet(id, v) { $$(id + ' button').forEach(b => b.classList.toggle('on', b.dataset.v === v)); }
function segGet(id) { return $(id + ' button.on')?.dataset.v; }
['#sDriveMode', '#sCamMode', '#sModel', '#sDet'].forEach(id => $$(id + ' button').forEach(b => b.onclick = () => { segSet(id, b.dataset.v); modeVis(); }));
function modeVis() {
  const m = segGet('#sDriveMode'), c = segGet('#sCamMode');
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
  b.drive_mode = segGet('#sDriveMode'); b.camera_mode = segGet('#sCamMode'); b.rec_model = segGet('#sModel'); b.det_size = Number(segGet('#sDet'));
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
  else toast('🚀', 'เริ่มซิงก์ข้อมูล', 'ดูความคืบหน้าที่ ⚙️ ตั้งค่า', 'ok');
}
$('#btnSync').onclick = () => startSync(true);
$('#btnSync2').onclick = () => startSync(true);
$('#btnReenroll').onclick = () => startSync(false);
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

/* ================================================================== theme + kiosk */
$('#btnTheme').onclick = async () => { CFG.theme = CFG.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = CFG.theme;
  $('#btnTheme').textContent = CFG.theme === 'dark' ? '☀️' : '🌙'; await api.post('/api/config', {theme: CFG.theme}); };
$('#btnKiosk').onclick = () => {
  document.body.classList.toggle('kiosk'); showPage('live');
  if (document.body.classList.contains('kiosk')) { document.documentElement.requestFullscreen?.().catch(() => {}); toast('🖥️', 'โหมด Kiosk', 'กด Esc เพื่อออก'); }
  else document.exitFullscreen?.().catch(() => {});
};
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement) document.body.classList.remove('kiosk'); });
document.addEventListener('keydown', e => { if (e.key === 'F2') $('#btnKiosk').click(); });

/* ================================================================== boot */
(async function boot() {
  try { await refreshStatus(); } catch (e) { toast('❌', 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้', esc(e.message), 'err'); }
  connectWS();
  loadToday().catch(() => {});
  setInterval(() => { if (new Date().getHours() === 0 && new Date().getMinutes() === 0) loadToday(); }, 60000);
  const [g, e] = greeting();
  setTimeout(() => toast(e, `${g}ค่ะ 😊`, 'ระบบ Face PWK intelligent พร้อมทำงาน', 'ok'), 600);
})();
