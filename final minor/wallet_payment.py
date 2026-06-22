"""
wallet_payment.py — Ramandeep Kaur | Objective 2
Smart Parking System — QR Registration, Fee Calculation, Wallet Payment
Corrected & completed version (all workplan gaps fixed)
"""

import sqlite3
import uuid
import qrcode
import serial
import serial.tools.list_ports
from datetime import datetime
from math import ceil
import os
import csv

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
DB_PATH = "smart_parking.db"
QR_OUTPUT_DIR = "qr_codes"
DEFAULT_RATE_PER_HOUR = 20       # Rs. per hour
MINIMUM_WALLET_BALANCE = 20      # Rs. minimum required to enter
ARDUINO_BAUD = 9600

os.makedirs(QR_OUTPUT_DIR, exist_ok=True)


# ─────────────────────────────────────────────
# ARDUINO CONNECTION (auto-detect port)
# ─────────────────────────────────────────────
def connect_arduino(port=None):
    """
    Connect to Arduino. If port is None, auto-detects the first available
    COM/ttyUSB port. Returns serial object or None if unavailable.
    """
    if port is None:
        ports = list(serial.tools.list_ports.comports())
        for p in ports:
            if "USB" in p.description or "Arduino" in p.description or "CH340" in p.description:
                port = p.device
                break
        if port is None and ports:
            port = ports[0].device  # fallback to first available

    if port is None:
        print("[Arduino] No port found. Running in software-only mode.")
        return None

    try:
        arduino = serial.Serial(port, ARDUINO_BAUD, timeout=1)
        print(f"[Arduino] Connected on {port}")
        return arduino
    except serial.SerialException as e:
        print(f"[Arduino] Could not connect on {port}: {e}")
        return None


def send_command(arduino, command):
    """Send a newline-terminated command string to Arduino."""
    if arduino and arduino.is_open:
        try:
            arduino.write((command + "\n").encode())
            print(f"[Arduino] Sent: {command}")
        except Exception as e:
            print(f"[Arduino] Send error: {e}")
    else:
        print(f"[Arduino] (software-only) Command: {command}")


# ─────────────────────────────────────────────
# DATABASE INIT
# ─────────────────────────────────────────────
def init_db():
    """
    Create all required tables if they don't exist.
    Tables: drivers, sessions, transactions
    """
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Drivers table — includes registered_on timestamp (was missing)
    c.execute("""
        CREATE TABLE IF NOT EXISTS drivers (
            driver_id   TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            vehicle_no  TEXT NOT NULL,
            phone       TEXT,
            wallet      REAL DEFAULT 0.0,
            registered_on TEXT DEFAULT (datetime('now','localtime'))
        )
    """)

    # Sessions table — tracks entry/exit times (was missing entirely)
    c.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            session_id  TEXT PRIMARY KEY,
            driver_id   TEXT NOT NULL,
            entry_time  TEXT NOT NULL,
            exit_time   TEXT,
            fee         REAL,
            status      TEXT DEFAULT 'ACTIVE',
            FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
        )
    """)

    # Transactions table — payment records (was missing entirely)
    c.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            txn_id          TEXT PRIMARY KEY,
            driver_id       TEXT NOT NULL,
            session_id      TEXT,
            amount          REAL NOT NULL,
            wallet_before   REAL NOT NULL,
            wallet_after    REAL NOT NULL,
            status          TEXT NOT NULL,
            timestamp       TEXT DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
        )
    """)

    conn.commit()
    conn.close()
    print("[DB] Tables initialised.")


