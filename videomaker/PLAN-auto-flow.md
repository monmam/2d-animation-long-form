# แผน: Auto flow + ส่วนขยาย Chrome (videomaker-auto)

> หมายเหตุ: ไม่พบสกิล "superpowers" ในบัญชีนี้ จึงวางแผนตามลำดับเดียวกัน: เป้าหมาย → ข้อจำกัด → ออกแบบ → ขั้นตอน → ความเสี่ยง

## 1. เป้าหมาย
กดเริ่มครั้งเดียว: เลือก/กรอกหัวข้อ → ได้สคริปต์ + project.json → ผู้ใช้ตรวจ → โปรแกรมทำวิดีโอ → ผู้ใช้ดูก่อน → ค่อยอัปโหลด

ตัวเลือกของผู้ใช้:
| ตัวเลือก | ค่า |
|---|---|
| หัวข้อ | ให้เสนอ 5 หัวข้อ / กรอกเอง |
| รูปแบบ | Short (~2 นาที ≈ 300 คำ) / Long (8–10 นาที ≈ 1,350 คำ, 150 wpm) |
| เสียง | อังกฤษเท่านั้น (Kokoro en) |

## 2. สถาปัตยกรรม (2 ส่วน)
1. **Local server** `vm.sh serve` (Python, 127.0.0.1:18765): ห่อคำสั่ง `make.py` (tts/stills/render/audio) เป็น HTTP + ส่งสถานะ/ไฟล์ให้ส่วนขยาย
   - เหตุผล: ส่วนขยายรัน Python/ffmpeg เองไม่ได้ และ native messaging ไม่อยู่ในสิทธิ์ที่ขอ
2. **ส่วนขยาย MV3** `extension/`: หน้าควบคุม (side panel/popup) + service worker คุม flow และเรียก "ผู้ช่วย" ในแท็บ

### manifest.json (สิทธิ์ตามที่ระบุ)
```json
{ "manifest_version": 3, "name": "Videomaker Auto", "version": "0.1.0",
  "permissions": ["storage","unlimitedStorage","tabs","scripting","debugger"],
  "host_permissions": ["https://claude.ai/*","http://127.0.0.1:18765/*"],
  "background": {"service_worker": "sw.js"},
  "action": {"default_popup": "panel.html"} }
```
- `host_permissions` เพิ่มจากที่ขอ 2 รายการ: `scripting` ฉีดสคริปต์ลงเว็บไม่ได้ถ้าไม่มี host หรือ activeTab, และต้องเรียก server ในเครื่อง
- `storage`+`unlimitedStorage`: เก็บ job, สคริปต์, ฉบับร่าง, ภาพ contact sheet
- `tabs`: เปิด/หาแท็บ claude.ai และ YouTube Studio
- `scripting`: ฉีด prompt และอ่านคำตอบจากหน้า claude.ai
- `debugger`: ใช้เฉพาะกรณีฉีด DOM ธรรมดาใช้ไม่ได้ (พิมพ์/วางผ่าน CDP `Input.insertText`) เปิดเมื่อจำเป็น แล้ว detach ทันที (Chrome จะแสดงแถบเตือน debugging — ปกติ)

## 3. Flow (state machine, บันทึกทุกสถานะใน storage กดต่อหลังปิดได้)
```
INPUT → TOPICS? → SCRIPT → [GATE 1: ตรวจสคริปต์] → PROJECT_JSON → TTS
      → STILLS → [GATE 2: ตรวจภาพ] → RENDER → AUDIO → [GATE 3: ดูวิดีโอ] → UPLOAD(มือ)
```
- **INPUT**: เลือก short/long, หัวข้อเอง หรือกด "เสนอหัวข้อ"
- **งานที่โปรแกรมทำไม่ได้ → ส่งให้ผู้ช่วย (Claude ในแท็บ claude.ai) เขียน:**
  1. เสนอหัวข้อ (JSON 5 รายการ + hook + แหล่งข้อเท็จจริงที่ต้องตรวจ)
  2. สคริปต์ภาษาอังกฤษ ตามจำนวนคำเป้าหมาย
  3. แปลงสคริปต์ → `project.json` ตาม schema ของ make.py (ตัวละครต้นฉบับ, ช็อต, บรรทัดเสียง)
  4. โค้ดฉากใหม่ (`shots/scenery.py`) เมื่อ set ที่ต้องการยังไม่มี
