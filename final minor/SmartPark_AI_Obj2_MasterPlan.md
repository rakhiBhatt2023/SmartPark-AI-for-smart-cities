# 🚗 SmartPark AI — Objective 2 Complete Master Plan
### QR Wallet-Based Automated Payment System
**Guru Nanak Dev Engineering College, Ludhiana**
**Team: Shubam + Ramandeep + Rakhi**

---

## 📋 Current State (What Already Exists)

| File / Component | Status | Notes |
|---|---|---|
| `smart_parking.py` | ✅ Partial | Has `init_db()`, `register_driver()`, `start_scanner()` — Shubam's base |
| `smart_parking.db` | ✅ Exists | Only has `drivers` table — missing `sessions` + `transactions` |
| `QR_jugal_70939798709.png` | ✅ Done | QR generated for Jugal |
| `QR_karan_mh 001ad2306.png` | ✅ Done | QR generated for Karan |
| `QR_karan_mh 0029393.png` | ✅ Done | QR generated for Karan (2nd) |
| Arduino ↔ Python serial | ✅ Working | `setup_serial()` is in place |
| IR Sensor / Servo / Slot detection | ✅ Working | From Objective 1 — DO NOT TOUCH |
| Flask API | ❌ Missing | Needs to be built |
| Wallet + Gate logic | ❌ Missing | Core payment flow not connected |
| Fee deduction on exit | ❌ Missing | Duration calc + wallet deduct missing |
| Dashboard UI | ❌ Missing | Rakhi's web panel not built |
| GitHub / README | ❌ Missing | End-of-project task |

---

## 🗂️ Existing Code — Gaps Found

### `smart_parking.py` Issues to Fix:
1. **`init_db()`** — only creates `drivers` table. Missing `sessions` and `transactions` tables.
2. **`register_driver()`** — missing `registered_on` timestamp column (per workplan schema).
3. **`start_scanner()`** — QR scan verified but does NOT call wallet check or gate open logic.
4. **No exit logic** — entry_time recorded but exit IR trigger + fee deduction completely missing.
5. **No serial commands for PAY_OK/PAY_FAIL** — Arduino can't show LCD payment result.
6. **No LED commands** — `LED_GREEN` / `LED_RED` never sent.
7. **COM port hardcoded as COM3** — needs to be configurable or auto-detect.

---

## 🏗️ Full Architecture

```
[Car Arrives]
     │
     ▼
[IR Sensor Entry - D2]  ──► Arduino records entry_time ──► Serial → Python
     │
     ▼
[Webcam scans QR]  ──► driver_id extracted ──► DB lookup (drivers table)
     │
     ├── driver found? ──► wallet_balance fetched
     │
     ▼
[Wallet Check]
     ├── balance >= Rs.20? ──► gate OPEN ──► session logged in DB
     │                    ──► Arduino: SCAN_OK + PAY_OK
     │                    ──► LCD: "Welcome <name>" | "Fee: Rs.20 min"
     │                    ──► LED_GREEN blinks 3x
     │
     └── balance < Rs.20? ──► gate STAYS CLOSED
                          ──► Arduino: PAY_FAIL
                          ──► LCD: "Low Balance" | "Recharge Now"
                          ──► LED_RED ON 3 sec
     │
     ▼
[Car Parks — session active in DB]
     │
     ▼
[IR Sensor Exit]
     │
     ▼
[Fee Calculation]
     duration = exit_time - entry_time  (in hours)
     fee = max(20, ceil(duration) × 20)
     │
     ▼
[Wallet Deduction]
     wallet_balance -= fee  →  UPDATE drivers SET wallet_balance
     INSERT INTO transactions (full row)
     │
     ▼
[Terminal Log Printed]
[Flask API updated]
[Dashboard auto-refreshes]
```

---

## 📁 File Structure (Final)

```
FINAL MINOR/
│
├── smart_parking.py          ← SHUBAM: QR Gen + Scanner (extend existing)
├── wallet_payment.py         ← RAMANDEEP: Wallet, Fee, Deduction logic
├── db_logger.py              ← RAKHI: DB tables, transaction logging, LED/LCD
├── flask_api.py              ← RAKHI: REST API for dashboard
├── dashboard/
│   └── index.html            ← RAKHI: Web dashboard (pure HTML+JS)
│
├── smart_parking.db          ← SQLite (auto-created on run)
├── QR_*.png                  ← Generated QR codes
│
├── arduino/
│   └── smartpark_obj2.ino    ← Arduino sketch (all 3 members' logic combined)
│
├── requirements.txt          ← All pip packages
├── README.md                 ← GitHub README
└── architecture.png          ← System diagram for README
```

