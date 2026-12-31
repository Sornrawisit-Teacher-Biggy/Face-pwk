/**
 * Face PWK intelligent · Apps Script bridge (by BiGgy TeaCher)
 * ---------------------------------------------------------------
 * ติดตั้งในไฟล์ Google Sheet "Face PWK intelligent" → ส่วนขยาย → Apps Script
 *  1) วางโค้ดนี้แทนของเดิม แล้วกด บันทึก
 *  2) เลือกฟังก์ชัน setup แล้วกด ▶ เรียกใช้ (อนุญาตสิทธิ์) → ดู TOKEN ในบันทึกการดำเนินการ
 *  3) ทำให้ใช้งานได้ → การทำให้ใช้งานได้รายการใหม่ → ประเภท "เว็บแอป"
 *       เรียกใช้ในฐานะ: ฉัน · ผู้มีสิทธิ์เข้าถึง: ทุกคน  → คัดลอก URL (ลงท้าย /exec)
 *  4) นำ URL และ TOKEN ไปใส่ในหน้า ⚙️ ตั้งค่า ของโปรแกรม
 *
 * Endpoints
 *   GET  ?action=list&folder=ID&token=..  รายชื่อไฟล์รูปทั้งหมดในโฟลเดอร์ (รวมโฟลเดอร์ย่อย)
 *   GET  ?action=file&id=ID&token=..      เนื้อไฟล์ (base64) ใช้เมื่อโหลดตรงไม่ได้
 *   POST {action:"log", events:[...]}     บันทึกการเข้าห้องลงชีต
 *   POST {action:"roster", persons:[...]} อัปเดตรายชื่อบุคลากร
 *   POST {action:"ping"}                  ทดสอบการเชื่อมต่อ
 */
var LOG_SHEET = 'บันทึกการเข้าห้อง';
var SUM_SHEET = 'สรุปรายวัน';
var ROSTER_SHEET = 'รายชื่อบุคลากร';
var ORANGE = '#F26522';

function setup() {
  var props = PropertiesService.getScriptProperties();
  var token = props.getProperty('TOKEN');
  if (!token) {
    token = Utilities.getUuid().replace(/-/g, '').slice(0, 24);
    props.setProperty('TOKEN', token);
  }
  ensureSheets_();
  DriveApp.getRootFolder(); // ask for Drive permission
  Logger.log('✅ TOKEN ของคุณคือ: ' + token);
  Logger.log('นำ TOKEN นี้ไปใส่ในโปรแกรม Face PWK intelligent → ตั้งค่า');
  return token;
}

function json_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

function checkToken_(t) {
  var token = PropertiesService.getScriptProperties().getProperty('TOKEN');
  if (!token) throw new Error('ยังไม่ได้รันฟังก์ชัน setup');
  if (t !== token) throw new Error('TOKEN ไม่ถูกต้อง');
}

function doGet(e) {
  try {
    var p = e.parameter || {};
    checkToken_(p.token);
    if (p.action === 'list') return json_({ok: true, files: listFiles_(p.folder)});
    if (p.action === 'file') {
      var f = DriveApp.getFileById(p.id);
      return json_({ok: true, name: f.getName(), mime: f.getMimeType(),
                    b64: Utilities.base64Encode(f.getBlob().getBytes())});
    }
    if (p.action === 'ping') return json_({ok: true, sheet: SpreadsheetApp.getActive().getName()});
    return json_({ok: false, error: 'unknown action'});
  } catch (err) {
    return json_({ok: false, error: String(err && err.message || err)});
  }
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    var body = JSON.parse(e.postData.contents || '{}');
    checkToken_(body.token);
    lock.waitLock(20000);
    if (body.action === 'ping') return json_({ok: true, sheet: SpreadsheetApp.getActive().getName(), time: new Date()});
    if (body.action === 'log') return json_({ok: true, written: writeLogs_(body.events || [])});
    if (body.action === 'roster') return json_({ok: true, written: writeRoster_(body.persons || [])});
    return json_({ok: false, error: 'unknown action'});
  } catch (err) {
    return json_({ok: false, error: String(err && err.message || err)});
  } finally {
    try { lock.releaseLock(); } catch (x) {}
  }
}

