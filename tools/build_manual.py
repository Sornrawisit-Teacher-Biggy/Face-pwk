"""Build the user manual from one source into two files:

  facepwk/static/manual.html  the in-app manual (📘 คู่มือ), flowcharts drawn with CSS, prints well
  docs/MANUAL.md              the same manual for GitHub, flowcharts as Mermaid

Run:  python tools/build_manual.py      (after editing the SECTIONS below)
No student names, photos or roster links belong here: the repository is public.
"""
from __future__ import annotations

import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from facepwk import __version__  # noqa: E402
from facepwk.changelog import RELEASE_DATE  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# A flow is a list of steps, top to bottom:
#   "text"                         a process box
#   ("start", "text")              start / end (rounded)
#   ("io", "text")                 input / output (slanted)
#   ("q", "question", "yes", "no", ["steps on the no side"], "back to")
#                                  a decision: the main line continues on "yes";
#                                  the "no" side runs its steps and then goes back (or ends) as told
SECTIONS = [
    {
        "id": "overview", "icon": "🧭", "title": "ภาพรวมระบบ",
        "purpose": "Face PWK intelligent คือโปรแกรมจดจำใบหน้าที่ทำงานในเครื่องคอมพิวเตอร์ของโรงเรียน 100% "
                   "ใช้กล้องตัวเดียวทำได้ 3 ระบบ: 📋 เช็คชื่อกิจกรรม · 🚪 ใครเข้าห้องบ้าง · 😊 วันนี้คุณยิ้มหรือยัง "
                   "พร้อมแดชบอร์ด ประวัติ ส่งออก CSV และส่งบันทึกเข้า Google Sheet",
        "who": [("ทุกคน (ไม่ต้องเข้าสู่ระบบ)", "หน้า 🎥 สแกนสด และ 📘 คู่มือ"),
                ("เจ้าหน้าที่ / หัวหน้ากลุ่ม", "แดชบอร์ด ประวัติ บุคลากร ข้อมูลเชิงลึก เริ่มเช็คชื่อ บันทึกเข้าด้วยตนเอง ส่งออก CSV"),
                ("👑 ผู้ดูแลระบบ", "ทุกอย่าง รวมถึง ⚙️ ตั้งค่า จัดการเมนู จัดการข้อมูล บัญชีผู้ใช้ และลงทะเบียนใบหน้า")],
        "flow": [("start", "เปิดโปรแกรม (start.bat / start.command)"), "เบราว์เซอร์เปิด http://localhost:8765 เอง",
                 ("q", "มีรูปใบหน้าในระบบแล้ว?", "มี", "ยังไม่มี",
                  ["ผู้ดูแลเตรียมรูปและรายชื่อ (หัวข้อ 3)"], "กลับมาที่หน้าสแกน"),
                 "เลือกระบบ 1 · 2 · 3 ที่แถบด้านบน", "ให้ผู้ใช้มองกล้อง ระบบจดจำและบันทึกเอง",
                 ("io", "ดูผลที่ 📊 แดชบอร์ด / 📜 ประวัติ / CSV / Google Sheet"), ("start", "จบ")],
        "steps": [
            "ดับเบิลคลิก **start.bat** (Windows) หรือ **start.command** (Mac) หรือทางลัด Face PWK intelligent บนเดสก์ท็อป",
            "รอหน้าเว็บเปิดขึ้นมา (ครั้งแรกอาจใช้เวลา 10–30 วินาที เพราะโหลดโมเดล AI) หน้าแรกคือ 🎥 สแกนสด",
            "เมนูด้านบน: 🎥 สแกนสด · 📊 แดชบอร์ด · 👥 บุคลากร · 📜 ประวัติการเข้า · 🧠 ข้อมูลเชิงลึก · 📘 คู่มือ · ⚙️ ตั้งค่า "
            "(ผู้ดูแลระบบเปลี่ยนชื่อ ซ่อน หรือเรียงใหม่ได้)",
            "ปุ่มเลือกระบบ 📋 🚪 😊 อยู่ในแถบเดียวกัน (หรือกดเลข 1 2 3 บนแป้นพิมพ์)",
            "ไฟสถานะมุมขวาบน: 🟢 กล้อง · 🟢 AI (จำนวนคนในระบบ) · 🟢 Sheet · ปุ่ม 🔐 เข้าสู่ระบบ",
        ],
        "tips": ["ปิดหน้าต่างดำ (Terminal / Command Prompt) = ปิดโปรแกรม ให้เปิดค้างไว้ระหว่างใช้งาน",
                 "ข้อมูลทั้งหมดอยู่ในโฟลเดอร์ data ของเครื่องนี้ ไม่ส่งภาพกล้องออกอินเทอร์เน็ต"],
    },
    {
        "id": "install", "icon": "💻", "title": "ติดตั้งและเข้าสู่ระบบครั้งแรก",
        "purpose": "ติดตั้งโปรแกรม โมเดล AI และตั้งรหัสผ่านบัญชีผู้ดูแลหลัก Admin424 (ทำครั้งเดียวต่อเครื่อง)",
        "who": [("ผู้ดูแลระบบ", "ติดตั้ง ตั้งรหัสผ่าน Admin424 และเพิ่มบัญชีทีมงาน")],
        "flow": [("start", "ดาวน์โหลด ZIP จาก GitHub แล้วแตกไฟล์"),
                 "Windows: ดับเบิลคลิก install.bat · Mac: คลิกขวา install.command → Open",
                 ("q", "มี Python แล้ว?", "มี", "ยังไม่มี", ["ตัวติดตั้งลง Python 3.12 ให้"], "ติดตั้งต่อ"),
                 "ติดตั้งไลบรารี + ดาวน์โหลดโมเดล AI (~720 MB)", "เปิด start.bat / start.command",
                 "กดแท็บใดก็ได้ เช่น 📊 แดชบอร์ด", ("io", "ตั้งรหัสผ่าน Admin424 (8–64 ตัว มีอังกฤษและตัวเลข)"),
                 "⚙️ ตั้งค่า → 👥 บัญชีผู้ใช้ → ➕ เพิ่มบัญชีทีมงาน", ("start", "พร้อมใช้งาน")],
        "steps": [
            "ต้องมี: Windows 10/11 หรือ macOS 11 ขึ้นไป · RAM 8 GB ขึ้นไป · อินเทอร์เน็ต (ตอนติดตั้ง) · กล้อง USB/กล้องโน้ตบุ๊ก/กล้อง IP",
            "ที่หน้า GitHub กด **Code → Download ZIP** แล้วแตกไฟล์ (Mac: ดับเบิลคลิกไฟล์ ZIP)",
            "Windows: ดับเบิลคลิก **install.bat** · Mac: **คลิกขวา** install.command → **Open** → **Open** "
            "(ถ้าไม่ทำงาน เปิด Terminal พิมพ์ `bash ` แล้วลากไฟล์ install.command มาวาง กด Enter)",
            "รอจนขึ้นว่าติดตั้งเสร็จ ระบบสร้างทางลัด Face PWK intelligent บนเดสก์ท็อป",
            "เปิดโปรแกรม (Mac ครั้งแรกจะถามสิทธิ์กล้องให้ Terminal → กด OK)",
            "กดแท็บใดก็ได้ หน้าต่าง **🛡️ ตั้งค่าครั้งแรก** จะขึ้น → ตั้งรหัสผ่านบัญชี **Admin424**",
            "เพิ่มบัญชีให้ครูท่านอื่นที่ ⚙️ ตั้งค่า → 👥 บัญชีผู้ใช้ (เลือกบทบาท เจ้าหน้าที่ / หัวหน้ากลุ่ม / ผู้ดูแลระบบ)",
        ],
        "tips": ["อัปเดตเวอร์ชันใหม่: ดาวน์โหลด ZIP ใหม่ แตกไฟล์ทับของเดิม (โฟลเดอร์ data และ staff_photos อยู่ครบ) แล้วรัน install อีกครั้ง",
                 "ลืมรหัสผ่าน Admin424: เปิด Terminal/Command Prompt ในโฟลเดอร์โปรแกรม รัน "
                 "`.venv\\Scripts\\python -m facepwk.auth` (Mac: `.venv/bin/python -m facepwk.auth`) แล้วตั้งรหัสใหม่",
                 "กรอกรหัสผ่านผิด 8 ครั้งใน 15 นาที ระบบระงับชั่วคราว 15 นาที · เข้าสู่ระบบแล้วอยู่ได้ 12 ชั่วโมง"],
    },
    {
        "id": "data", "icon": "🖼️", "title": "เตรียมรูปใบหน้าและรายชื่อ",
        "purpose": "ให้ระบบรู้ว่าใบหน้าไหนคือใคร: รูปใบหน้า (บุคลากรและนักเรียน) + รายชื่อ (ชั้น/ห้อง เลขที่ กลุ่มสาระ ตำแหน่ง)",
        "who": [("👑 ผู้ดูแลระบบ", "⚙️ ตั้งค่า → ⚙️ ตั้งค่าระบบ → การ์ด 💻 โฟลเดอร์รูป และ 🎒 รายชื่อนักเรียนและบุคลากร")],
        "flow": [("start", "เริ่ม"),
                 ("q", "มีรูปอยู่บน Google Drive?", "มี", "ไม่มี",
                  ["คัดลอกรูปใส่โฟลเดอร์ staff_photos เอง (📂 เปิดโฟลเดอร์)"], "ไปสแกนโฟลเดอร์"),
                 "วางลิงก์โฟลเดอร์ Drive (บุคลากร / นักเรียน)", "กด ☁️⬇️ นำเข้าจาก Google Drive / นำเข้ารูปนักเรียน",
                 "กด 🔄 สแกนโฟลเดอร์และวิเคราะห์ (ระบบทำเองทุก 10 นาที)",
                 "วางลิงก์ Google Sheet รายชื่อ → ⬇️ นำเข้ารายชื่อ (หรือ 📤 อัปโหลด .xlsx)",
                 ("q", "ทุกใบหน้าจับคู่กับรายชื่อได้?", "ได้", "ไม่ได้",
                  ["🔎 ดูชื่อที่ยังจับคู่ไม่ได้ → แก้ชื่อไฟล์รูปให้ตรง"], "สแกนใหม่"),
                 ("start", "พร้อมจดจำ")],
        "steps": [
            "ตั้งชื่อไฟล์รูปเป็นชื่อ-สกุลของเจ้าของใบหน้า เช่น `0301นางสาวใจดี  มีสุข.jpg` (ตัวเลขข้างหน้าคือรหัส ใส่หรือไม่ก็ได้)",
            "บุคลากร: แยกโฟลเดอร์ย่อยตามกลุ่มสาระ/ฝ่าย ชื่อโฟลเดอร์จะเป็นชื่อฝ่าย · รูปเพิ่มของคนเดิมใส่ชื่อเดิมต่อท้าย (2), (3)",
            "นักเรียน: โฟลเดอร์ ม.1 … ม.6 › ม.1-1 … › `ด.ญ.ชื่อ นามสกุล.jpg` ระบบอ่านชั้น/ห้องจากชื่อโฟลเดอร์",
            "ลิงก์ Drive และ Google Sheet ต้องแชร์แบบ **ทุกคนที่มีลิงก์ดูได้** หรือใช้โหมด ⚡ Apps Script สำหรับโฟลเดอร์ส่วนตัว",
            "รายชื่อ (Google Sheet / Excel) ต้องมีหัวคอลัมน์ **ชื่อ-นามสกุล** · นักเรียนมี ชั้น/ห้อง/เลขที่ · บุคลากรมี ตำแหน่ง/กลุ่มสาระ",
            "ดูผลที่การ์ด 🎒 รายชื่อ: จำนวนนักเรียน ห้อง บุคลากร และจำนวนใบหน้าที่จับคู่ได้",
        ],
        "tips": ["ยิ่งมีหลายรูป หลายมุม ต่อคน ระบบยิ่งแม่น · ใช้รูปหน้าตรง ชัด ไม่ใส่แว่นดำ/หน้ากาก",
                 "ระบบอ่านเฉพาะ ชื่อ ชั้น เลขที่ รหัส กลุ่มสาระ ตำแหน่ง ไม่อ่านวันเกิด เลขบัตรประชาชน เบอร์โทร",
                 "ลิงก์โฟลเดอร์และรายชื่อเก็บในเครื่องนี้เท่านั้น ไม่อยู่ในโค้ดบน GitHub"],
    },
    {
        "id": "activity", "icon": "📋", "title": "ระบบที่ 1 · เช็คชื่อกิจกรรม",
        "purpose": "เช็คชื่อนักเรียน/บุคลากรในกิจกรรม เช่น หน้าเสาธง พัฒนาผู้เรียน เรียนรายวิชา ทีละหลายคนพร้อมกัน "
                   "พร้อมรายชื่อคนที่ยังไม่มา และดาวน์โหลด CSV",
        "who": [("เจ้าหน้าที่ขึ้นไป", "เริ่ม/จบการเช็คชื่อ เช็คชื่อด้วยมือ ยกเลิกเช็คชื่อที่ผิด ดาวน์โหลด CSV"),
                ("👑 ผู้ดูแลระบบ", "เพิ่ม/ลบประเภทกิจกรรม (🧭 จัดการเมนู) ดู/ลบประวัติการเช็คชื่อ (🗂️ จัดการข้อมูล)")],
        "flow": [("start", "กดปุ่ม 📋 เช็คชื่อ (หรือเลข 1)"), ("io", "เลือกกิจกรรม + ชื่อวิชา + ชั้น/ห้อง (เช่น ม.1/2)"),
                 "กด ▶️ เริ่มเช็คชื่อ", "ให้นักเรียนเดินผ่าน/มองกล้อง ระบบเช็คชื่อเอง ☑️",
                 ("q", "ยังมีคนที่ระบบไม่พบ?", "ไม่มี", "มี",
                  ["แท็บ ⏳ ยังไม่พบ → แตะชื่อ → ✋ เช็คชื่อด้วยมือ"], "ตรวจอีกครั้ง"),
                 "กด ⏹️ จบการเช็คชื่อ", ("io", "⬇️ ดาวน์โหลด CSV (มา / ไม่พบ / เวลา)"), ("start", "จบ")],
        "steps": [
            "ที่หน้า 🎥 สแกนสด กดปุ่ม **📋 เช็คชื่อ** (ต้องเข้าสู่ระบบ)",
            "เลือกประเภทกิจกรรม ใส่ชื่อวิชา/กิจกรรม (ไม่ใส่ก็ได้) และชั้น/ห้องที่ต้องมา เช่น `ม.1/2` · `ม.1/2, ม.1/3` · `ม.1` (ทั้งระดับ) "
            "ไม่ใส่ = เช็คทุกคนที่กล้องเห็น",
            "กด **▶️ เริ่มเช็คชื่อ** แล้วให้นักเรียนหันหน้าเข้ากล้อง ระบบแสดง ☑️ บนกรอบหน้าและเพิ่มชื่อในแท็บ ✅ มาแล้ว",
            "แท็บ **⏳ ยังไม่พบ** แสดงรายชื่อที่ยังไม่มาตามไฟล์รายชื่อ → แตะชื่อเพื่อเช็คด้วยมือ (เช่น ใส่หน้ากาก)",
            "ถ้าเช็คชื่อผิดคน: แตะชื่อในแท็บ ✅ มาแล้ว → **ยกเลิกเช็คชื่อ**",
            "กด **⏹️ จบการเช็คชื่อ** แล้วกด ⬇️ CSV (เปิดด้วย Excel ได้ มีทั้งคนที่มาและไม่พบ)",
            "ดูย้อนหลัง/ดาวน์โหลด/ลบ ได้ที่ ⚙️ ตั้งค่า → 🗂️ จัดการข้อมูล → 📋 ประวัติการเช็คชื่อกิจกรรม",
        ],
        "tips": ["กลุ่มใหญ่ (หน้าเสาธง): ตั้งกล้อง Full HD สูงกว่าศีรษะเล็กน้อย ให้นักเรียนเดินผ่านทีละแถว หรือหมุนกล้องกวาดช้า ๆ ตามคำแนะนำบนจอ",
                 "ปิดเสียงอ่านชื่อได้ที่ ⚙️ → 🎛️ โหมดการทำงาน (ค่าเริ่มต้นปิด เพราะคนเยอะ)",
                 "เริ่มเช็คชื่อใหม่ ระบบจะปิดการเช็คชื่อครั้งก่อนที่ยังค้างให้อัตโนมัติ"],
    },
    {
        "id": "room", "icon": "🚪", "title": "ระบบที่ 2 · ใครเข้าห้องบ้าง",
        "purpose": "นับและบันทึกการเข้าห้องของบุคลากร/นักเรียน พร้อมเสียงทักทายเรียกชื่อ ป๊อปอัพต้อนรับ และแจ้งเตือนคนแปลกหน้า",
        "who": [("ทุกคน", "เปิดหน้าสแกนค้างไว้หน้าห้อง (ไม่ต้องเข้าสู่ระบบ)"),
                ("เจ้าหน้าที่ขึ้นไป", "✋ บันทึกเข้าด้วยตนเอง ดูประวัติ"), ("👑 ผู้ดูแลระบบ", "ลบรายการที่นับผิด ปรับเวลานับซ้ำ")],
        "flow": [("start", "มีคนเดินเข้ากล้อง"), "🟧 ตรวจพบใบหน้า → 🟨 กำลังยืนยัน (หลายเฟรม)",
                 ("q", "ตรงกับคนในระบบ?", "ตรง", "ไม่ตรง", ["🟥 แจ้งเตือนคนแปลกหน้า + เก็บภาพ"], "จบ"),
                 ("q", "หายไปเกิน 120 วินาที?", "ใช่", "ไม่", ["ไม่นับซ้ำ (ยังอยู่ในห้อง)"], "จบ"),
                 "🟩 บันทึกการเข้า ครั้งที่ N ของวัน", ("io", "เสียงทักทาย + ป๊อปอัพ + ส่ง Google Sheet"), ("start", "จบ")],
        "steps": [
            "กดปุ่ม **🚪 เข้าห้อง** (หรือเลข 2) · ติดกล้องหันเข้าหาประตู ระดับสายตา ห่าง 1.5–3 เมตร ไม่ย้อนแสง",
            "สีกรอบ: 🟧 ตรวจจับ · 🟨 กำลังยืนยัน · 🟩 ยืนยันแล้ว · 🟥 ไม่อยู่ในฐานข้อมูล",
            "ด้านขวาแสดงจำนวนครั้งที่เข้าวันนี้ จำนวนคน (ไม่ซ้ำ) และรายการล่าสุด",
            "กล้องจับไม่ได้ (ใส่หน้ากาก): กด **✋ บันทึกเข้าด้วยตนเอง** → ค้นหาชื่อ → บันทึก",
            "นับผิด: 📜 ประวัติการเข้า → 🗑️ ลบรายการนั้น (ผู้ดูแลระบบ)",
        ],
        "tips": ["ปรับเวลา \"นับเป็นเข้าครั้งใหม่\" ได้ที่ ⚙️ → 🧠 ความฉลาดของ AI (นับซ้ำบ่อยเกินไป → เพิ่มเวลา)",
                 "🔇 ปิดเสียงเฉพาะจอนี้ได้ที่ปุ่มบนภาพ หรือกด V"],
    },
    {
        "id": "smile", "icon": "😊", "title": "ระบบที่ 3 · วันนี้คุณยิ้มหรือยัง?",
        "purpose": "กิจกรรมสร้างรอยยิ้ม: ระบบจะบอกชื่อเมื่อผู้ใช้ยิ้มให้กล้อง บันทึกรอยยิ้มแรกของแต่ละคนในแต่ละวัน และระดับความสุขเฉลี่ย",
        "who": [("ทุกคน", "ยิ้มให้กล้อง ดูรอยยิ้มล่าสุด"), ("👑 ผู้ดูแลระบบ", "ปรับความชัดของรอยยิ้มที่นับ")],
        "flow": [("start", "กดปุ่ม 😊 ยิ้มหรือยัง (เลข 3)"), "ระบบจำหน้าได้ แต่ยังไม่บอกชื่อ",
                 ("q", "ยิ้มชัดพอ?", "ยิ้มแล้ว", "ยังไม่ยิ้ม", ["ขึ้นข้อความ \"ยิ้มให้กล้องหน่อยนะ\" + เสียงชวนยิ้ม"], "รอยิ้ม"),
                 ("io", "บอกชื่อ + อีโมจิลอย + ระดับความสุข"), "บันทึกรอยยิ้มแรกของวันนี้", ("start", "จบ")],
        "steps": [
            "กดปุ่ม **😊 ยิ้มหรือยัง** (หรือเลข 3)",
            "ให้ผู้ใช้มองกล้องแล้วยิ้ม ระบบจะบอกชื่อหลังจากยิ้มเท่านั้น (ยิ้มก่อน แล้วตามด้วยชื่อ)",
            "ด้านขวาแสดงจำนวนคนที่ยิ้มวันนี้ ระดับความสุขเฉลี่ย และรอยยิ้มล่าสุด",
            "ปรับ \"ต้องยิ้มชัดแค่ไหนถึงนับว่ายิ้ม\" ที่ ⚙️ → 🎛️ โหมดการทำงาน (สูง = ต้องยิ้มกว้าง)",
        ],
        "tips": ["เป็นการประเมินจากสีหน้าในขณะนั้นเท่านั้น ไม่ใช่การวัดสภาพจิตใจจริง ไม่ควรใช้ประเมินบุคคล"],
    },
    {
        "id": "live", "icon": "🎥", "title": "หน้าจอสแกนสด เต็มจอ และปุ่มลัด",
        "purpose": "ใช้หน้าจอสแกนให้เต็มประสิทธิภาพ: โหมดเต็มจอ Kiosk หยุดชั่วคราว บันทึกภาพ และปุ่มลัดแป้นพิมพ์",
        "who": [("ทุกคน", "ใช้ปุ่มบนภาพและปุ่มลัด · บางปุ่ม (เช่น หยุดชั่วคราว ลงทะเบียน) ต้องเข้าสู่ระบบ")],
        "flow": [("start", "เปิดหน้า 🎥 สแกนสด"), "เลือกระบบ 1 · 2 · 3", "กด ⛶ เต็มจอ (F) หรือ 🖥️ Kiosk (F2)",
                 "ระบบทำงานต่อเนื่อง จอไม่ดับเอง", ("q", "ต้องหยุดสักครู่?", "ไม่", "ใช่", ["กด Space หยุด / กดอีกครั้งทำงานต่อ"], "ทำงานต่อ"),
                 ("start", "กด Esc เพื่อออกจากเต็มจอ")],
        "steps": [
            "**⛶ เต็มจอ** (ปุ่มบนภาพ, กด F หรือดับเบิลคลิกภาพ): ภาพกล้องเต็มจอ พร้อมนาฬิกา ตัวเลขสรุป และแถบชื่อล่าสุด",
            "**🖥️ Kiosk** (ปุ่มมุมขวาบน หรือ F2): ซ่อนเมนูทั้งหมด เหมาะกับจอหน้าห้อง",
            "ปุ่มลัด: `F` เต็มจอ · `1` `2` `3` เปลี่ยนระบบ · `Space` หยุด/ทำงานต่อ · `V` เปิด/ปิดเสียง · `P` บันทึกภาพหน้าจอ · `F2` Kiosk · `?` ดูทั้งหมด",
            "**📸** บันทึกภาพหน้าจอกล้องพร้อมกรอบชื่อเป็นไฟล์ PNG",
            "**➕ ลงทะเบียนใบหน้าจากกล้อง** ให้บุคคลยืนคนเดียว มองกล้อง ขยับหน้าซ้าย-ขวาช้า ๆ (ระบบเก็บ 6 มุมมอง)",
        ],
        "tips": ["ถ้าภาพกระตุก: ⚙️ → 🧠 เลือกความละเอียดการตรวจจับต่ำลง หรือโมเดล ⚡ เร็ว",
                 "ใช้กล้องของเบราว์เซอร์ได้: ⚙️ → 📷 กล้อง → 🌐 กล้องผ่านเบราว์เซอร์"],
    },
    {
        "id": "reports", "icon": "📊", "title": "แดชบอร์ด ประวัติ และรายงาน",
        "purpose": "ดูสรุปการเข้าห้องรายวัน/รายสัปดาห์/รายเดือน ค้นประวัติ และส่งออก CSV หรือพิมพ์รายงาน",
        "who": [("เจ้าหน้าที่ขึ้นไป", "ดูทุกรายงาน ส่งออก CSV พิมพ์"), ("👑 ผู้ดูแลระบบ", "ลบรายการที่นับผิด")],
        "flow": [("start", "เข้าสู่ระบบ"), "📊 แดชบอร์ด: เลือกวัน ◀ ▶ 📅", "📜 ประวัติการเข้า: เลือกช่วงวัน + คน → 🔎 แสดง",
                 ("q", "ต้องการไฟล์?", "ใช่", "ไม่", ["ดูบนจอ หรือ 🖨️ พิมพ์"], "จบ"),
                 ("io", "⬇️ CSV รายละเอียด / ⬇️ CSV สรุปรายคน"), ("start", "เปิดด้วย Excel / Google Sheets")],
        "steps": [
            "**📊 แดชบอร์ด**: จำนวนครั้ง จำนวนคน % ของบุคลากร ช่วงเวลาที่คนเข้ามากที่สุด คนแรกของวัน กราฟรายชั่วโมง 7 วันย้อนหลัง ขาประจำประจำเดือน แยกตามฝ่าย และอารมณ์",
            "**📜 ประวัติการเข้า**: เลือก ตั้งแต่–ถึง และบุคคล → 🔎 แสดง · คลิกรูปเพื่อดูภาพขณะเข้า · ด้านขวาคือใบหน้าที่ไม่รู้จัก",
            "**⬇️ CSV รายละเอียด** ทุกครั้งที่เข้า · **⬇️ CSV สรุปรายคน** จำนวนครั้ง ครั้งแรก ครั้งล่าสุด · **🖨️ พิมพ์** หน้าจอรายงาน",
            "**📗 Google Sheet**: ถ้าเปิดบันทึกลงชีต ทุกการเข้าห้องจะส่งเข้าแผ่นงาน \"บันทึกการเข้าห้อง\" (เน็ตหลุดจะส่งซ้ำเอง)",
        ],
        "tips": ["ไฟล์ CSV มี BOM ภาษาไทยจึงเปิดใน Excel ได้ถูกต้องทันที"],
    },
    {
        "id": "people", "icon": "👥", "title": "บุคลากรและข้อมูลเชิงลึก",
        "purpose": "ดูรายชื่อและใบหน้าในระบบ เพิ่มรูป ลงทะเบียนจากกล้อง ปิดการจดจำรายบุคคล และตรวจสุขภาพฐานข้อมูลใบหน้า",
        "who": [("เจ้าหน้าที่ขึ้นไป", "ดูรายชื่อ ประวัติรายคน ทดสอบจากรูป"),
                ("👑 ผู้ดูแลระบบ", "เพิ่มรูป ลงทะเบียน ปิด/เปิดการจดจำ ล้างภาพจากกล้อง")],
        "flow": [("start", "👥 บุคลากร → ค้นหาชื่อ/ห้อง"), "คลิกการ์ดบุคคล",
                 ("q", "ใบหน้าใช้ได้ครบ?", "ครบ", "ไม่ครบ", ["📸 เพิ่มใบหน้าจากกล้อง หรือ 📤 เพิ่มรูปจากไฟล์"], "ตรวจอีกครั้ง"),
                 "🧠 ข้อมูลเชิงลึก: ตรวจรูปไม่มีหน้า / รูปผิดคน / หน้าคล้ายกัน", ("start", "ฐานข้อมูลพร้อม")],
        "steps": [
            "ค้นหาด้วยชื่อ หรือพิมพ์ห้อง เช่น `ม.1/2` · กรองตามฝ่าย · เรียงตามวันนี้/สะสม/ชื่อ (แสดงครั้งละ 400 คน)",
            "คลิกการ์ด: ดูรูปที่ใช้เรียนรู้ ประวัติล่าสุด · ปุ่ม 📸 เพิ่มใบหน้าจากกล้อง · 📤 เพิ่มรูป · ✋ บันทึกเข้า · ⏸️ ปิดการจดจำ · ♻️ ล้างภาพจากกล้อง",
            "**🧠 ข้อมูลเชิงลึก → 🧪 ทดสอบจากรูป**: ลากรูปมาวาง ระบบบอกว่าเป็นใคร พร้อมคะแนน 3 อันดับแรก",
            "**🩺 ตรวจสุขภาพฐานข้อมูล**: คนที่ยังไม่มีหน้าที่ใช้ได้ · รูปที่หาหน้าไม่เจอ · รูปที่อาจใส่ชื่อผิดคน · คู่ที่หน้าคล้ายกันมาก",
        ],
        "tips": ["คู่ที่หน้าคล้ายกัน (เช่น พี่น้อง ฝาแฝด) ควรเพิ่มรูปหลายมุมให้ทั้งสองคน"],
    },
    {
        "id": "settings", "icon": "⚙️", "title": "ตั้งค่าระบบ (กล้อง AI Google Sheet)",
        "purpose": "ปรับกล้อง ความแม่นยำของ AI โหมดการทำงาน Google Sheet และลูกเล่น",
        "who": [("👑 ผู้ดูแลระบบ", "⚙️ ตั้งค่า → ⚙️ ตั้งค่าระบบ แล้วกด 💾 บันทึกการตั้งค่า")],
        "flow": [("start", "⚙️ ตั้งค่า → ⚙️ ตั้งค่าระบบ"), "ปรับค่าในการ์ดที่ต้องการ", "กด 💾 บันทึกการตั้งค่า",
                 ("q", "ค่าถูกต้อง?", "ถูก", "ผิด", ["ระบบแจ้งเตือนว่าค่าไหนผิด ไม่บันทึกค่าใดเลย"], "แก้ไขค่า"),
                 ("start", "ใช้ค่าใหม่ทันที")],
        "steps": [
            "**📷 กล้อง**: กล้องที่ต่อกับเครื่อง (0, 1, 2 หรือ rtsp://...) / กล้องผ่านเบราว์เซอร์ · 🔍 ค้นหากล้อง · กลับภาพแบบกระจก · ชื่อห้อง · ชื่อหน่วยงาน",
            "**🧠 ความฉลาดของ AI**: โมเดล (🎯 แม่นยำสูง / ⚡ เร็ว) · เกณฑ์ยืนยันตัวตน (จำผิดคน → เพิ่ม, จำไม่ได้ → ลด) · "
            "จำนวนเฟรมก่อนยืนยัน · เวลานับเข้าครั้งใหม่ · ขนาดใบหน้าขั้นต่ำ · ความละเอียดการตรวจจับ · เรียนรู้เพิ่มจากกล้อง · วิเคราะห์อารมณ์",
            "**🤝 สองโมเดลช่วยกันตัดสิน** (เปิดไว้เป็นค่าเริ่มต้น): โมเดลที่เร็วกว่าดูทุกใบหน้าก่อน ถ้ายังไม่แน่ใจอีกโมเดลจะช่วยดู แล้วใช้คะแนนเฉลี่ย · "
            "หลังอัปเดตเป็น v1.9 ครั้งแรก ระบบจะดาวน์โหลดโมเดลที่สอง (304 MB) และวิเคราะห์รูปเดิมเพิ่มเองเบื้องหลัง ใช้งานได้ตามปกติระหว่างรอ",
            "**🎛️ โหมดการทำงาน**: อ่านชื่อตอนเช็คชื่อ · ขนาดหน้าขั้นต่ำตอนกลุ่มใหญ่ · ความชัดของรอยยิ้ม",
            "**📗 Google Sheet**: ติดตั้ง Apps Script (ดู apps_script/README.md) → ใส่ Web App URL + TOKEN → 🧪 ทดสอบการเชื่อมต่อ",
            "**🎨 ลูกเล่น**: เสียงทักทาย · เสียงแจ้งเตือน · พลุคนแรกของวัน · 🎬 ทดลองป๊อปอัพ",
        ],
        "tips": ["ค่าตัวเลขที่เว้นว่างจะคงค่าเดิมไว้ ค่าที่เกินช่วงจะถูกปรับให้อยู่ในช่วงที่ใช้ได้",
                 "เปลี่ยนโมเดล AI แล้วระบบจะวิเคราะห์รูปทั้งหมดใหม่ อาจใช้เวลาหลายนาที"],
    },
    {
        "id": "admin", "icon": "👑", "title": "ผู้ดูแลระบบ · เมนู ข้อมูล บัญชีผู้ใช้ และเวอร์ชัน",
        "purpose": "จัดการเมนูได้เองโดยไม่ต้องแก้โค้ด จัดการข้อมูลในเครื่อง สำรองข้อมูล จัดการบัญชีทีมงาน และดูเวอร์ชันของระบบ",
        "who": [("👑 ผู้ดูแลระบบ", "⚙️ ตั้งค่า → 🧭 จัดการเมนู · 🗂️ จัดการข้อมูล · 👥 บัญชีผู้ใช้ · ℹ️ เกี่ยวกับระบบ")],
        "flow": [("start", "⚙️ ตั้งค่า (บัญชีผู้ดูแลระบบ)"),
                 ("q", "ต้องการทำอะไร?", "จัดการเมนู", "อื่น ๆ",
                  ["🗂️ ข้อมูล: สำรอง ZIP / ล้างข้อมูลเก่า / ประวัติเช็คชื่อ", "👥 บัญชีผู้ใช้ · ℹ️ เกี่ยวกับระบบ"], "จบ"),
                 "🧭 ซ่อน/แสดง · เปลี่ยนชื่อ-ไอคอน · ▲▼ เรียงลำดับ", "➕ เพิ่มประเภทกิจกรรม / เมนูลิงก์",
                 "กด 💾 บันทึกเมนู", ("io", "ทุกจอเห็นเมนูใหม่ภายใน 15 วินาที"), ("start", "จบ")],
        "steps": [
            "**🧭 จัดการเมนู**: เมนูหลัก (ซ่อน/แสดง เปลี่ยนชื่อ ไอคอน ลำดับ · สแกนสดและตั้งค่าซ่อนไม่ได้) · "
            "ระบบสแกน 3 ระบบ (ซ่อนระบบที่ไม่ใช้ เปลี่ยนชื่อปุ่ม · เปิดไว้อย่างน้อย 1 ระบบ) · "
            "ประเภทกิจกรรมเช็คชื่อ (เพิ่ม/ลบ เช่น ⚽ กีฬาสี, ⛺ ลูกเสือ) · เมนูลิงก์ (ปุ่มเปิดเว็บ เช่น Google Sheet เว็บโรงเรียน) · "
            "กด 💾 บันทึกเมนู · ↩️ คืนค่าเริ่มต้น ได้ทุกเมื่อ",
            "**🗂️ จัดการข้อมูล**: ดูจำนวนข้อมูลในเครื่อง · **💾 สำรองข้อมูล (ZIP)** ฐานข้อมูล การตั้งค่า รายชื่อ · "
            "ล้างภาพเก่า/คนแปลกหน้า/คิว Sheet ที่ส่งแล้ว/ประวัติการเข้าห้องที่เก่ากว่า N วัน · ดู ดาวน์โหลด CSV หรือลบ ประวัติการเช็คชื่อแต่ละครั้ง",
            "**👥 บัญชีผู้ใช้**: ➕ เพิ่มบัญชี · ✏️ แก้ชื่อ/บทบาท · 🔑 ตั้งรหัสผ่านใหม่ · ⏸️ ระงับ · 🗑️ ลบ (Admin424 ลบ/ระงับไม่ได้)",
            "**ℹ️ เกี่ยวกับระบบ**: เวอร์ชันที่ใช้อยู่ วันที่ออก ประวัติการอัปเดตทุกเวอร์ชัน โมเดล AI ตัวประมวลผล และข้อมูลเครื่อง "
            "(เวอร์ชันแสดงที่ท้ายทุกหน้าด้วย)",
        ],
        "tips": ["กู้คืนจากไฟล์สำรอง: ปิดโปรแกรม แตก ZIP แล้วคัดลอกไฟล์ทับในโฟลเดอร์ data แล้วเปิดโปรแกรม",
                 "ไฟล์สำรองมีชื่อนักเรียนและบุคลากร เก็บในที่ปลอดภัย ห้ามอัปโหลดขึ้นที่สาธารณะ",
                 "การลบข้อมูลกู้คืนไม่ได้ (ยกเว้นจากไฟล์สำรอง) ระบบบังคับเก็บย้อนหลังอย่างน้อย 7 วัน"],
    },
    {
        "id": "trouble", "icon": "🛠️", "title": "แก้ปัญหาเบื้องต้น",
        "purpose": "อาการที่พบบ่อยและวิธีแก้ด้วยตนเอง",
        "who": [("ทุกคน", "อ่านตารางด้านล่าง ถ้ายังไม่หายให้แจ้งผู้ดูแลระบบ")],
        "flow": [("start", "พบปัญหา"), ("q", "กล้องขึ้นภาพ?", "ขึ้น", "ไม่ขึ้น",
                  ["ตรวจสายกล้อง · ปิด Zoom/Line · 🔍 ค้นหากล้อง · Mac: ให้สิทธิ์กล้องกับ Terminal"], "ลองใหม่"),
                 ("q", "จำชื่อได้ถูก?", "ถูก", "ผิด/ไม่ได้", ["เพิ่มรูปหลายมุม · ปรับเกณฑ์ยืนยัน · ดู 🧠 ข้อมูลเชิงลึก"], "ลองใหม่"),
                 ("start", "ใช้งานได้ปกติ")],
        "table": [("กล้องไม่ขึ้น", "⚙️ → 📷 กล้อง → 🔍 ค้นหากล้อง ใส่หมายเลขที่พบ · ปิดโปรแกรมอื่นที่ใช้กล้อง · ลองโหมดกล้องผ่านเบราว์เซอร์"),
                  ("Mac: กล้องไม่ขึ้น", "System Settings → Privacy & Security → Camera → เปิดให้ Terminal แล้วเปิดโปรแกรมใหม่"),
                  ("จำผิดคน", "เพิ่มเกณฑ์ยืนยันตัวตน 0.45–0.50 · ตรวจ 🧠 รูปที่อาจใส่ชื่อผิดคน"),
                  ("จำไม่ค่อยได้", "เพิ่มรูปหลายมุม · 📸 ลงทะเบียนจากกล้อง · ลดเกณฑ์เป็น 0.35 · เพิ่มแสงหน้า"),
                  ("คนหน้าคล้าย / ฝาแฝดสลับชื่อ", "เพิ่มรูปของทั้งสองคนคนละ 2–3 รูป · เปิด 🤝 สองโมเดลช่วยกันตัดสิน · ตรวจรายชื่อหลังเช็คชื่อ"),
                  ("ขึ้นว่าไม่พบรูปในโฟลเดอร์เลย", "เสียบไดรฟ์หรือแก้ที่อยู่โฟลเดอร์รูปให้ถูก แล้วสแกนใหม่ (ข้อมูลใบหน้าเดิมยังอยู่ครบ)"),
                  ("นับเข้าห้องซ้ำบ่อย", "เพิ่มเวลา \"นับเป็นเข้าครั้งใหม่เมื่อหายจากกล้องเกิน\""),
                  ("ช้า / กระตุก", "ความละเอียดการตรวจจับ 320 หรือโมเดล ⚡ เร็ว · ปิดโปรแกรมอื่น"),
                  ("นำเข้าจาก Drive ไม่ได้", "ตั้งแชร์เป็น \"ทุกคนที่มีลิงก์ดูได้\" · หรือใช้ ⚡ Apps Script · หรือดาวน์โหลดเป็น ZIP มาแตกใส่โฟลเดอร์รูป"),
                  ("ไม่แสดงอารมณ์", "ต่ออินเทอร์เน็ตแล้วเปิดโปรแกรมใหม่ (ระบบดาวน์โหลดโมเดลอารมณ์เอง) หรือรัน install ใหม่"),
                  ("Sheet รอส่งค้าง", "⚙️ → 📗 Google Sheet → 🧪 ทดสอบการเชื่อมต่อ ตรวจ URL และ TOKEN"),
                  ("หน้าตั้งค่าเข้าไม่ได้", "ต้องเข้าสู่ระบบด้วยบัญชีบทบาท ผู้ดูแลระบบ"),
                  ("Mac: เปิดไฟล์ไม่ได้ (นักพัฒนาที่ไม่ระบุ)", "คลิกขวาที่ไฟล์ → Open → Open (ทำครั้งเดียว)")],
        "steps": [], "tips": [],
    },
]