---

## 🗄️ Database Schema (Complete — 3 Tables)

### Table 1: `drivers` (Fix existing — add missing columns)
```sql
CREATE TABLE IF NOT EXISTS drivers (
    driver_id       TEXT PRIMARY KEY,
    driver_name     TEXT NOT NULL,
    car_number      TEXT NOT NULL,
    car_model       TEXT,
    contact         TEXT,
    wallet_balance  REAL DEFAULT 100.0,
    registered_on   TEXT DEFAULT (datetime('now','localtime'))
);
```
> ⚠️ Current `drivers` table uses column name `name` — rename to `driver_name` for consistency with workplan.

### Table 2: `sessions` (NEW — track active parking)
```sql
CREATE TABLE IF NOT EXISTS sessions (
    session_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_id     TEXT NOT NULL,
    car_number    TEXT NOT NULL,
    entry_time    TEXT NOT NULL,
    exit_time     TEXT,
    status        TEXT DEFAULT 'ACTIVE',   -- ACTIVE / COMPLETED
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);
```

### Table 3: `transactions` (NEW — every payment attempt)
```sql
CREATE TABLE IF NOT EXISTS transactions (
    txn_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_id       TEXT NOT NULL,
    car_number      TEXT NOT NULL,
    entry_time      TEXT,
    exit_time       TEXT,
    duration_hours  REAL,
    fee_charged     REAL,
    wallet_before   REAL,
    wallet_after    REAL,
    status          TEXT,       -- SUCCESS / FAILED
    fail_reason     TEXT,       -- NULL if SUCCESS
    timestamp       TEXT DEFAULT (datetime('now','localtime')),
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);
```

---

## 👤 Member 1 — Shubam: `smart_parking.py` (Extend Existing)

### What to KEEP (already working):
- `register_driver()` — works, just add `registered_on` column
- `setup_serial()` — works
- `start_scanner()` — webcam + QR decode works

### What to ADD:

#### Fix `init_db()`:
```python
# Add sessions and transactions tables — call create_tables() from db_logger.py
from db_logger import create_tables
```

#### Fix `register_driver()`:
```python
# Change column name from 'name' to 'driver_name'
# Add registered_on = datetime.now().isoformat()
cursor.execute('''
    INSERT INTO drivers (driver_id, driver_name, car_number, car_model, contact, wallet_balance, registered_on)
    VALUES (?, ?, ?, ?, ?, ?, ?)
''', (driver_id, name, car_number, car_model, contact, 100.0, datetime.now().isoformat()))
```

#### Fix `start_scanner()` — after QR verified, call wallet module:
```python
# After driver found in DB — call Ramandeep's module
from wallet_payment import check_and_process_entry

result = check_and_process_entry(driver_id, entry_time=datetime.now().isoformat())

if result['status'] == 'SUCCESS':
    arduino.write(b'SCAN_OK\n')
    arduino.write(b'PAY_OK\n')
else:
    arduino.write(b'PAY_FAIL\n')
```

#### Add Exit Scanner:
```python
def start_exit_scanner():
    """Separate scanner for exit — triggered by IR Sensor 2 or manual"""
    # Scan QR → get driver_id
    # Call wallet_payment.process_exit(driver_id)
    # Log transaction via db_logger
    # Send LED_GREEN / LED_RED to Arduino
```

### New Main Menu (add options):
```
1. Register Driver & Generate QR
2. Start Entry Scanner
3. Start Exit Scanner          ← NEW
4. View Driver History         ← NEW
5. Add Wallet Balance          ← NEW (for demo/testing)
6. Exit
```

---

## 👤 Member 2 — Ramandeep: `wallet_payment.py` (NEW FILE)

