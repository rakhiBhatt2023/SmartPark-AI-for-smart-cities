"""
SmartPark AI — Objective 2
Module: db_logger.py
Member: Rakhi (92400E)
Responsibilities:
  - Create and manage SQLite tables (drivers + transactions)
  - Receive payment result from Ramandeep's module
  - Send LED_GREEN / LED_RED and LCD commands to Arduino via pyserial
  - Log every transaction to the transactions table
  - Print clean terminal summary after every transaction
  - Expose get_driver_history() for past transaction lookup
"""

import sqlite3
import serial
import time
import csv
import os
from datetime import datetime

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
DB_PATH = "smart_parking.db"
COM_PORT = "COM3"          # Change to /dev/ttyUSB0 on Linux/Mac
BAUD_RATE = 9600
CSV_BACKUP = "transactions_backup.csv"


# ─────────────────────────────────────────────
# DATABASE SETUP
# ─────────────────────────────────────────────
def create_tables():
    """
    Creates both required tables if they don't already exist.
    Call this once at system startup.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Table 1: drivers
    # (Shubam's registration writes here; Rakhi ensures schema is correct)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS drivers (
            driver_id       TEXT PRIMARY KEY,
            driver_name     TEXT NOT NULL,
            car_number      TEXT NOT NULL,
            car_model       TEXT,
            contact         TEXT,
            wallet_balance  REAL DEFAULT 100.0,
            registered_on   TEXT
        )
    ''')

    # Table 2: transactions
    # (Rakhi writes here after every payment attempt)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            txn_id          INTEGER PRIMARY KEY AUTOINCREMENT,
            driver_id       TEXT NOT NULL,
            car_number      TEXT,
            entry_time      TEXT,
            exit_time       TEXT,
            duration_hours  REAL,
            fee_charged     REAL,
            wallet_before   REAL,
            wallet_after    REAL,
            status          TEXT,
            fail_reason     TEXT,
            timestamp       TEXT,
            FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
        )
    ''')

    conn.commit()
    conn.close()
    print("✅ Database tables ready (drivers + transactions).")


# ─────────────────────────────────────────────
# ARDUINO SERIAL SETUP
# ─────────────────────────────────────────────
def setup_serial():
    """
    Opens serial connection to Arduino Nano.
    Returns serial object or None if connection fails.
    """
    try:
        arduino = serial.Serial(COM_PORT, BAUD_RATE, timeout=1)
        time.sleep(2)  # Wait for Arduino to initialise
        print(f"✅ Arduino connected on {COM_PORT}")
        return arduino
    except Exception as e:
        print(f"⚠️  Arduino not connected ({e}). Running in software-only mode.")
        return None


# ─────────────────────────────────────────────
# CORE LOGGING FUNCTION
# ─────────────────────────────────────────────
def log_transaction(payment_result: dict, entry_time: str, exit_time: str,
                    duration_hours: float, wallet_before: float, arduino=None):
    """
    Main function called after Ramandeep's process_payment() returns.

    Parameters
    ----------
    payment_result : dict
        Keys expected: driver_id, car_number, fee, status, new_balance,
                       reason (optional), duration_hours (optional)
    entry_time     : str  — ISO timestamp of vehicle entry
    exit_time      : str  — ISO timestamp of vehicle exit
    duration_hours : float — parking duration already calculated
    wallet_before  : float — balance BEFORE deduction
    arduino        : serial.Serial object or None

    Returns
    -------
    txn_id : int — auto-incremented ID of the saved transaction row
    """
    driver_id      = payment_result.get("driver_id", "UNKNOWN")
    car_number     = payment_result.get("car_number", "UNKNOWN")
    fee            = payment_result.get("fee", 0)
    status         = payment_result.get("status", "FAILED")
    wallet_after   = payment_result.get("new_balance", wallet_before)
    fail_reason    = payment_result.get("reason", None)
    timestamp_now  = datetime.now().isoformat()

    # ── 1. Fetch driver name for LCD message ──────────────────────────────
    driver_name = _get_driver_name(driver_id)

    # ── 2. Save to SQLite ─────────────────────────────────────────────────
    txn_id = _insert_transaction(
        driver_id, car_number, entry_time, exit_time,
        duration_hours, fee, wallet_before, wallet_after,
        status, fail_reason, timestamp_now
    )

    # ── 3. Send commands to Arduino ───────────────────────────────────────
    _send_arduino_commands(arduino, status, driver_name, fee)

    # ── 4. Print terminal summary ─────────────────────────────────────────
    _print_summary(driver_name, car_number, fee, duration_hours,
                   status, wallet_before, wallet_after, fail_reason, txn_id)

    # ── 5. Append to CSV backup ───────────────────────────────────────────
    _write_csv_backup(
        txn_id, driver_id, car_number, entry_time, exit_time,
        duration_hours, fee, wallet_before, wallet_after,
        status, fail_reason, timestamp_now
    )

    return txn_id


# ─────────────────────────────────────────────
# ARDUINO COMMAND SENDER
# ─────────────────────────────────────────────
def _send_arduino_commands(arduino, status: str, driver_name: str, fee: float):
    """
    Sends LED and LCD serial commands to Arduino based on payment result.

    SUCCESS → LED_GREEN  +  LCD_PAY_OK:<name>:<fee>
    FAILED  → LED_RED    +  LCD_PAY_FAIL
    """
    if arduino is None:
        # Software-only mode — just print what would have been sent
        if status == "SUCCESS":
            print(f"   [Arduino] Would send → LED_GREEN")
            print(f"   [Arduino] Would send → LCD_PAY_OK:{driver_name}:{int(fee)}")
        else:
            print(f"   [Arduino] Would send → LED_RED")
            print(f"   [Arduino] Would send → LCD_PAY_FAIL")
        return

    try:
        if status == "SUCCESS":
            # Green LED: blink 3x (handled by Arduino on this command)
            arduino.write(b'LED_GREEN\n')
            time.sleep(0.1)

            # LCD line 1 = driver name, line 2 = fee + OK
            # Format: LCD_PAY_OK:<name>:<fee>
            # Name truncated to 8 chars to fit LCD line 1
            short_name = driver_name[:8] if driver_name else "Driver"
            lcd_cmd = f"LCD_PAY_OK:{short_name}:{int(fee)}\n"
            arduino.write(lcd_cmd.encode())
            print(f"📡 Sent to Arduino → LED_GREEN + {lcd_cmd.strip()}")

        else:
            # Red LED: ON for 3 sec (handled by Arduino)
            arduino.write(b'LED_RED\n')
            time.sleep(0.1)
            arduino.write(b'LCD_PAY_FAIL\n')
            print("📡 Sent to Arduino → LED_RED + LCD_PAY_FAIL")

    except Exception as e:
        print(f"⚠️  Serial write error: {e}")


# ─────────────────────────────────────────────
# DATABASE HELPERS
# ─────────────────────────────────────────────
def _get_driver_name(driver_id: str) -> str:
    """Returns driver_name from drivers table, or 'Driver' if not found."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT driver_name FROM drivers WHERE driver_id=?", (driver_id,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else "Driver"
    except Exception:
        return "Driver"


def _insert_transaction(driver_id, car_number, entry_time, exit_time,
                        duration_hours, fee_charged, wallet_before, wallet_after,
                        status, fail_reason, timestamp) -> int:
    """Inserts one row into the transactions table. Returns the new txn_id."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO transactions
        (driver_id, car_number, entry_time, exit_time, duration_hours,
         fee_charged, wallet_before, wallet_after, status, fail_reason, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (driver_id, car_number, entry_time, exit_time, duration_hours,
          fee_charged, wallet_before, wallet_after, status, fail_reason, timestamp))
    txn_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return txn_id


# ─────────────────────────────────────────────
# TERMINAL SUMMARY
# ─────────────────────────────────────────────
def _print_summary(driver_name, car_number, fee, duration_hours,
                   status, wallet_before, wallet_after, fail_reason, txn_id):
    """Prints a clean, readable transaction summary to the terminal."""
    status_icon = "✅" if status == "SUCCESS" else "❌"
    print("\n" + "═" * 56)
    print(f"  {status_icon}  TRANSACTION #{txn_id}  —  {status}")
    print("═" * 56)
    print(f"  Driver       : {driver_name}")
    print(f"  Car Number   : {car_number}")
    print(f"  Duration     : {duration_hours:.2f} hrs")
    print(f"  Fee Charged  : Rs. {fee}")
    print(f"  Wallet Before: Rs. {wallet_before:.2f}")
    if status == "SUCCESS":
        print(f"  Wallet After : Rs. {wallet_after:.2f}")
    else:
        print(f"  Reason       : {fail_reason}")
    print("═" * 56 + "\n")


# ─────────────────────────────────────────────
# CSV BACKUP
# ─────────────────────────────────────────────
def _write_csv_backup(txn_id, driver_id, car_number, entry_time, exit_time,
                      duration_hours, fee, wallet_before, wallet_after,
                      status, fail_reason, timestamp):
    """Appends one transaction row to the CSV backup file."""
    file_exists = os.path.isfile(CSV_BACKUP)
    with open(CSV_BACKUP, mode='a', newline='') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow([
                "txn_id", "driver_id", "car_number", "entry_time", "exit_time",
                "duration_hours", "fee_charged", "wallet_before", "wallet_after",
                "status", "fail_reason", "timestamp"
            ])
        writer.writerow([
            txn_id, driver_id, car_number, entry_time, exit_time,
            round(duration_hours, 4), fee, wallet_before, wallet_after,
            status, fail_reason, timestamp
        ])


# ─────────────────────────────────────────────
# QUERY HELPER
# ─────────────────────────────────────────────
def get_driver_history(driver_id: str) -> list:
    """
    Returns all past transactions for a given driver_id as a list of dicts.
    Most recent transaction first.

    Usage:
        history = get_driver_history("some-uuid-here")
        for row in history:
            print(row)
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # gives dict-like access
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM transactions
        WHERE driver_id = ?
        ORDER BY txn_id DESC
    ''', (driver_id,))
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()

    if not rows:
        print(f"ℹ️  No transaction history found for driver_id: {driver_id}")
    else:
        print(f"\n📋 Transaction history for {driver_id} ({len(rows)} records):")
        print(f"  {'TXN':>4}  {'Car':12}  {'Fee':>6}  {'Status':8}  {'Timestamp'}")
        print("  " + "-" * 56)
        for r in rows:
            print(f"  #{r['txn_id']:<3}  {r['car_number']:12}  "
                  f"Rs.{r['fee_charged']:<4}  {r['status']:8}  {r['timestamp'][:19]}")
    return rows


# ─────────────────────────────────────────────
# STANDALONE TEST  (run this file directly to test)
# ─────────────────────────────────────────────
if __name__ == "__main__":
    print("=== db_logger.py — Standalone Test ===\n")

    # Step 1: Create tables
    create_tables()

    # Step 2: Insert a dummy driver so FK doesn't fail
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        INSERT OR IGNORE INTO drivers
        (driver_id, driver_name, car_number, car_model, contact, wallet_balance, registered_on)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', ("TEST-001", "Harpreet Singh", "PB10AB1234", "Swift", "9876543210",
          200.0, datetime.now().isoformat()))
    conn.commit()
    conn.close()

    # Step 3: Simulate a SUCCESS payment result (no Arduino connected)
    print("\n--- Test 1: SUCCESS payment ---")
    result_success = {
        "driver_id"  : "TEST-001",
        "car_number" : "PB10AB1234",
        "fee"        : 40,
        "status"     : "SUCCESS",
        "new_balance": 160.0,
        "reason"     : None,
        "duration_hours": 2.0
    }
    log_transaction(
        payment_result  = result_success,
        entry_time      = "2025-05-03 10:00:00",
        exit_time       = "2025-05-03 12:00:00",
        duration_hours  = 2.0,
        wallet_before   = 200.0,
        arduino         = None   # No Arduino in test mode
    )

    # Step 4: Simulate a FAILED payment result
    print("--- Test 2: FAILED payment ---")
    result_fail = {
        "driver_id"  : "TEST-001",
        "car_number" : "PB10AB1234",
        "fee"        : 20,
        "status"     : "FAILED",
        "new_balance": 10.0,
        "reason"     : "Low Balance",
        "duration_hours": 0.5
    }
    log_transaction(
        payment_result  = result_fail,
        entry_time      = "2025-05-03 14:00:00",
        exit_time       = "2025-05-03 14:30:00",
        duration_hours  = 0.5,
        wallet_before   = 10.0,
        arduino         = None
    )

    # Step 5: Check history
    get_driver_history("TEST-001")