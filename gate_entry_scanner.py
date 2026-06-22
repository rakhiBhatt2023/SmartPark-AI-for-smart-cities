"""
gate_entry_scanner.py — Smart Parking Gate Entry System
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FLOW:
  1. Webcam se QR code scan hota hai
  2. Driver details + wallet balance screen pe dikhta hai
  3. Agar wallet >= 20 Rs. → 20 Rs. deduct hote hain
  4. "FEES DEDUCTED" screen pe bada message aata hai
  5. Sirf tab hi Arduino ko GATE_OPEN signal jata hai
  6. Agar balance kam hai → "INSUFFICIENT BALANCE" + gate band rehta hai

USAGE:
  python gate_entry_scanner.py

REQUIREMENTS:
  pip install opencv-python pyserial

DB: smart_parking.db  (same folder mein hona chahiye)
"""

import cv2
import sqlite3
import time
import os
import serial
import serial.tools.list_ports
from datetime import datetime

# ──────────────────────────────────────────────
# CONFIG — apni zarurat ke hisaab se badlo
# ──────────────────────────────────────────────
DB_PATH         = "smart_parking.db"   # DB file path (same folder)
ENTRY_FEE       = 20                   # Rs. deduct at gate
COOLDOWN_SEC    = 5                    # Same QR dobara scan na ho (seconds)
ARDUINO_BAUD    = 9600

# Arduino auto-detect ON rakhein (True) ya manually port set karein
ARDUINO_AUTO    = True
ARDUINO_PORT    = "COM3"               # ARDUINO_AUTO=False hone par use hoga

# ──────────────────────────────────────────────
# COLORS (BGR format for OpenCV)
# ──────────────────────────────────────────────
BLACK  = (0,   0,   0)
WHITE  = (255, 255, 255)
GREEN  = (0,   200, 80)
RED    = (0,   50,  220)
ORANGE = (0,   140, 255)
BLUE   = (200, 80,  0)
DARK   = (30,  30,  30)
YELLOW = (0,   220, 220)


# ══════════════════════════════════════════════
# ARDUINO
# ══════════════════════════════════════════════
def connect_arduino():
    """Arduino se connect karo. Nahi mila to None return."""
    if ARDUINO_AUTO:
        ports = list(serial.tools.list_ports.comports())
        for p in ports:
            desc = p.description.upper()
            if any(kw in desc for kw in ("USB", "ARDUINO", "CH340", "CP210")):
                try:
                    ard = serial.Serial(p.device, ARDUINO_BAUD, timeout=1)
                    time.sleep(2)
                    print(f"[Arduino] Connected: {p.device}")
                    return ard
                except Exception:
                    pass
        # Fallback — first available port
        if ports:
            try:
                ard = serial.Serial(ports[0].device, ARDUINO_BAUD, timeout=1)
                time.sleep(2)
                print(f"[Arduino] Connected (fallback): {ports[0].device}")
                return ard
            except Exception:
                pass
    else:
        try:
            ard = serial.Serial(ARDUINO_PORT, ARDUINO_BAUD, timeout=1)
            time.sleep(2)
            print(f"[Arduino] Connected: {ARDUINO_PORT}")
            return ard
        except Exception as e:
            print(f"[Arduino] Failed ({ARDUINO_PORT}): {e}")

    print("[Arduino] Not connected — Software-only mode.")
    return None


def send_cmd(arduino, cmd):
    """Arduino ko command bhejo (newline terminated)."""
    if arduino and arduino.is_open:
        try:
            arduino.write((cmd + "\n").encode())
            print(f"[Arduino → ] {cmd}")
        except Exception as e:
            print(f"[Arduino] Send error: {e}")
    else:
        print(f"[Arduino → ] (sim) {cmd}")