# --------------------------------------------------------------------------- inline markdown
def inline_html(t: str) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", t)


# --------------------------------------------------------------------------- HTML flowchart
def flow_html(flow) -> str:
    out = []
    for st in flow:
        if isinstance(st, str):
            out.append(f'<div class="n p">{inline_html(st)}</div>')
        elif st[0] == "start":
            out.append(f'<div class="n s">{inline_html(st[1])}</div>')
        elif st[0] == "io":
            out.append(f'<div class="n io"><span>{inline_html(st[1])}</span></div>')
        elif st[0] == "q":
            _, q, yes, no, side, back = st
            sides = "".join(f'<div class="n p sm">{inline_html(x)}</div>' for x in side)
            out.append(f'<div class="dec"><div class="n d"><span>{inline_html(q)}</span></div>'
                       f'<div class="side"><em class="no">{inline_html(no)} →</em>{sides}'
                       f'<em class="back">↩ {inline_html(back)}</em></div></div>'
                       f'<em class="yes"><span>{inline_html(yes)}</span></em>')
    return '<div class="flow">' + "".join(out) + "</div>"


def flow_mermaid(flow) -> str:
    lines, prev, n = ["flowchart TD"], None, 0

    def q(t):
        return '"' + t.replace('"', "'").replace("**", "").replace("`", "") + '"'
    pending_label = ""
    for st in flow:
        n += 1
        nid = f"N{n}"
        if isinstance(st, str):
            lines.append(f"  {nid}[{q(st)}]")
        elif st[0] == "start":
            lines.append(f"  {nid}([{q(st[1])}])")
        elif st[0] == "io":
            lines.append(f"  {nid}[/{q(st[1])}/]")
        elif st[0] == "q":
            _, text, yes, no, side, back = st
            lines.append(f"  {nid}{{{q(text)}}}")
            s_prev = nid
            for i, x in enumerate(side):
                sid = f"{nid}S{i}"
                lines.append(f"  {sid}[{q(x)}]")
                lines.append(f"  {s_prev} -->|{q(no)}| {sid}" if s_prev == nid else f"  {s_prev} --> {sid}")
                s_prev = sid
            lines.append(f"  {s_prev} -.->|{q(back)}| {nid}" if "จบ" not in back else f"  {s_prev} --> {nid}E([{q(back)}])")
        if prev:
            lines.append(f"  {prev} -->|{q(pending_label)}| {nid}" if pending_label else f"  {prev} --> {nid}")
        pending_label = st[2] if isinstance(st, tuple) and st[0] == "q" else ""
        prev = nid
    return "\n".join(lines)