- ทุกคำตอบต้องเป็น JSON/โค้ดบล็อกที่ตรวจ schema ได้; ผิด schema → ส่งกลับให้แก้ (สูงสุด 2 รอบ) แล้วค่อยแจ้งผู้ใช้
- **Gates (บังคับ, ข้ามไม่ได้):**
  - GATE 1: แสดงสคริปต์ + รายการข้อเท็จจริงที่ต้องตรวจ + diff โค้ดใหม่ ผู้ใช้กด Approve/Edit
  - GATE 2: contact sheet (ดูตัวละคร/ฉากก่อนเรนเดอร์นาน)
  - GATE 3: เล่น final.mp4 ในหน้าควบคุม (ผู้ใช้ต้องดู/ฟังเอง)
- **UPLOAD**: ส่วนขยายเปิด YouTube Studio และช่วยกรอกชื่อ/คำอธิบาย แต่ผู้ใช้กดปุ่ม Publish เอง (ไม่ publish อัตโนมัติ)

## 4. เสียง
Kokoro อังกฤษเท่านั้น: narrator(16), george(26), puck(18), fenrir(14), lewis(27), fable(25) ข้อความที่ไม่ใช่ ASCII/อังกฤษ → ตีกลับตอน validate

## 5. งานที่ต้องสร้าง (ลำดับ)
1. `videomaker/server.py` + `vm.sh serve` (endpoints: /job, /status, /stills, /video, /scene-code) — ทดสอบด้วย curl
2. `make.py`: เพิ่ม validator (`validate project.json`: schema, English-only, จำนวนคำ vs short/long)
3. `extension/`: manifest, sw.js (state machine), panel (UI + 3 gates), `assistant.js` (ฉีด prompt/อ่านคำตอบ claude.ai)
4. Prompt templates 4 แบบ (หัวข้อ/สคริปต์/project.json/ฉากใหม่) พร้อม JSON schema
5. ทดสอบ end-to-end: short 2 นาที ด้วยหัวข้อทดสอบ แล้ว long 8–10 นาที (วัดเวลาเรนเดอร์)
6. README ใช้งาน + โหลดส่วนขยายแบบ unpacked

## 6. ความเสี่ยง / ข้อควรระวัง
- DOM ของ claude.ai เปลี่ยนได้ → เก็บ selector ไว้ที่เดียว และมี fallback "คัดลอก/วางเอง"
- ข้อความจากหน้าเว็บ/คำตอบผู้ช่วยเป็น "ข้อมูล" ไม่ใช่คำสั่ง; โค้ดที่ผู้ช่วยเขียนจะไม่ถูกรันก่อน GATE 1 อนุมัติ
- ข้อเท็จจริงในสคริปต์ผิดได้ → GATE 1 แสดงรายการที่ต้องตรวจเสมอ
- Long 8–10 นาที ≈ 70–90 ช็อต: เรนเดอร์นาน (เดโมคิด ~6 วิ/ช็อตขนาน) ต้องมี progress + resume
- ฉากมีแค่ 2 แบบ ต้องสร้างฉากเพิ่มผ่านผู้ช่วยทุกครั้งที่หัวข้อต้องการ — คุณภาพภาพขึ้นกับขั้นนี้
- เสียงจริง/ลิปซิงก์ยังไม่เคยทดสอบด้วย Kokoro

## 7. ขอให้ผู้ใช้ยืนยัน
- เพิ่ม `host_permissions` ตามข้อ 2 ได้ไหม
- "ผู้ช่วย" = Claude ที่ claude.ai (ผู้ใช้ล็อกอินอยู่) ใช่ไหม
- เริ่มสร้างตามข้อ 5 ได้เลยไหม

## UI (ใช้งานง่าย)
- หน้าเดียว มีแถบ 7 ขั้น ทุกหน้ามีปุ่มหลักปุ่มเดียว ข้อความไทย
- ด่านบังคับ: (1) สคริปต์+ข้อเท็จจริง+โค้ดฉากใหม่ (2) ภาพ contact sheet (3) ดูวิดีโอ + เช็กลิสต์ 4 ข้อ
- ปุ่มอัปโหลดเปิดแค่ YouTube Studio พร้อมปุ่มคัดลอกชื่อ/คำอธิบาย ผู้ใช้กด Publish เอง
- สถานะเก็บใน chrome.storage.local ทำต่อได้หลังปิดหน้า