function listFiles_(folderId) {
  var out = [];
  function walk(folder, path) {
    var files = folder.getFiles();
    while (files.hasNext()) {
      var f = files.next();
      var mime = f.getMimeType();
      if (mime.indexOf('image/') !== 0) continue;
      out.push({id: f.getId(), name: f.getName(), path: path, mime: mime,
                modified: f.getLastUpdated().toISOString(), size: f.getSize()});
    }
    var subs = folder.getFolders();
    while (subs.hasNext()) {
      var s = subs.next();
      walk(s, path.concat([s.getName()]));
    }
  }
  walk(DriveApp.getFolderById(folderId), []);
  return out;
}

function header_(sh, cols) {
  if (sh.getLastRow() === 0) {
    sh.appendRow(cols);
    sh.getRange(1, 1, 1, cols.length).setBackground(ORANGE).setFontColor('#ffffff').setFontWeight('bold');
    sh.setFrozenRows(1);
  }
}

function ensureSheets_() {
  var ss = SpreadsheetApp.getActive();
  var log = ss.getSheetByName(LOG_SHEET) || ss.insertSheet(LOG_SHEET, 0);
  header_(log, ['รหัสเหตุการณ์', 'วันที่', 'เวลา', 'ชื่อ-สกุล', 'กลุ่มสาระ/ฝ่าย', 'ครั้งที่ (วันนี้)',
                'ครั้งที่ (สะสม)', 'ความมั่นใจ', 'ห้อง', 'บันทึกโดย', 'อารมณ์ขณะเข้า']);
  if (log.getRange(1, 11).getValue() === '') {   // sheets created by v1.0 get the new column
    log.getRange(1, 11).setValue('อารมณ์ขณะเข้า').setBackground(ORANGE).setFontColor('#ffffff').setFontWeight('bold');
  }
  var sum = ss.getSheetByName(SUM_SHEET) || ss.insertSheet(SUM_SHEET, 1);
  header_(sum, ['วันที่', 'ชื่อ-สกุล', 'กลุ่มสาระ/ฝ่าย', 'จำนวนครั้ง', 'เข้าครั้งแรก', 'เข้าล่าสุด']);
  var ros = ss.getSheetByName(ROSTER_SHEET) || ss.insertSheet(ROSTER_SHEET, 2);
  header_(ros, ['รหัส', 'ชื่อ-สกุล', 'กลุ่มสาระ/ฝ่าย', 'จำนวนรูป', 'ใบหน้าที่ใช้ได้', 'อัปเดต']);
  return {log: log, sum: sum, ros: ros};
}

function writeLogs_(events) {
  if (!events.length) return 0;
  var s = ensureSheets_();
  // de-duplicate by event id (the PC retries if the network drops)
  var existing = {};
  var n = s.log.getLastRow();
  if (n > 1) {
    s.log.getRange(2, 1, n - 1, 1).getValues().forEach(function (r) { existing[String(r[0])] = true; });
  }
  var rows = [];
  events.forEach(function (ev) {
    if (existing[String(ev.event_id)]) return;
    rows.push([ev.event_id, ev.date, ev.time, ev.name, ev.dept, ev.count_today, ev.count_total,
               ev.score ? Math.round(ev.score * 100) + '%' : '-', ev.room || '', ev.manual ? 'ผู้ดูแล' : 'กล้อง AI',
               ev.emotion || '-']);
  });
  if (rows.length) {
    s.log.getRange(s.log.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
    events.forEach(function (ev) { upsertSummary_(s.sum, ev); });
  }
  return rows.length;
}

function upsertSummary_(sh, ev) {
  var n = sh.getLastRow();
  if (n > 1) {
    var vals = sh.getRange(2, 1, n - 1, 2).getDisplayValues();
    for (var i = vals.length - 1; i >= 0; i--) {
      if (vals[i][0] === ev.date && vals[i][1] === ev.name) {
        sh.getRange(i + 2, 4).setValue(ev.count_today);
        sh.getRange(i + 2, 6).setValue(ev.time);
        return;
      }
    }
  }
  sh.appendRow([ev.date, ev.name, ev.dept, ev.count_today, ev.time, ev.time]);
}

function writeRoster_(persons) {
  var s = ensureSheets_();
  var n = s.ros.getLastRow();
  if (n > 1) s.ros.getRange(2, 1, n - 1, 6).clearContent();
  var now = new Date();
  var rows = persons.map(function (p) { return ["'" + (p.code || ''), p.name, p.dept, p.photos, p.faces, now]; });
  if (rows.length) s.ros.getRange(2, 1, rows.length, 6).setValues(rows);
  return rows.length;
}