# --------------------------------------------------------------------------- pages
CSS = """
:root{--o:#F26522;--o2:#E8590C;--o3:#C2410C;--soft:#FFF1E6;--ink:#3A2213;--ink2:#7A5A45;--line:#F1E2D5}
*{box-sizing:border-box}body{margin:0;font-family:Kanit,"Leelawadee UI",Tahoma,sans-serif;color:var(--ink);background:#FBF6F1;line-height:1.6}
@font-face{font-family:Kanit;font-weight:400;src:url(fonts/kanit-thai-400-normal.woff2) format('woff2');unicode-range:U+0E01-0E5B,U+200C-200D,U+25CC}
@font-face{font-family:Kanit;font-weight:600;src:url(fonts/kanit-thai-600-normal.woff2) format('woff2');unicode-range:U+0E01-0E5B,U+200C-200D,U+25CC}
@font-face{font-family:Kanit;font-weight:400;src:url(fonts/kanit-latin-400-normal.woff2) format('woff2');unicode-range:U+0000-00FF,U+2000-206F}
@font-face{font-family:Kanit;font-weight:600;src:url(fonts/kanit-latin-600-normal.woff2) format('woff2');unicode-range:U+0000-00FF,U+2000-206F}
.wrap{display:grid;grid-template-columns:250px 1fr;gap:24px;max-width:1280px;margin:0 auto;padding:20px}
nav{position:sticky;top:16px;align-self:start;background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px;font-size:14.5px}
nav a{display:block;padding:5px 8px;border-radius:8px;color:var(--ink);text-decoration:none}nav a:hover{background:var(--soft);color:var(--o3)}
nav .nv{font-size:12.5px;color:var(--ink2);margin-bottom:8px}
header.top{background:linear-gradient(135deg,var(--o),var(--o2));color:#fff;border-radius:18px;padding:18px 22px;margin-bottom:18px;display:flex;gap:16px;align-items:center}
header.top img{width:58px;height:58px}header.top h1{margin:0;font-size:24px}header.top p{margin:2px 0 0;opacity:.92}
section{background:#fff;border:1px solid var(--line);border-radius:18px;padding:18px 22px;margin-bottom:18px;break-inside:avoid-page}
section h2{margin:0 0 6px;color:var(--o3);font-size:21px}section h3{font-size:16px;margin:14px 0 6px;color:var(--ink)}
.purpose{background:var(--soft);border-radius:12px;padding:10px 14px}
table{border-collapse:collapse;width:100%;font-size:14.5px}td,th{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}th{background:var(--soft)}
code{background:#F6EEE7;padding:1px 6px;border-radius:6px;font-size:.92em}
ol li,ul li{margin:3px 0}.tips li::marker{content:"💡 "}
.cols{display:grid;grid-template-columns:minmax(300px,470px) 1fr;gap:22px;align-items:start}
.flow{display:flex;flex-direction:column;align-items:center;gap:0;padding:8px 0}
.flow .n{position:relative;text-align:center;font-size:13.5px;padding:7px 12px;border:2px solid var(--o);background:#fff;border-radius:8px;max-width:300px;margin-bottom:22px}
.flow>.n::after{content:"";position:absolute;left:50%;bottom:-22px;height:20px;border-left:2px solid var(--o2)}
.flow>.n:last-child::after{display:none}
.flow>.n::before{content:"";position:absolute;left:calc(50% - 5px);top:-9px;border:5px solid transparent;border-top-color:var(--o2)}
.flow>.n:first-child::before{display:none}
.flow .s{border-radius:999px;background:var(--o);color:#fff;font-weight:600}
.flow .io{border:0;background:none;padding:0}.flow .io span{display:block;border:2px solid #2563EB;background:#EFF6FF;padding:7px 16px;transform:skewX(-12deg)}
.flow .dec{position:relative;display:grid;grid-template-columns:1fr auto 1fr;width:100%;align-items:center;margin-top:-22px;padding-top:22px}
.flow .dec::before{content:"";position:absolute;left:50%;top:0;bottom:0;border-left:2px solid var(--o2)}
.flow .d span{position:relative}
.flow .d{border:0;background:none;padding:0;margin:0;grid-column:2}
.flow .d span{display:block;border:2px solid #CA8A04;background:#FEF9C3;padding:10px 16px;clip-path:polygon(8% 0,92% 0,100% 50%,92% 100%,8% 100%,0 50%);font-weight:600}
.flow .side{grid-column:3;display:flex;flex-direction:column;gap:4px;border-left:2px dashed #DC2626;padding-left:10px;margin-left:10px;font-size:12.5px;min-width:130px;max-width:190px}
.flow .side .n{margin:0;border-color:#DC2626;font-size:12.5px;padding:4px 8px}
.flow em{font-style:normal;font-size:12px;color:var(--ink2)}.flow em.no{color:#DC2626;font-weight:600}
.flow em.yes{position:relative;display:block;width:2px;height:30px;background:var(--o2);margin-bottom:9px}
.flow em.yes span{position:absolute;left:8px;top:4px;white-space:nowrap;color:#16A34A;font-weight:600}
.legend{font-size:12px;color:var(--ink2);margin-top:6px}
footer{text-align:center;color:var(--ink2);font-size:13px;padding:10px}
@media (max-width:900px){.wrap{grid-template-columns:1fr}nav{position:static}.cols{grid-template-columns:1fr}}
@media print{nav{display:none}.wrap{display:block;padding:0}body{background:#fff}section{border:0;border-top:2px solid var(--o);border-radius:0}header.top{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""


def build_html() -> str:
    toc = "".join(f'<a href="#{s["id"]}">{i}. {s["icon"]} {html.escape(s["title"])}</a>' for i, s in enumerate(SECTIONS, 1))
    body = []
    for i, s in enumerate(SECTIONS, 1):
        who = "".join(f"<tr><td>{inline_html(a)}</td><td>{inline_html(b)}</td></tr>" for a, b in s["who"])
        steps = "".join(f"<li>{inline_html(x)}</li>" for x in s["steps"])
        tips = "".join(f"<li>{inline_html(x)}</li>" for x in s["tips"])
        table = ""
        if s.get("table"):
            table = ("<h3>อาการและวิธีแก้</h3><table><tr><th>อาการ</th><th>วิธีแก้</th></tr>" +
                     "".join(f"<tr><td>{inline_html(a)}</td><td>{inline_html(b)}</td></tr>" for a, b in s["table"]) + "</table>")
        body.append(f'''<section id="{s["id"]}"><h2>{i}. {s["icon"]} {html.escape(s["title"])}</h2>
<p class="purpose"><b>วัตถุประสงค์:</b> {inline_html(s["purpose"])}</p>
<h3>👤 ผู้ใช้งานและสิทธิ์</h3><table><tr><th>ผู้ใช้</th><th>ทำอะไรได้ / เมนูที่ใช้</th></tr>{who}</table>
<div class="cols"><div><h3>🔀 ผังงาน</h3>{flow_html(s["flow"])}
<div class="legend">⬭ เริ่ม/จบ · ▭ ขั้นตอน · ⬡ ตัดสินใจ (เขียว = ทางหลัก, แดง = ทางแยก) · ▱ ข้อมูลเข้า/ผลลัพธ์</div></div>
<div>{f"<h3>📝 ขั้นตอนการใช้งาน</h3><ol>{steps}</ol>" if steps else ""}{table}
{f'<h3>💡 ข้อควรรู้ / เคล็ดลับ</h3><ul class="tips">{tips}</ul>' if tips else ""}</div></div></section>''')
    return f'''<!DOCTYPE html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>คู่มือการใช้งาน Face PWK intelligent v{__version__}</title><link rel="icon" href="logo.png"><style>{CSS}</style></head>
<body><!-- สร้างจาก tools/build_manual.py · แก้ที่ไฟล์นั้นแล้วรันใหม่ -->
<div class="wrap"><nav><div class="nv">📘 คู่มือ v{__version__} · {RELEASE_DATE}</div>{toc}</nav>
<main><header class="top"><img src="logo.png" alt=""><div><h1>คู่มือการใช้งาน Face PWK intelligent</h1>
<p>ระบบจดจำใบหน้าอัจฉริยะ โรงเรียนประสาทวิทยาคาร · เวอร์ชัน {__version__} ({RELEASE_DATE}) · by BiGgy TeaCher</p></div></header>
{"".join(body)}<footer>Face PWK intelligent v{__version__} · โรงเรียนประสาทวิทยาคาร สพม.สุรินทร์ · ประมวลผลในเครื่อง 100% 🔒</footer></main></div>
</body></html>
'''


def build_md() -> str:
    out = [f"# 📘 คู่มือการใช้งาน Face PWK intelligent v{__version__}",
           "", f"ระบบจดจำใบหน้าอัจฉริยะ โรงเรียนประสาทวิทยาคาร · เวอร์ชัน {__version__} ({RELEASE_DATE})",
           "", "> คู่มือนี้อยู่ในโปรแกรมด้วย: เมนู **📘 คู่มือ** (พิมพ์ได้) · สร้างจาก `tools/build_manual.py`", "", "## สารบัญ", ""]
    out += [f"{i}. [{s['icon']} {s['title']}](#{s['id']})" for i, s in enumerate(SECTIONS, 1)]
    for i, s in enumerate(SECTIONS, 1):
        out += ["", f'<a id="{s["id"]}"></a>', "", f"## {i}. {s['icon']} {s['title']}", "",
                f"**วัตถุประสงค์:** {s['purpose']}", "", "| ผู้ใช้ | ทำอะไรได้ / เมนูที่ใช้ |", "|---|---|"]
        out += [f"| {a} | {b} |" for a, b in s["who"]]
        out += ["", "**🔀 ผังงาน**", "", "```mermaid", flow_mermaid(s["flow"]), "```"]
        if s["steps"]:
            out += ["", "**📝 ขั้นตอนการใช้งาน**", ""] + [f"{j}. {x}" for j, x in enumerate(s["steps"], 1)]
        if s.get("table"):
            out += ["", "| อาการ | วิธีแก้ |", "|---|---|"] + [f"| {a} | {b} |" for a, b in s["table"]]
        if s["tips"]:
            out += ["", "**💡 ข้อควรรู้ / เคล็ดลับ**", ""] + [f"- {x}" for x in s["tips"]]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    with open(os.path.join(ROOT, "facepwk", "static", "manual.html"), "w", encoding="utf-8") as fh:
        fh.write(build_html())
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "MANUAL.md"), "w", encoding="utf-8") as fh:
        fh.write(build_md())
    print("✅ facepwk/static/manual.html + docs/MANUAL.md")
