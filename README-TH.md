# Vol2Vol GitHub Actions V1

ระบบนี้ตั้งใจให้ GitHub Actions เปิด Chromium และดึงข้อมูล QuikStrike ทุก 15 นาที โดยไม่ต้องเปิดคอมพิวเตอร์ของคุณตลอดเวลา

## สิ่งที่อยู่ในโปรเจกต์

- Collector ด้วย Playwright
- Workflow ทุก 15 นาที
- รองรับ MNQ และ MGC
- ดึง Intraday, OI และ OI Change
- สร้าง JSON แบบเต็มและไฟล์สรุป
- คำนวณ Call Wall, Put Wall, Put/Call Ratio และ Max Pain
- เก็บ screenshot/HTML เป็น artifact เมื่อทำงานล้มเหลว
- Pine Script เวอร์ชันเริ่มต้นสำหรับ TradingView

## ข้อสำคัญก่อนเริ่ม

QuikStrike ไม่มี API สาธารณะที่เราใช้อยู่ในโปรเจกต์นี้ ดังนั้น Collector ต้องควบคุม UI และอ่าน Highcharts

UI selectors ใน V1 ถูกเขียนให้ลองหลายรูปแบบ แต่การรันครั้งแรกอาจต้องใช้ debug artifact เพื่อปรับให้ตรงกับหน้า QuikStrike จริงของบัญชีคุณ

อย่านำ username, password, cookies หรือ storage_state.json ขึ้น GitHub

## ขั้นที่ 1: สร้าง GitHub repository

1. สร้าง repository ใหม่
2. เพื่อให้ Actions ฟรีมากที่สุด ใช้ Public repository
3. แตก ZIP นี้
4. Upload ไฟล์ทั้งหมดขึ้น repository

## ขั้นที่ 2: สร้าง Login Session บนเครื่องครั้งเดียว

Windows:

1. ดับเบิลคลิก `scripts/setup_windows.bat`
2. ดับเบิลคลิก `scripts/create_session_windows.bat`
3. Login CME/QuikStrike
4. เปิดหน้า Vol2Vol จนเห็นกราฟ
5. กลับหน้าต่างดำแล้วกด Enter
6. จะได้ไฟล์ `storage_state.json`

## ขั้นที่ 3: แปลง Session เป็น Base64

เปิด PowerShell ที่โฟลเดอร์โปรเจกต์แล้วรัน:

```powershell
[Convert]::ToBase64String(
  [IO.File]::ReadAllBytes("storage_state.json")
) | Set-Clipboard
```

ค่าจะถูกคัดลอกเข้า Clipboard

## ขั้นที่ 4: เพิ่ม GitHub Secret

Repository:

Settings → Secrets and variables → Actions → New repository secret

Name:

```text
QS_STORAGE_STATE_B64
```

Value:

วางค่าที่คัดลอกจาก PowerShell

## ขั้นที่ 5: ทดสอบแบบ Manual

ไปที่:

Actions → Collect Vol2Vol Data → Run workflow

รอให้ workflow จบ

ถ้าสำเร็จ จะมี:

```text
data/MNQ.json
data/MGC.json
data/MNQ/intraday.json
data/MNQ/oi.json
data/MNQ/oi_change.json
data/MGC/...
```

## ถ้ารันไม่สำเร็จ

1. เปิด workflow run ที่ล้มเหลว
2. ดาวน์โหลด artifact ชื่อ `vol2vol-debug`
3. Artifact จะมี screenshot และ HTML
4. ใช้ข้อมูลนี้แก้ selectors ให้ตรงกับ UI จริง

## URL ข้อมูล

เมื่อ repository เป็น public:

```text
https://raw.githubusercontent.com/USERNAME/REPOSITORY/main/data/MNQ.json
https://raw.githubusercontent.com/USERNAME/REPOSITORY/main/data/MGC.json
```

## Pine Script

ไฟล์:

```text
pine/Vol2Vol_Pro_v1.pine
```

Pine Script ไม่สามารถเรียก Raw GitHub JSON โดยตรง จึงยังต้องมี Chrome Extension สำหรับอ่าน JSON แล้วกรอกค่าลง Settings ของ Indicator

## ข้อจำกัดของ V1

- Session อาจหมดอายุ และต้องสร้าง GitHub Secret ใหม่
- Workflow schedule อาจเริ่มช้ากว่าเวลาที่กำหนด
- การเลือก product/expiration ต้องทดสอบกับ UI จริงหนึ่งรอบ
- Version นี้เลือก expiration แรก/ใกล้ที่สุดที่ UI แสดง