```python
import sqlite3
import math
from datetime import datetime

DB_PATH = 'smart_parking.db'

def get_wallet_balance(driver_id):
    """Fetch current wallet balance for a driver"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT wallet_balance, driver_name, car_number FROM drivers WHERE driver_id=?", (driver_id,))
    result = cursor.fetchone()
    conn.close()
    return result  # (balance, name, car_number) or None

def check_and_process_entry(driver_id, entry_time):
    """
    Called at ENTRY. 
    Checks if balance >= 20 (minimum fee).
    If yes: logs session as ACTIVE, returns SUCCESS.
    If no: returns FAILED with reason.
    """
    driver = get_wallet_balance(driver_id)
    if not driver:
        return {'status': 'FAILED', 'reason': 'Driver not found'}
    
    balance, name, car_number = driver
    
    if balance < 20:
        return {
            'status': 'FAILED',
            'reason': 'Low Balance',
            'driver_name': name,
            'car_number': car_number,
            'balance': balance
        }
    
    # Log entry session
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO sessions (driver_id, car_number, entry_time, status)
        VALUES (?, ?, ?, 'ACTIVE')
    ''', (driver_id, car_number, entry_time))
    conn.commit()
    conn.close()
    
    return {
        'status': 'SUCCESS',
        'driver_name': name,
        'car_number': car_number,
        'balance': balance
    }

def calculate_fee(entry_time_str, exit_time_str):
    """
    fee = max(20, ceil(duration_hours) * 20)
    Minimum fee is Rs.20 even for < 1 hour.
    """
    fmt = "%Y-%m-%dT%H:%M:%S.%f"
    try:
        entry = datetime.fromisoformat(entry_time_str)
        exit_ = datetime.fromisoformat(exit_time_str)
    except:
        entry = datetime.strptime(entry_time_str, "%Y-%m-%d %H:%M:%S")
        exit_ = datetime.strptime(exit_time_str, "%Y-%m-%d %H:%M:%S")
    
    duration_seconds = (exit_ - entry).total_seconds()
    duration_hours = duration_seconds / 3600
    fee = max(20, math.ceil(duration_hours) * 20)
    return fee, round(duration_hours, 4)

def process_exit(driver_id, exit_time):
    """
    Called at EXIT.
    Finds active session → calculates fee → deducts from wallet → returns result dict.
    """
    # Get active session
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT session_id, entry_time, car_number 
        FROM sessions 
        WHERE driver_id=? AND status='ACTIVE'
        ORDER BY entry_time DESC LIMIT 1
    ''', (driver_id,))
    session = cursor.fetchone()
    
    if not session:
        conn.close()
        return {'status': 'FAILED', 'reason': 'No active session found'}
    
    session_id, entry_time, car_number = session
    
    # Calculate fee
    fee, duration_hours = calculate_fee(entry_time, exit_time)
    
    # Get current balance
    cursor.execute("SELECT wallet_balance, driver_name FROM drivers WHERE driver_id=?", (driver_id,))
    driver = cursor.fetchone()
    wallet_before = driver[0]
    driver_name = driver[1]
    
    if wallet_before >= fee:
        wallet_after = wallet_before - fee
        status = 'SUCCESS'
        fail_reason = None
        # Deduct wallet
        cursor.execute("UPDATE drivers SET wallet_balance=? WHERE driver_id=?", (wallet_after, driver_id))
    else:
        wallet_after = wallet_before
        status = 'FAILED'
        fail_reason = 'Low Balance'
    
    # Close session
    cursor.execute('''
        UPDATE sessions SET exit_time=?, status='COMPLETED' WHERE session_id=?
    ''', (exit_time, session_id))
    
    conn.commit()
    conn.close()
    
    return {
        'driver_id': driver_id,
        'driver_name': driver_name,
        'car_number': car_number,
        'entry_time': entry_time,
        'exit_time': exit_time,
        'duration_hours': duration_hours,
        'fee': fee,
        'wallet_before': wallet_before,
        'wallet_after': wallet_after,
        'status': status,
        'fail_reason': fail_reason
    }

def add_wallet_balance(driver_id, amount):
    """Top up wallet — for demo/testing"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE drivers SET wallet_balance = wallet_balance + ? WHERE driver_id=?", (amount, driver_id))
    conn.commit()
    conn.close()
```

---

## 👤 Member 3 — Rakhi: `db_logger.py` (NEW FILE)

