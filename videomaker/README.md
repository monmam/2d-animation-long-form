# videomaker — ทำวิดีโออนิเมชัน 2D สไตล์เส้นหมึก จากสคริปต์ JSON

ใช้คู่กับสกิล `2d-animation-long-form-aivxer` (made by aivxer). ฟรีทั้งหมด: skia-python + ffmpeg + Kokoro TTS.

## ติดตั้ง (ครั้งเดียว)
```bash
chmod +x vm.sh && ./vm.sh setup
```
(ต้องมี ffmpeg: `brew install ffmpeg`)

## ใช้งาน
```bash
./vm.sh init  story     # สร้าง story/project.json ตัวอย่าง
# แก้ project.json
./vm.sh tts   story     # สร้างเสียงพูดทุกบรรทัด (ไม่มีโมเดลเสียง -> ใช้เสียงเงียบจับเวลาแทน)
./vm.sh stills story    # ดูภาพตัวอย่างทุกช็อต (contact_sheet.png) ก่อนเรนเดอร์จริง
./vm.sh render story    # เรนเดอร์ขนาน -> video.mp4
./vm.sh audio  story    # มิกซ์เสียง+เพลง ปรับ -14 LUFS -> final.mp4
./vm.sh all    story    # tts + render + audio รวดเดียว
```

## รูปแบบ project.json
- `voices`: ชื่อผู้พูด -> เสียง (`narrator, george, puck, fenrir, lewis, fable` หรือเลข speaker id)
- `cast`: ตัวละคร `{look: LUSTIG|BUYER, x, y, s, face, hat, override:{สี...}}` — ออกแบบตัวละครใหม่เองเสมอ (override สี/ผม/แว่น)
- `shots[]`:
  - `kind: "card"` — การ์ดดำ พิมพ์ข้อความทีละคำ (ตอนเปลี่ยนบท / มุกจบ)
  - `kind: "scene"` + `set: "office" | "sky"` + `chars: [...]` — ฉากกลางคืน ตัวละครขยับปากตามเสียง
  - ตัวเลือก: `tag` (ป้ายสถานที่), `name`+`sub` (lower third), `stamp` ("SOLD"), `pop` (ข้อความเด้ง), `push` (ซูม), `secs` (การ์ดไม่มีเสียง)
  - `lines[]`: `{who, text, speed}` — ความยาวช็อตคำนวณจากความยาวเสียงอัตโนมัติ
- ชื่อที่ TTS อ่านผิด: ใส่บรรทัด IPA ใน `story/lexicon.txt` (เช่น `eiffel ˈ I f ə l`)

## ข้อจำกัด
- มีฉาก 2 แบบ (ออฟฟิศ, ท้องฟ้า+หอไอเฟล) — ฉากใหม่เพิ่มใน `shots/scenery.py` แล้วเรียกใน `draw_shot` ของ `make.py`
- ไม่มีการตรวจเสียงอัตโนมัติ (ASR) — ให้ดูวิดีโอจริงหนึ่งรอบเรื่องจังหวะ
- ข้อเท็จจริงในสคริปต์ต้องตรวจเอง

เครดิต: Made by aivxer (ต้องคงเครดิตเมื่อแชร์/ขายสกิล)

---

## โหมด Auto (ส่วนขยาย Chrome + เซิร์ฟเวอร์ในเครื่อง)

1. เปิดเซิร์ฟเวอร์ (ปล่อยหน้าต่างนี้ไว้) — ดับเบิลคลิก `start-mac.command` (Mac) หรือ `start-windows.bat` (Windows) หรือรัน:
   ```bash
   ./vm.sh serve
   ```
2. Chrome → `chrome://extensions` → เปิด Developer mode → **Load unpacked** → เลือกโฟลเดอร์ `videomaker/extension`
3. ล็อกอิน ChatGPT หรือ Claude ใน Chrome แล้วคลิกไอคอน "Videomaker Auto: ChatGPT + Claude"; เลือกผู้ช่วยที่ขั้นแรก
4. ทำตาม 7 ขั้น: เลือก Short/Long และผู้ช่วย → หัวข้อ → ตรวจสคริปต์ → สร้างงาน → ตรวจ contact sheet + pilot 20 วินาทีและส่ง feedback ได้ → เรนเดอร์เต็ม → ตรวจวิดีโอแล้ว**อัปโหลดเอง**

หมายเหตุ
- สิทธิ์ที่ขอ: storage, unlimitedStorage, tabs, scripting, debugger (+ host: claude.ai, chatgpt.com และ 127.0.0.1:18765)
- `debugger` ใช้เป็นแผนสำรองพิมพ์ในเว็บผู้ช่วยที่เลือก; ถ้าสั่งอัตโนมัติไม่ได้จะมีกล่องให้คัดลอก/วางเอง
- โค้ดฉากที่ผู้ช่วยเขียนจะผ่านการตรวจ AST ของเซิร์ฟเวอร์ก่อนนำไปใช้
- ไฟล์งานอยู่ที่ `~/videomaker_projects/<id>/` (final.mp4)
- ตรวจสคริปต์ด้วยมือ: `./vm.sh validate <โฟลเดอร์> short|long`


### ผู้ช่วยผ่านหน้าเว็บ
ส่วนขยายเปิด ChatGPT หรือ Claude ในแท็บใหม่โดยใช้ session ของ Chrome; ทั้งสองบริการเปิด 3 แท็บเพื่อเสนอหัวข้อจากคนละแนว และเปิดหนึ่งแท็บต่อหนึ่งฉากเมื่อต้องสร้างฉากขนานกัน สูงสุด 10 แท็บเพื่อควบคุมการใช้หน่วยความจำ ตัวตรวจบังคับอย่างน้อย 4 ฉากพื้นหลังที่สร้างเองสำหรับ Short และ 6 ฉากสำหรับ Long ChatGPT ใช้ Temporary Chat ส่วน Claude ใช้แชตชั่วคราวตามปุ่ม Incognito ทั้งสองเว็บต้องล็อกอินไว้ก่อนเริ่มงาน

### รอบ pilot และ feedback
หลังสร้าง contact sheet ระบบเรนเดอร์ช่วงเปิดเรื่องประมาณ 20 วินาที (ยังไม่มีเสียง) ให้ตรวจการเคลื่อนไหวและจังหวะภาพด้วย ถ้าพิมพ์ feedback ระบบจะให้ผู้ช่วยปรับ shot plan และฉากที่สร้างเอง แล้วสร้างตัวอย่างใหม่ก่อนอนุมัติเรนเดอร์เต็ม