# ─────────────────────────────────────────────
# DRIVER REGISTRATION
# ─────────────────────────────────────────────
def register_driver():
    """
    Collect driver details interactively, save to DB, generate QR code PNG.
    Returns driver_id.
    """
    print("\n=== DRIVER REGISTRATION ===")
    name       = input("Enter driver name       : ").strip()
    vehicle_no = input("Enter vehicle number    : ").strip().upper()
    phone      = input("Enter phone number      : ").strip()

    try:
        initial_wallet = float(input("Initial wallet amount (Rs.): ").strip())
    except ValueError:
        initial_wallet = 0.0

    driver_id = str(uuid.uuid4())

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO drivers (driver_id, name, vehicle_no, phone, wallet)
        VALUES (?, ?, ?, ?, ?)
    """, (driver_id, name, vehicle_no, phone, initial_wallet))
    conn.commit()
    conn.close()

    # Generate QR code
    qr_path = os.path.join(QR_OUTPUT_DIR, f"{driver_id}.png")
    qr = qrcode.make(driver_id)
    qr.save(qr_path)

    print(f"\n[✓] Driver registered!")
    print(f"    ID        : {driver_id}")
    print(f"    Name      : {name}")
    print(f"    Vehicle   : {vehicle_no}")
    print(f"    Wallet    : Rs.{initial_wallet:.2f}")
    print(f"    QR Code   : {qr_path}")

    return driver_id


# ─────────────────────────────────────────────
# WALLET OPERATIONS
# ─────────────────────────────────────────────
def get_wallet_balance(driver_id):
    """Return current wallet balance for a driver. Returns None if not found."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT wallet FROM drivers WHERE driver_id = ?", (driver_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None


def get_driver_info(driver_id):
    """Return (name, vehicle_no, wallet) tuple or None."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name, vehicle_no, wallet FROM drivers WHERE driver_id = ?", (driver_id,))
    row = c.fetchone()
    conn.close()
    return row  # (name, vehicle_no, wallet) or None


def recharge_wallet(driver_id, amount):
    """Add amount to driver's wallet. Returns new balance."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE drivers SET wallet = wallet + ? WHERE driver_id = ?", (amount, driver_id))
    conn.commit()
    c.execute("SELECT wallet FROM drivers WHERE driver_id = ?", (driver_id,))
    new_balance = c.fetchone()[0]
    conn.close()
    print(f"[Wallet] Recharged Rs.{amount:.2f} → New balance: Rs.{new_balance:.2f}")
    return new_balance


# ─────────────────────────────────────────────
# FEE CALCULATION
# ─────────────────────────────────────────────
def calculate_fee(entry_time, exit_time=None):
    """
    Calculate parking fee.
    Minimum Rs.20, then Rs.20 per started hour.
    Accepts datetime objects or ISO strings or '%Y-%m-%d %H:%M:%S' strings.
    Returns (fee, duration_hours).
    """
    def parse_dt(dt):
        if isinstance(dt, datetime):
            return dt
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
            try:
                return datetime.strptime(dt, fmt)
            except ValueError:
                continue
        raise ValueError(f"Cannot parse datetime: {dt}")

    if exit_time is None:
        exit_time = datetime.now()

    entry_dt = parse_dt(entry_time)
    exit_dt  = parse_dt(exit_time)

    duration_seconds = (exit_dt - entry_dt).total_seconds()
    duration_hours   = max(duration_seconds / 3600, 0)
    fee = max(MINIMUM_WALLET_BALANCE, ceil(duration_hours) * DEFAULT_RATE_PER_HOUR)

    return fee, duration_hours


# ─────────────────────────────────────────────
# ENTRY SCANNER
# ─────────────────────────────────────────────
def start_entry_scanner(arduino=None):
    """
    Entry point QR scan:
    1. Verify driver exists in DB.
    2. Check wallet >= MINIMUM_WALLET_BALANCE.
    3. If OK → send SCAN_OK + LED_GREEN, save session entry_time.
    4. If wallet too low → send SCAN_FAIL + LED_RED.
    """
    print("\n=== ENTRY SCANNER ===")
    driver_id = input("Scan QR (enter driver ID): ").strip()

    info = get_driver_info(driver_id)
    if not info:
        print("[✗] Driver not registered.")
        send_command(arduino, "SCAN_FAIL")
        send_command(arduino, "LED_RED")
        return None

    name, vehicle_no, wallet = info

    if wallet < MINIMUM_WALLET_BALANCE:
        print(f"[✗] Insufficient balance: Rs.{wallet:.2f} (min Rs.{MINIMUM_WALLET_BALANCE})")
        send_command(arduino, "SCAN_FAIL")
        send_command(arduino, "LED_RED")
        return None

    # Save session entry time
    session_id = str(uuid.uuid4())
    entry_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO sessions (session_id, driver_id, entry_time, status)
        VALUES (?, ?, ?, 'ACTIVE')
    """, (session_id, driver_id, entry_time))
    conn.commit()
    conn.close()

    send_command(arduino, "SCAN_OK")
    send_command(arduino, "LED_GREEN")

    print(f"[✓] Entry granted → {name} | {vehicle_no} | Balance: Rs.{wallet:.2f}")
    print(f"    Session ID : {session_id}")
    print(f"    Entry Time : {entry_time}")

    return session_id


# ─────────────────────────────────────────────
# PAYMENT PROCESSING
# ─────────────────────────────────────────────
def process_payment(driver_id, session_id=None, arduino=None):
    """
    Process exit payment:
    1. Fetch active session entry_time from DB (falls back to 1hr ago if no session).
    2. Calculate fee.
    3. Check wallet balance.
    4. Deduct fee and save transaction record.
    5. Send LED_GREEN/LED_RED + PAY_OK/PAY_FAIL to Arduino.
    Returns result dict for Rakhi's log_transaction().
    """
    info = get_driver_info(driver_id)
    if not info:
        return {"status": "FAIL", "reason": "Driver not found"}

    name, vehicle_no, wallet_before = info

    # Fetch entry time from sessions table
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    if session_id:
        c.execute("SELECT entry_time FROM sessions WHERE session_id = ? AND driver_id = ?",
                  (session_id, driver_id))
    else:
        # Get the most recent active session for this driver
        c.execute("""
            SELECT session_id, entry_time FROM sessions
            WHERE driver_id = ? AND status = 'ACTIVE'
            ORDER BY entry_time DESC LIMIT 1
        """, (driver_id,))

    row = c.fetchone()

    if row:
        if session_id:
            entry_time = row[0]
        else:
            session_id, entry_time = row
        entry_time_str = entry_time
    else:
        # Fallback for demo/testing (no session in DB)
        print("[WARN] No active session found. Using 1-hour ago as entry time (demo mode).")
        entry_time = datetime.now().replace(minute=datetime.now().minute - 1)
        from datetime import timedelta
        entry_time = datetime.now() - timedelta(hours=1)
        entry_time_str = entry_time.strftime("%Y-%m-%d %H:%M:%S")
        session_id = None

    exit_time = datetime.now()
    exit_time_str = exit_time.strftime("%Y-%m-%d %H:%M:%S")

    fee, duration_hours = calculate_fee(entry_time_str, exit_time_str)

    # ── PAYMENT ──
    if wallet_before < fee:
        # Payment failed
        send_command(arduino, "PAY_FAIL")
        send_command(arduino, "LED_RED")

        result = {
            "status"         : "FAIL",
            "driver_id"      : driver_id,
            "session_id"     : session_id,
            "name"           : name,
            "vehicle_no"     : vehicle_no,
            "entry_time"     : entry_time_str,
            "exit_time"      : exit_time_str,
            "duration_hours" : round(duration_hours, 2),
            "fee"            : fee,
            "wallet_before"  : wallet_before,
            "wallet_after"   : wallet_before,
            "reason"         : f"Insufficient balance (Rs.{wallet_before:.2f} < Rs.{fee:.2f})"
        }
        print(f"\n[✗] PAY_FAIL — {name} | Fee Rs.{fee:.2f} | Balance Rs.{wallet_before:.2f}")

    else:
        # Deduct fee
        wallet_after = wallet_before - fee
        c.execute("UPDATE drivers SET wallet = ? WHERE driver_id = ?", (wallet_after, driver_id))

        # Record transaction
        txn_id = str(uuid.uuid4())
        c.execute("""
            INSERT INTO transactions
                (txn_id, driver_id, session_id, amount, wallet_before, wallet_after, status)
            VALUES (?, ?, ?, ?, ?, ?, 'SUCCESS')
        """, (txn_id, driver_id, session_id, fee, wallet_before, wallet_after))

        # Close the session
        if session_id:
            c.execute("""
                UPDATE sessions SET exit_time = ?, fee = ?, status = 'CLOSED'
                WHERE session_id = ?
            """, (exit_time_str, fee, session_id))

        conn.commit()

        send_command(arduino, f"PAY_OK:{name}:{int(fee)}")
        send_command(arduino, "LED_GREEN")

        result = {
            "status"         : "SUCCESS",
            "driver_id"      : driver_id,
            "session_id"     : session_id,
            "txn_id"         : txn_id,
            "name"           : name,
            "vehicle_no"     : vehicle_no,
            "entry_time"     : entry_time_str,
            "exit_time"      : exit_time_str,
            "duration_hours" : round(duration_hours, 2),
            "fee"            : fee,
            "wallet_before"  : wallet_before,
            "wallet_after"   : wallet_after
        }
        print(f"\n[✓] PAY_OK — {name} | Duration: {duration_hours:.2f}h | "
              f"Fee: Rs.{fee:.2f} | Remaining: Rs.{wallet_after:.2f}")

    conn.close()
    return result


# ─────────────────────────────────────────────
# EXIT SCANNER (full exit flow)
# ─────────────────────────────────────────────
def start_exit_scanner(arduino=None):
    """Full exit flow: scan QR → process payment → gate open/deny."""
    print("\n=== EXIT SCANNER ===")
    driver_id = input("Scan QR (enter driver ID): ").strip()

    result = process_payment(driver_id, arduino=arduino)

    if result["status"] == "SUCCESS":
        send_command(arduino, "GATE_OPEN")
        print("[✓] Gate opening...")
    else:
        print(f"[✗] Gate denied — {result.get('reason', 'Payment failed')}")

    return result


# ─────────────────────────────────────────────
# MAIN MENU (standalone testing)
# ─────────────────────────────────────────────
def main():
    init_db()
    arduino = connect_arduino()   # auto-detects port; None = software-only mode

    while True:
        print("\n=============================")
        print("   SMART PARKING — OBJ 2    ")
        print("=============================")
        print("1. Register Driver")
        print("2. Recharge Wallet")
        print("3. Check Balance")
        print("4. Entry Scanner")
        print("5. Exit Scanner (Payment)")
        print("6. Exit")
        print("-----------------------------")

        choice = input("Choice: ").strip()

        if choice == "1":
            register_driver()

        elif choice == "2":
            did = input("Driver ID: ").strip()
            try:
                amt = float(input("Amount to recharge (Rs.): ").strip())
                recharge_wallet(did, amt)
            except ValueError:
                print("Invalid amount.")

        elif choice == "3":
            did = input("Driver ID: ").strip()
            bal = get_wallet_balance(did)
            if bal is None:
                print("Driver not found.")
            else:
                print(f"Balance: Rs.{bal:.2f}")

        elif choice == "4":
            start_entry_scanner(arduino)

        elif choice == "5":
            start_exit_scanner(arduino)

        elif choice == "6":
            if arduino and arduino.is_open:
                arduino.close()
            print("Bye!")
            break

        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()