```python
import sqlite3
import serial
from datetime import datetime

DB_PATH = 'smart_parking.db'

def create_tables():
    """Create all 3 tables if not exist. Call on startup."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS drivers (
        driver_id TEXT PRIMARY KEY, driver_name TEXT NOT NULL,
        car_number TEXT, car_model TEXT, contact TEXT,
        wallet_balance REAL DEFAULT 100.0,
        registered_on TEXT DEFAULT (datetime('now','localtime')))''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS sessions (
        session_id INTEGER PRIMARY KEY AUTOINCREMENT,
        driver_id TEXT, car_number TEXT, entry_time TEXT,
        exit_time TEXT, status TEXT DEFAULT 'ACTIVE')''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS transactions (
        txn_id INTEGER PRIMARY KEY AUTOINCREMENT,
        driver_id TEXT, car_number TEXT, entry_time TEXT,
        exit_time TEXT, duration_hours REAL, fee_charged REAL,
        wallet_before REAL, wallet_after REAL,
        status TEXT, fail_reason TEXT,
        timestamp TEXT DEFAULT (datetime('now','localtime')))''')
    
    conn.commit()
    conn.close()
    print("✅ All tables ready.")

def log_transaction(result_dict):
    """Insert transaction row from Ramandeep's result dict."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO transactions 
        (driver_id, car_number, entry_time, exit_time, duration_hours,
         fee_charged, wallet_before, wallet_after, status, fail_reason)
        VALUES (?,?,?,?,?,?,?,?,?,?)
    ''', (
        result_dict['driver_id'], result_dict['car_number'],
        result_dict['entry_time'], result_dict['exit_time'],
        result_dict['duration_hours'], result_dict['fee'],
        result_dict['wallet_before'], result_dict['wallet_after'],
        result_dict['status'], result_dict['fail_reason']
    ))
    conn.commit()
    conn.close()

def send_led_lcd(arduino, result_dict):
    """Send LED + LCD commands to Arduino based on payment result."""
    if arduino is None:
        return
    if result_dict['status'] == 'SUCCESS':
        arduino.write(b'LED_GREEN\n')
        name = result_dict['driver_name'][:8]   # LCD is 16 chars wide
        fee  = int(result_dict['fee'])
        cmd  = f"LCD_PAY_OK:{name}:{fee}\n"
        arduino.write(cmd.encode())
    else:
        arduino.write(b'LED_RED\n')
        arduino.write(b'LCD_PAY_FAIL\n')

def print_terminal_summary(result_dict):
    """Clean terminal print after every transaction."""
    r = result_dict
    print("\n" + "="*60)
    print(f"  Driver  : {r['driver_name']}")
    print(f"  Car     : {r['car_number']}")
    print(f"  Duration: {r['duration_hours']:.2f} hrs")
    print(f"  Fee     : Rs.{r['fee']}")
    print(f"  Status  : {r['status']}")
    if r['status'] == 'SUCCESS':
        print(f"  Balance : Rs.{r['wallet_before']} → Rs.{r['wallet_after']}")
    else:
        print(f"  Reason  : {r['fail_reason']}")
    print("="*60 + "\n")

def get_driver_history(driver_id):
    """Return all past transactions for a driver."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM transactions WHERE driver_id=? ORDER BY timestamp DESC", (driver_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_all_drivers():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT driver_id, driver_name, car_number, wallet_balance FROM drivers")
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_active_sessions():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT s.session_id, d.driver_name, s.car_number, s.entry_time
        FROM sessions s JOIN drivers d ON s.driver_id = d.driver_id
        WHERE s.status = 'ACTIVE'
    ''')
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_todays_stats():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    today = datetime.now().strftime('%Y-%m-%d')
    cursor.execute('''
        SELECT COUNT(*), SUM(fee_charged), 
               SUM(CASE WHEN status='SUCCESS' THEN 1 ELSE 0 END),
               SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END)
        FROM transactions WHERE timestamp LIKE ?
    ''', (f'{today}%',))
    row = cursor.fetchone()
    conn.close()
    return {
        'total_sessions': row[0] or 0,
        'total_revenue': row[1] or 0,
        'success': row[2] or 0,
        'failed': row[3] or 0
    }
```

---

## 👤 Member 3 — Rakhi: `flask_api.py` (NEW FILE)

