# Smart Security Box

A smart lock box. You enter a PIN on a keypad. The box checks the PIN with a
cloud server. If the PIN is correct, the box opens for 5 seconds. An admin
dashboard shows all devices, lets you create one-time passwords (OTPs), change
the PIN, and unlock a locked box.

## How it works

```
Keypad (4x4) ──> ESP32 ──WiFi──> Flask API (Render) ──> Supabase database
                  │                  │
                  │                  └──> Admin dashboard (browser)
                  ├──> 16x2 LCD (messages)
                  ├──> Buzzer + green/red LEDs (feedback)
                  └──> Solenoid lock (relay on GPIO 23)
```

- The ESP32 sends a PIN to `POST /verify-pin`.
- The server hashes the PIN and compares it with the static PIN and with any
  active OTP for that device.
- After 3 wrong PINs, the server locks the box permanently until an admin
  unlocks it from the dashboard.
- The ESP32 sends a heartbeat every 30 seconds. The heartbeat tells the box
  if an OTP is active or if the box is locked.
- The box also has an offline master PIN (`224434` in `firmware/firmware.ino`).
  Change it before you deploy.

## Preview

![Smart Security Box admin dashboard](docs/dashboard.png)

The admin dashboard in demo mode. It shows the devices, access trends, and
recent activity.

## Project structure

```
smart-security-box/
├── backend/
│   ├── app.py               Flask API and static dashboard server
│   ├── create_admin.py      Script: add an admin user
│   ├── register_device.py   Script: add a device and its API key
│   ├── requirements.txt
│   ├── static/              Admin dashboard (login.html, index.html, app.js, style.css)
│   └── .env.example
├── db/schema.sql            Supabase tables
├── firmware/firmware.ino    ESP32 code
├── dashboard/               Older copy of the dashboard files (not served)
└── render.yaml              Render.com deploy config
```

## 1. Hardware

| Part | ESP32 pin |
| --- | --- |
| Keypad rows | GPIO 15, 27, 4, 13 |
| Keypad columns | GPIO 14, 12, 18, 19 |
| Solenoid lock (relay/MOSFET) | GPIO 23 |
| Buzzer | GPIO 25 |
| Green LED (success) | GPIO 26 |
| Red LED (error) | GPIO 33 |
| LCD I2C SDA / SCL | GPIO 21 / 22 (address 0x27) |

The lock relay needs its own power supply. Do not power the solenoid from the
ESP32 3.3V pin.

## 2. Database (Supabase)

1. Create a project at [supabase.com](https://supabase.com).
2. Open **SQL Editor** and run the full `db/schema.sql` file.
3. Copy the project URL and the anon/service key from **Project Settings > API**.

## 3. Backend setup

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
copy .env.example .env         # Windows: copy,  macOS/Linux: cp
```

Edit `.env`:

```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-key
JWT_SECRET=some-long-random-string
USE_MOCK_DB=false
```

Set `USE_MOCK_DB=true` to try the dashboard without Supabase. Demo login is
`admin` / `password123`, and the data is fake.

## 4. Create the admin and one device

```bash
python create_admin.py admin YourStrongPassword
python register_device.py DEVICE_001 "Main Entrance" secure-api-key-999
```

Use the same `device_id` and `api_key` in the firmware.

## 5. Run the server

```bash
python app.py
```

Open `http://localhost:5000` and log in with your admin user. If Supabase
settings are empty or `USE_MOCK_DB=true`, log in with `admin` / `password123`
and the data is fake.

Production uses gunicorn (`Procfile`) or Render (`render.yaml` at the repo
root). On Render, set `SUPABASE_URL`, `SUPABASE_KEY` and `JWT_SECRET` in the
dashboard.

## 6. Flash the ESP32

1. Install Arduino IDE and the ESP32 board package (Espressif Systems).
2. Install these libraries from **Library Manager**:
   - `Keypad` (Mark Stanley, Alexander Brevig)
   - `ArduinoJson`
   - `LiquidCrystal I2C` (Frank de Brabander)
3. Open `firmware/firmware.ino` and set:
   - `ssid` and `password` for your WiFi
   - `serverUrl` and `heartbeatUrl` to your server address
   - `deviceId` and `apiKey` to the values from step 4
   - `masterPin` to your own offline PIN
4. Select **ESP32 Dev Module** and upload.
5. Open Serial Monitor at 115200 baud. You should see `Connected to WiFi`.

The LCD should show `No available pin` when no OTP is active. A 5-second open
also prints `Access granted` and lights the green LED.

## 7. Use the dashboard

- **Overview**: online devices, success rate, failed attempts, last 24 h chart.
- **Devices**: each device card. **OTP** creates a 6-digit one-time password
  that expires in 7 minutes. **PIN** changes the static PIN (numbers only,
  at least 4 digits). **Unlock** clears the lock after 3 failed attempts.
- **Activity Logs**: every PIN attempt, success, failure, and lock event.

The device must have sent a heartbeat in the last 3 minutes before the server
gives it an OTP. The ESP32 then shows `Enter password`. Press `#` to submit,
`*` to clear the input.

## API endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/admin-login` | none | Get a 24 h admin token |
| POST | `/change-password` | Admin JWT | Change admin password |
| GET | `/devices` | Admin JWT | List devices |
| GET | `/logs` | Admin JWT | Last 100 log entries |
| POST | `/generate-otp` | Admin JWT | Create a 6-digit OTP |
| POST | `/set-pin` | Admin JWT | Set static PIN |
| GET | `/get-pin/<device_id>` | Admin JWT | Show static PIN |
| POST | `/unlock-device` | Admin JWT | Clear lockout |
| POST | `/clear-otp` | Admin JWT | Invalidate active OTP |
| POST | `/verify-pin` | `X-API-KEY` + `device_id` | Check PIN or OTP |
| POST | `/heartbeat` | `X-API-KEY` + `device_id` | Update last seen, get OTP/lock state |
| GET | `/health` | none | Server and DB status |

## Security notes

- Change the default `JWT_SECRET`, the master PIN, and the device API key.
- `set-pin` also stores the PIN as plain text (`plain_pin`) so the dashboard
  can show it. Remove that if you need strict security.
- Do not commit `backend/.env`.