# ══════════════════════════════════════════════
# DATABASE
# ══════════════════════════════════════════════
def get_driver(driver_id):
    """
    DB se driver dhundo driver_id se.
    Returns dict ya None.
    Dono table schemas handle karta hai (old + new).
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Pata karo kaunse columns hain
    c.execute("PRAGMA table_info(drivers)")
    cols = {row["name"] for row in c.fetchall()}

    # wallet column ka naam detect karo
    wallet_col = "wallet" if "wallet" in cols else "wallet_balance"
    name_col   = "name"
    car_col    = "vehicle_no" if "vehicle_no" in cols else "car_number"
    model_col  = "car_model" if "car_model" in cols else None

    # Query build karo
    extra = f", {model_col}" if model_col else ""
    c.execute(
        f"SELECT driver_id, {name_col}, {car_col}, {wallet_col}{extra} "
        f"FROM drivers WHERE driver_id = ?",
        (driver_id,)
    )
    row = c.fetchone()
    conn.close()

    if not row:
        return None

    return {
        "driver_id"  : row[0],
        "name"       : row[1],
        "car_number" : row[2],
        "wallet"     : row[3],
        "car_model"  : row[4] if model_col else "—",
        "wallet_col" : wallet_col,
        "car_col"    : car_col,
    }


def deduct_fee(driver_id, amount, wallet_col):
    """Wallet se amount ghata do. Returns (success, new_balance)."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(f"SELECT {wallet_col} FROM drivers WHERE driver_id = ?", (driver_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return False, 0

    balance = row[0]
    if balance < amount:
        conn.close()
        return False, balance

    new_bal = balance - amount
    c.execute(f"UPDATE drivers SET {wallet_col} = ? WHERE driver_id = ?", (new_bal, driver_id))
    conn.commit()
    conn.close()
    return True, new_bal


# ══════════════════════════════════════════════
# QR DATA PARSE
# ══════════════════════════════════════════════
def parse_qr(data: str):
    """
    QR data se driver_id nikalo.
    Format 1: plain UUID          → direct driver_id
    Format 2: uuid|car|name|phone → driver_id = parts[0]
    """
    data = data.strip()
    if "|" in data:
        return data.split("|")[0]
    return data