```python
from flask import Flask, jsonify, request
from db_logger import get_all_drivers, get_active_sessions, get_todays_stats, get_driver_history
from wallet_payment import add_wallet_balance
import sqlite3

app = Flask(__name__)
DB_PATH = 'smart_parking.db'

@app.route('/api/slots', methods=['GET'])
def get_slots():
    """Live slot status — connects to Obj1 slot data"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Assumes slot_status table from Objective 1
    try:
        cursor.execute("SELECT slot_id, status FROM slot_status")
        slots = [{'slot_id': r[0], 'status': r[1]} for r in cursor.fetchall()]
    except:
        slots = [{'slot_id': i, 'status': 'UNKNOWN'} for i in range(1, 5)]
    conn.close()
    return jsonify(slots)

@app.route('/api/sessions', methods=['GET'])
def get_sessions():
    """All active parking sessions"""
    sessions = get_active_sessions()
    return jsonify([{
        'session_id': r[0], 'driver_name': r[1],
        'car_number': r[2], 'entry_time': r[3]
    } for r in sessions])

@app.route('/api/wallet', methods=['GET'])
def get_wallets():
    """All driver wallets"""
    drivers = get_all_drivers()
    return jsonify([{
        'driver_id': r[0], 'driver_name': r[1],
        'car_number': r[2], 'balance': r[3]
    } for r in drivers])

@app.route('/api/wallet/topup', methods=['POST'])
def topup_wallet():
    """Top up a driver's wallet — for demo"""
    data = request.json
    add_wallet_balance(data['driver_id'], data['amount'])
    return jsonify({'status': 'ok', 'message': f"Added Rs.{data['amount']}"})

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Today's summary stats"""
    return jsonify(get_todays_stats())

@app.route('/api/history/<driver_id>', methods=['GET'])
def driver_history(driver_id):
    """Transaction history for one driver"""
    rows = get_driver_history(driver_id)
    return jsonify([{
        'txn_id': r[0], 'car_number': r[2], 'entry_time': r[3],
        'exit_time': r[4], 'duration_hours': r[5], 'fee_charged': r[6],
        'wallet_before': r[7], 'wallet_after': r[8],
        'status': r[9], 'fail_reason': r[10], 'timestamp': r[11]
    } for r in rows])

@app.route('/api/transactions', methods=['GET'])
def all_transactions():
    """All transactions (today or all time)"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM transactions ORDER BY timestamp DESC LIMIT 50")
    rows = cursor.fetchall()
    conn.close()
    return jsonify([{
        'txn_id': r[0], 'driver_id': r[1], 'car_number': r[2],
        'fee_charged': r[6], 'status': r[9], 'timestamp': r[11]
    } for r in rows])

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
```

---

## 🎛️ Arduino Code — `smartpark_obj2.ino`

```cpp
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

LiquidCrystal_I2C lcd(0x27, 16, 2);

const int IR_ENTRY  = 2;   // Ramandeep
const int GREEN_LED = 5;   // Rakhi
const int RED_LED   = 6;   // Rakhi

String inputBuffer = "";

void setup() {
  Serial.begin(9600);
  lcd.init();
  lcd.backlight();
  pinMode(IR_ENTRY, INPUT_PULLUP);
  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  lcd.setCursor(0,0); lcd.print("SmartPark AI");
  lcd.setCursor(0,1); lcd.print("Ready...");
}

void loop() {
  // IR Entry trigger
  if (digitalRead(IR_ENTRY) == LOW) {
    unsigned long ts = millis();
    Serial.println("ENTRY:" + String(ts));
    delay(2000); // debounce
  }

  // Read serial commands from Python
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      processCommand(inputBuffer);
      inputBuffer = "";
    } else {
      inputBuffer += c;
    }
  }
}

void processCommand(String cmd) {
  cmd.trim();

  if (cmd == "SCAN_OK") {
    lcd.clear();
    lcd.setCursor(0,0); lcd.print("QR Scanned OK");
    lcd.setCursor(0,1); lcd.print("Processing...");
  }
  else if (cmd == "PAY_OK") {
    lcd.clear();
    lcd.setCursor(0,0); lcd.print("Payment OK!");
    lcd.setCursor(0,1); lcd.print("Gate Opening...");
  }
  else if (cmd == "PAY_FAIL") {
    lcd.clear();
    lcd.setCursor(0,0); lcd.print("Payment Failed");
    lcd.setCursor(0,1); lcd.print("Low Balance");
  }
  else if (cmd == "LED_GREEN") {
    for (int i = 0; i < 3; i++) {
      digitalWrite(GREEN_LED, HIGH); delay(500);
      digitalWrite(GREEN_LED, LOW);  delay(500);
    }
    lcd.setCursor(0,1); lcd.print("Welcome! Go In ");
  }
  else if (cmd == "LED_RED") {
    digitalWrite(RED_LED, HIGH); delay(3000);
    digitalWrite(RED_LED, LOW);
    lcd.setCursor(0,1); lcd.print("Entry Denied    ");
  }
  else if (cmd == "LCD_PAY_FAIL") {
    lcd.clear();
    lcd.setCursor(0,0); lcd.print("FAILED");
    lcd.setCursor(0,1); lcd.print("Recharge Wallet");
  }
  else if (cmd.startsWith("LCD_PAY_OK:")) {
    // Format: LCD_PAY_OK:DriverName:Fee
    int first = cmd.indexOf(':', 11);
    String driverName = cmd.substring(11, first);
    String fee = cmd.substring(first + 1);
    lcd.clear();
    lcd.setCursor(0,0); lcd.print(driverName.substring(0,16));
    lcd.setCursor(0,1); lcd.print("Fee:Rs." + fee + " OK");
  }
}
```

---

## 📊 Dashboard — `dashboard/index.html` (Step 6 — Rakhi)

5 panels, auto-refreshes every 5 seconds via fetch to Flask API:

| Panel | API Endpoint | Data Shown |
|---|---|---|
| 🅿️ Live Slots | `/api/slots` | Slot 1–4 colour coded OCCUPIED/FREE |
| 🚗 Active Sessions | `/api/sessions` | Driver name, car, entry time, duration |
| 👛 Wallet Panel | `/api/wallet` | All drivers, balance, top-up button |
| 📈 Today's Stats | `/api/stats` | Total sessions, revenue, success/fail count |
| 🧾 Transaction History | `/api/transactions` | Table: car, fee, status, time |

> **Tech stack:** Pure HTML + vanilla JS + CSS. No React/Vue needed. Use `setInterval(fetchAll, 5000)` for live updates.

---

## ⚙️ `requirements.txt`

```
opencv-python
qrcode[pil]
pyserial
Pillow
flask
flask-cors
```

---

## 📋 Step-by-Step Execution Plan

### Step 1 — Fix DB + Add Missing QR Cars (30 min) — Shubam
- [ ] Update `init_db()` to call `create_tables()` from `db_logger.py`
- [ ] Fix `drivers` table column `name` → `driver_name`
- [ ] Register 1 more test car so you have 4 total
- [ ] Verify all 4 QR PNGs open and scan correctly

### Step 2 — Build `db_logger.py` (30 min) — Rakhi
- [ ] Create file with `create_tables()`, `log_transaction()`, `send_led_lcd()`, `print_terminal_summary()`
- [ ] Test: `python -c "from db_logger import create_tables; create_tables()"`
- [ ] Verify all 3 tables created in DB browser or terminal

### Step 3 — Build `wallet_payment.py` (1–2 hr) — Ramandeep
- [ ] Create file with all 4 functions: `get_wallet_balance`, `check_and_process_entry`, `calculate_fee`, `process_exit`
- [ ] Unit test `calculate_fee`:
  - 20 min → Rs. 20 ✓
  - 65 min → Rs. 40 ✓
  - 2 hr 5 min → Rs. 60 ✓
- [ ] Test `process_exit()` with a manually inserted session row

### Step 4 — Connect Scanner → Wallet → Arduino (1 hr) — Shubam + Ramandeep
- [ ] In `start_scanner()`: after driver verified → call `check_and_process_entry()`
- [ ] Send `SCAN_OK`, then `PAY_OK` or `PAY_FAIL` to Arduino
- [ ] Add exit scanner function
- [ ] On exit: call `process_exit()` → `log_transaction()` → `send_led_lcd()` → `print_terminal_summary()`