# ══════════════════════════════════════════════
# UI DRAWING
# ══════════════════════════════════════════════
def draw_scanning_ui(frame):
    """Default scanning screen — camera feed + instructions."""
    h, w = frame.shape[:2]
    overlay = frame.copy()

    # Top bar
    cv2.rectangle(overlay, (0, 0), (w, 60), DARK, -1)
    cv2.addWeighted(overlay, 0.8, frame, 0.2, 0, frame)
    cv2.putText(frame, "SMART PARKING — GATE SCANNER",
                (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.85, YELLOW, 2)

    # Center box guide
    cx, cy, box = w // 2, h // 2, 200
    cv2.rectangle(frame, (cx - box, cy - box), (cx + box, cy + box), GREEN, 2)
    cv2.putText(frame, "QR CODE YAHAN RAKHEIN",
                (cx - 160, cy + box + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, GREEN, 2)

    # Bottom bar
    cv2.rectangle(frame, (0, h - 40), (w, h), DARK, -1)
    ts = datetime.now().strftime("%d-%m-%Y  %H:%M:%S")
    cv2.putText(frame, ts, (w - 270, h - 12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, WHITE, 1)
    cv2.putText(frame, "Press Q to quit",
                (20, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.6, WHITE, 1)

    return frame


def draw_info_screen(driver, status, new_balance=None):
    """
    Full info screen — driver details + payment result.
    status: 'processing' | 'success' | 'fail' | 'unknown'
    """
    W, H = 700, 500
    canvas = np.zeros((H, W, 3), dtype=np.uint8)
    canvas[:] = (25, 25, 35)   # dark background

    # ── Header ──
    header_color = {
        "processing" : BLUE,
        "success"    : GREEN,
        "fail"       : RED,
        "unknown"    : ORANGE,
    }.get(status, ORANGE)

    cv2.rectangle(canvas, (0, 0), (W, 70), header_color, -1)
    cv2.putText(canvas, "SMART PARKING SYSTEM",
                (180, 45), cv2.FONT_HERSHEY_DUPLEX, 1.0, WHITE, 2)

    # ── Driver details card ──
    cv2.rectangle(canvas, (30, 90), (W - 30, 310), (50, 50, 65), -1)
    cv2.rectangle(canvas, (30, 90), (W - 30, 310), (100, 100, 130), 2)

    def row(label, value, y, val_color=WHITE):
        cv2.putText(canvas, label, (60, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (160, 160, 180), 1)
        cv2.putText(canvas, str(value), (280, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, val_color, 2)

    row("Driver Name  :",  driver["name"],       135)
    row("Car Number   :",  driver["car_number"],  180)
    row("Car Model    :",  driver["car_model"],   225)
    row("Wallet       :",  f"Rs. {driver['wallet']:.2f}", 270,
        GREEN if driver["wallet"] >= ENTRY_FEE else RED)

    # ── Status box ──
    if status == "success":
        cv2.rectangle(canvas, (30, 325), (W - 30, 430), (0, 80, 30), -1)
        cv2.rectangle(canvas, (30, 325), (W - 30, 430), GREEN, 3)
        cv2.putText(canvas, "✓  FEES DEDUCTED  —  Rs.20",
                    (80, 370), cv2.FONT_HERSHEY_DUPLEX, 0.95, GREEN, 2)
        if new_balance is not None:
            cv2.putText(canvas, f"New Balance : Rs. {new_balance:.2f}",
                        (80, 415), cv2.FONT_HERSHEY_SIMPLEX, 0.75, WHITE, 1)
        cv2.putText(canvas, "GATE OPENING...",
                    (230, 470), cv2.FONT_HERSHEY_SIMPLEX, 0.85, GREEN, 2)

    elif status == "fail":
        cv2.rectangle(canvas, (30, 325), (W - 30, 430), (60, 0, 0), -1)
        cv2.rectangle(canvas, (30, 325), (W - 30, 430), RED, 3)
        cv2.putText(canvas, "✗  INSUFFICIENT BALANCE",
                    (100, 370), cv2.FONT_HERSHEY_DUPLEX, 0.95, RED, 2)
        cv2.putText(canvas, f"Required: Rs.{ENTRY_FEE}  |  Available: Rs.{driver['wallet']:.2f}",
                    (80, 415), cv2.FONT_HERSHEY_SIMPLEX, 0.7, ORANGE, 1)
        cv2.putText(canvas, "GATE CLOSED — PLEASE RECHARGE",
                    (130, 470), cv2.FONT_HERSHEY_SIMPLEX, 0.75, RED, 2)

    elif status == "unknown":
        cv2.rectangle(canvas, (30, 325), (W - 30, 430), (60, 40, 0), -1)
        cv2.rectangle(canvas, (30, 325), (W - 30, 430), ORANGE, 3)
        cv2.putText(canvas, "✗  DRIVER NOT REGISTERED",
                    (120, 390), cv2.FONT_HERSHEY_DUPLEX, 0.95, ORANGE, 2)
        cv2.putText(canvas, "GATE CLOSED",
                    (270, 460), cv2.FONT_HERSHEY_SIMPLEX, 0.85, ORANGE, 2)

    elif status == "processing":
        cv2.rectangle(canvas, (30, 325), (W - 30, 430), (30, 50, 80), -1)
        cv2.putText(canvas, "⏳  Processing...",
                    (220, 390), cv2.FONT_HERSHEY_SIMPLEX, 0.9, BLUE, 2)

    # Timestamp bottom
    ts = datetime.now().strftime("%d-%m-%Y  %H:%M:%S")
    cv2.putText(canvas, ts, (W - 260, H - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (120, 120, 120), 1)

    return canvas


# ══════════════════════════════════════════════
# MAIN SCANNER
# ══════════════════════════════════════════════
def run_gate_scanner():
    """Main loop — QR scan + payment + gate control."""
    global np
    import numpy as np

    print("\n" + "═" * 55)
    print("   SMART PARKING — GATE ENTRY SCANNER")
    print("═" * 55)
    print(f"   DB      : {os.path.abspath(DB_PATH)}")
    print(f"   Fee     : Rs.{ENTRY_FEE}")
    print(f"   Cooldown: {COOLDOWN_SEC}s")
    print("═" * 55 + "\n")

    # DB check
    if not os.path.exists(DB_PATH):
        print(f"[ERROR] Database nahi mili: {DB_PATH}")
        print("  → smart_parking.db isi folder mein honi chahiye.")
        return

    # Arduino
    arduino = connect_arduino()

    # Webcam
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERROR] Webcam nahi mili. Check karo camera connected hai.")
        return

    detector  = cv2.QRCodeDetector()
    cooldown  = {}          # {driver_id: last_scan_timestamp}
    info_canvas = None      # Info screen (shown in separate window)
    info_until  = 0         # Epoch — info screen kitne time tak dikhao

    SCANNER_WIN = "Smart Parking — Gate Scanner"
    INFO_WIN    = "Smart Parking — Driver Info"

    cv2.namedWindow(SCANNER_WIN, cv2.WINDOW_NORMAL)
    cv2.namedWindow(INFO_WIN,    cv2.WINDOW_NORMAL)
    cv2.resizeWindow(INFO_WIN, 700, 500)

    print("[System] Scanner ready. QR code camera ke saamne rakho.\n")

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[ERROR] Camera frame nahi mili.")
            break

        # ── QR Detect ──
        data, bbox, _ = detector.detectAndDecode(frame)

        if data:
            driver_id = parse_qr(data)
            now = time.time()

            # Cooldown check (ek hi QR baar baar scan na ho)
            if driver_id in cooldown and now - cooldown[driver_id] < COOLDOWN_SEC:
                pass   # Still in cooldown, ignore
            else:
                cooldown[driver_id] = now
                print(f"\n[QR] Scanned — ID: {driver_id}")

                # ── DB Lookup ──
                driver = get_driver(driver_id)

                if driver is None:
                    print(f"[DB] Driver not found: {driver_id}")
                    send_cmd(arduino, "SCAN_FAIL")
                    send_cmd(arduino, "LED_RED")
                    # Show unknown screen
                    fake = {
                        "name": "???", "car_number": "???",
                        "car_model": "???", "wallet": 0
                    }
                    info_canvas = draw_info_screen(fake, "unknown")
                    info_until  = now + 4

                else:
                    print(f"[DB] Found: {driver['name']} | {driver['car_number']} | Rs.{driver['wallet']:.2f}")

                    # Show processing screen briefly
                    info_canvas = draw_info_screen(driver, "processing")
                    info_until  = now + 0.5

                    # ── Payment ──
                    success, new_balance = deduct_fee(
                        driver_id, ENTRY_FEE, driver["wallet_col"]
                    )

                    if success:
                        print(f"[Payment] ✓ Rs.{ENTRY_FEE} deducted. New balance: Rs.{new_balance:.2f}")
                        send_cmd(arduino, "FEES_DEDUCTED")
                        send_cmd(arduino, "LED_GREEN")
                        time.sleep(0.3)              # LCD update ke liye wait
                        send_cmd(arduino, "GATE_OPEN")

                        # Update driver dict for display (refreshed balance)
                        driver["wallet"] = new_balance + ENTRY_FEE  # show old balance in card
                        info_canvas = draw_info_screen(driver, "success", new_balance)
                        info_until  = now + 6

                    else:
                        print(f"[Payment] ✗ Insufficient balance. Has Rs.{driver['wallet']:.2f}, needs Rs.{ENTRY_FEE}")
                        send_cmd(arduino, "SCAN_FAIL")
                        send_cmd(arduino, "LED_RED")
                        info_canvas = draw_info_screen(driver, "fail")
                        info_until  = now + 5

            # Draw green QR box on camera feed
            if bbox is not None:
                pts = bbox[0].astype(int)
                for i in range(4):
                    cv2.line(frame, tuple(pts[i]), tuple(pts[(i + 1) % 4]), GREEN, 3)

        # ── Scanner window ──
        cv2.imshow(SCANNER_WIN, draw_scanning_ui(frame))

        # ── Info window ──
        if info_canvas is not None and time.time() < info_until:
            cv2.imshow(INFO_WIN, info_canvas)
        else:
            # Blank / idle info screen
            idle = np.zeros((500, 700, 3), dtype=np.uint8)
            idle[:] = (25, 25, 35)
            cv2.putText(idle, "QR SCAN KARO",
                        (220, 240), cv2.FONT_HERSHEY_DUPLEX, 1.0, (80, 80, 100), 2)
            cv2.putText(idle, "Driver info yahan dikhega",
                        (185, 290), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (70, 70, 90), 1)
            cv2.imshow(INFO_WIN, idle)

        # 'Q' press → quit
        if cv2.waitKey(1) & 0xFF == ord('q'):
            print("\n[System] Q pressed — exiting...")
            break

    cap.release()
    cv2.destroyAllWindows()
    if arduino and arduino.is_open:
        arduino.close()
        print("[Arduino] Connection closed.")
    print("[System] Scanner band ho gaya.")


# ══════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════
if __name__ == "__main__":
    run_gate_scanner()