### Step 5 — Build Flask API (1 hr) — Rakhi
- [ ] Create `flask_api.py` with all 6 endpoints
- [ ] `pip install flask flask-cors`
- [ ] Test each endpoint in browser: `http://localhost:5000/api/wallet`

### Step 6 — Build Dashboard (2–3 hr) — Rakhi
- [ ] Create `dashboard/index.html` with 5 panels
- [ ] Wire each panel to Flask API with `fetch()`
- [ ] Add `setInterval` auto-refresh every 5 sec
- [ ] Test: open in browser while a scan runs — data should update live

### Step 7 — Arduino → Dashboard Live Slot Status (1 hr) — Shubam
- [ ] When IR sensor detects car → Python updates slot_status table
- [ ] `/api/slots` reads from that table → dashboard shows live
- [ ] Test: cover IR sensor → slot turns OCCUPIED on dashboard

### Step 8 — Full End-to-End Test (1 hr) — All Team
- [ ] 4 cars, 4 QR codes, one by one
- [ ] Entry scan → gate opens → park → exit → fee deducted → dashboard updated
- [ ] Test LOW BALANCE case: set wallet to Rs.10, scan → LED_RED, LCD "Low Balance"
- [ ] Verify transactions table has correct rows after each test

### Step 9 — GitHub + README (1 hr) — Shubam
```
README.md must include:
- Project title + college name
- System architecture image
- Hardware list with pin diagram
- Setup instructions (pip install + COM port config)
- How to run: python smart_parking.py
- Demo screenshots (dashboard, terminal log, LCD photo)
- Team credits (Shubam / Ramandeep / Rakhi)
```

---

## 🧪 Test Cases Checklist

| Test | Input | Expected Output |
|---|---|---|
| QR Scan — valid driver, sufficient balance | Rs.100 balance | Gate opens, LED_GREEN 3x, LCD "Welcome" |
| QR Scan — valid driver, low balance | Rs.10 balance | Gate stays closed, LED_RED 3 sec, LCD "Low Balance" |
| Fee calc — 20 min parking | entry→exit = 20 min | Fee = Rs.20 |
| Fee calc — 65 min parking | entry→exit = 65 min | Fee = Rs.40 |
| Fee calc — 2 hr 5 min | entry→exit = 125 min | Fee = Rs.60 |
| Exit with no entry session | No active session | Error: "No active session found" |
| Wallet top-up API | POST /api/wallet/topup | Balance increases correctly |
| Dashboard live update | Scan car | Active sessions panel updates within 5 sec |

---

## 🚨 Important Notes

1. **DO NOT touch Objective 1 code** (IR servo gate, slot detection) — it's working. Only ADD to it.
2. **COM port** — Change `COM3` in `setup_serial()` to whatever port Arduino shows in Device Manager. Add auto-detect logic:
   ```python
   import serial.tools.list_ports
   ports = list(serial.tools.list_ports.comports())
   # Pick the one that says Arduino or USB Serial
   ```
3. **QR codes** — 3 already exist for Jugal and Karan. Register 1 more car (e.g., Ramandeep's) for 4 total.
4. **existing `drivers` table** — column is called `name` in current DB. Either migrate or handle both column names.
5. **Flask CORS** — Add `flask-cors` so dashboard HTML can call API without browser blocking.

---

## ⏱️ Time Estimate Summary

| Step | Owner | Time |
|---|---|---|
| Step 1 — DB fix + QR | Shubam | 30 min |
| Step 2 — db_logger.py | Rakhi | 30 min |
| Step 3 — wallet_payment.py | Ramandeep | 1–2 hr |
| Step 4 — Connect all modules | Shubam + Ramandeep | 1 hr |
| Step 5 — Flask API | Rakhi | 1 hr |
| Step 6 — Dashboard UI | Rakhi | 2–3 hr |
| Step 7 — Live slot → dashboard | Shubam | 1 hr |
| Step 8 — Full test | All | 1 hr |
| Step 9 — GitHub + README | Shubam | 1 hr |
| **Total** | | **~10–11 hr** |

---

*SmartPark AI | Minor Project | Guru Nanak Dev Engineering College, Ludhiana*
*Plan prepared based on: Obj2_QR_Wallet_Payment_WorkPlan.docx + existing smart_parking.py + project file explorer*
