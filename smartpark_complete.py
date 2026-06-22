import cv2
import sqlite3
import serial
import time
from datetime import datetime
from pyzbar.pyzbar import decode
import os
os.environ["ZBAR_DEBUG"] = "0"
# =====================================================
# CONFIG
# =====================================================

DBPATH = "smart_parking.db"
TOTALSLOTS = 4
ENTRYCAMERAINDEX = 0
ARDUINOPORT = "COM9"
BAUDRATE = 9600
ENTRY_FEE = 20.0

arduino = None
last_qr_text = ""
last_qr_time = 0
last_arduino_line = ""
qr_cooldown = 3

# =====================================================
# DATABASE
# =====================================================

def get_db_connection():
    return sqlite3.connect(DBPATH)
def rebuild_sessions_table():

    conn = get_db_connection()
    cur = conn.cursor()

    try:

        cur.execute("DROP TABLE IF EXISTS sessions")

        cur.execute("""
            CREATE TABLE sessions (

                sessionid INTEGER PRIMARY KEY AUTOINCREMENT,

                driver_id TEXT,

                entrytime TEXT,

                exittime TEXT,

                fee REAL,

                status TEXT
            )
        """)

        print("Sessions table rebuilt successfully")

    except Exception as err:

        print("Rebuild error:", err)

    conn.commit()
    conn.close()

def init_database():

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS drivers (

            driver_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            vehicle_no TEXT UNIQUE NOT NULL,
            phone TEXT,
            wallet REAL DEFAULT 0,
            registered_on TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (

            sessionid INTEGER PRIMARY KEY AUTOINCREMENT,
            driver_id TEXT,
            entrytime TEXT,
            exittime TEXT,
            fee REAL,
            status TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS parkingslots (

            slotid INTEGER PRIMARY KEY,
            isoccupied INTEGER DEFAULT 0,
            driver_id TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS parkingrecords (

            id INTEGER PRIMARY KEY AUTOINCREMENT,
            driver_id TEXT,
            slotid INTEGER,
            entrytime TEXT,
            exittime TEXT,
            amountpaid REAL,
            status TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS scanlogs (

            id INTEGER PRIMARY KEY AUTOINCREMENT,
            qrtext TEXT,
            scantime TEXT,
            result TEXT,
            message TEXT
        )
    """)

    cur.execute("SELECT COUNT(*) FROM parkingslots")

    slot_count = cur.fetchone()[0]

    if slot_count < TOTALSLOTS:

        cur.execute("DELETE FROM parkingslots")

        for slot_num in range(1, TOTALSLOTS + 1):

            cur.execute("""
                INSERT INTO parkingslots
                (slotid, isoccupied, driver_id)

                VALUES (?, 0, NULL)
            """, (slot_num,))

    conn.commit()
    conn.close()

    print("Database initialized successfully.")

# =====================================================
# ARDUINO
# =====================================================
def reset_all_slots():

    conn = get_db_connection()
    cur = conn.cursor()

    # sab slots free
    cur.execute("""
        UPDATE parkingslots
        SET isoccupied = 0,
            driver_id = NULL
    """)

    # active sessions close
    cur.execute("""
        UPDATE sessions
        SET status = 'COMPLETED'
        WHERE status = 'ACTIVE'
    """)

    # parked records complete
    cur.execute("""
        UPDATE parkingrecords
        SET status = 'COMPLETED'
        WHERE status = 'PARKED'
    """)

    conn.commit()
    conn.close()

    print("All slots reset successfully")

def connect_arduino():

    global arduino

    try:

        arduino = serial.Serial(ARDUINOPORT, BAUDRATE, timeout=1)

        time.sleep(2)

        print("Arduino connected on", ARDUINOPORT)

    except Exception as err:

        print("Arduino connection failed:", err)

        arduino = None


def send_to_arduino(command):

    global arduino

    if arduino is not None:

        try:

            arduino.write((command + "\n").encode())

            print("Sent to Arduino:", command)

        except Exception as err:

            print("Arduino send failed:", err)

# =====================================================
# LOGGING
# =====================================================

def log_scan(qrtext, result, message):

    try:

        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO scanlogs
            (qrtext, scantime, result, message)

            VALUES (?, ?, ?, ?)
        """, (

            qrtext,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            result,
            message
        ))

        conn.commit()
        conn.close()

    except Exception as err:

        print("Log scan error:", err)

# =====================================================
# DRIVER FUNCTIONS
# =====================================================

def find_driver_by_qr(qr_text):

    qr_text = qr_text.strip()

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT driver_id, name, vehicle_no, phone, wallet
        FROM drivers
        WHERE driver_id = ?
    """, (qr_text,))

    row = cur.fetchone()

    conn.close()

    if row:

        print("\nDriver Found:")
        print("Name:", row[1])
        print("Vehicle:", row[2])
        print("Wallet:", row[4])

        return row

    print("No driver found in database")

    return None


def get_active_session(driver_id):

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT sessionid
        FROM sessions
        WHERE driver_id = ?
        AND status = 'ACTIVE'
        ORDER BY sessionid DESC
        LIMIT 1
    """, (driver_id,))

    row = cur.fetchone()

    conn.close()

    return row


def get_free_slot():

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT slotid
        FROM parkingslots
        WHERE isoccupied = 0
        ORDER BY slotid ASC
        LIMIT 1
    """)

    row = cur.fetchone()

    conn.close()

    return row

# =====================================================
# SLOT UPDATE
# =====================================================

def update_slots_to_arduino():

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM parkingslots")

    total_slots = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(*)
        FROM parkingslots
        WHERE isoccupied = 0
    """)

    available_slots = cur.fetchone()[0]

    conn.close()

    send_to_arduino("TOTAL:" + str(total_slots))

    send_to_arduino("AVAILABLE:" + str(available_slots))

# =====================================================
# ENTRY
# =====================================================

def start_entry(driver_row, qr_text):

    driver_id = driver_row[0]
    driver_name = driver_row[1]

    wallet_balance = round(float(driver_row[4]), 2)

    active_session = get_active_session(driver_id)

    if active_session is not None:

        send_to_arduino("DENIED")

        print("Entry denied: already inside")

        log_scan(
            qr_text,
            "DENIED",
            "Driver already has active session"
        )

        return

    free_slot_row = get_free_slot()

    if free_slot_row is None:

        send_to_arduino("DENIED")

        print("Parking Full")

        return

    if wallet_balance < ENTRY_FEE:

        send_to_arduino("DENIED")

        print("Low wallet balance")

        return

    slot_id = free_slot_row[0]

    now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db_connection()
    cur = conn.cursor()

    try:

        cur.execute("""
            UPDATE drivers
            SET wallet = wallet - ?
            WHERE driver_id = ?
        """, (
            ENTRY_FEE,
            driver_id
        ))

        cur.execute("""
            INSERT INTO sessions
            (driver_id, entrytime, exittime, fee, status)

            VALUES (?, ?, NULL, ?, 'ACTIVE')
        """, (

            driver_id,
            now_text,
            ENTRY_FEE
        ))

        cur.execute("""
            INSERT INTO parkingrecords
            (driver_id, slotid, entrytime, exittime, amountpaid, status)

            VALUES (?, ?, ?, NULL, ?, 'PARKED')
        """, (

            driver_id,
            slot_id,
            now_text,
            ENTRY_FEE
        ))

        cur.execute("""
            UPDATE parkingslots
            SET isoccupied = 1,
                driver_id = ?

            WHERE slotid = ?
        """, (

            driver_id,
            slot_id
        ))

        conn.commit()
        conn.close()

    except Exception as err:

        conn.rollback()
        conn.close()

        print("DB Error:", err)

        send_to_arduino("DENIED")

        return

    send_to_arduino(f"SLOT:{slot_id}:1")

    update_slots_to_arduino()

    send_to_arduino(f"ACCESS_GRANTED:{ENTRY_FEE}")

    print(f"""
ENTRY SUCCESS
Driver : {driver_name}
Slot   : {slot_id}
Fee    : Rs.{ENTRY_FEE}
Balance: Rs.{wallet_balance - ENTRY_FEE}
""")

# =====================================================
# EXIT
# =====================================================

def process_exit(driver_row, qr_text):

    driver_id = driver_row[0]
    driver_name = driver_row[1]

    now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT sessionid
        FROM sessions
        WHERE driver_id = ?
        AND status = 'ACTIVE'
        ORDER BY sessionid DESC
        LIMIT 1
    """, (driver_id,))

    session_row = cur.fetchone()

    if session_row is None:

        conn.close()

        send_to_arduino("DENIED")

        print("No active session")

        return

    cur.execute("""
        SELECT slotid
        FROM parkingrecords
        WHERE driver_id = ?
        AND status = 'PARKED'
        ORDER BY id DESC
        LIMIT 1
    """, (driver_id,))

    parking_row = cur.fetchone()

    try:

        cur.execute("""
            UPDATE sessions
            SET exittime = ?,
                status = 'COMPLETED'

            WHERE sessionid = ?
        """, (

            now_text,
            session_row[0]
        ))

        slot_id = None

        if parking_row is not None:

            slot_id = parking_row[0]

            cur.execute("""
                UPDATE parkingrecords
                SET exittime = ?,
                    status = 'COMPLETED'

                WHERE driver_id = ?
                AND slotid = ?
                AND status = 'PARKED'
            """, (

                now_text,
                driver_id,
                slot_id
            ))

            cur.execute("""
                UPDATE parkingslots
                SET isoccupied = 0,
                    driver_id = NULL

                WHERE slotid = ?
            """, (slot_id,))

        conn.commit()
        conn.close()

    except Exception as err:

        conn.rollback()
        conn.close()

        print("Exit DB Error:", err)

        send_to_arduino("DENIED")

        return

    if slot_id is not None:

        send_to_arduino(f"SLOT:{slot_id}:0")

    update_slots_to_arduino()

    send_to_arduino("EXIT_OK")

    print(f"Exit SUCCESS: {driver_name}")

# =====================================================
# PROCESS QR
# =====================================================

def process_qr_scan(qr_text):

    global last_qr_text
    global last_qr_time

    now_val = time.time()

    cleaned_qr = qr_text.strip()

    if cleaned_qr == "":
        return

    if (
        cleaned_qr == last_qr_text and
        (now_val - last_qr_time) < qr_cooldown
    ):
        return

    last_qr_text = cleaned_qr
    last_qr_time = now_val

    print("\n=============================")
    print("Scanned QR:", cleaned_qr)
    print("=============================")

    driver_row = find_driver_by_qr(cleaned_qr)

    if driver_row is None:

        send_to_arduino("DENIED")

        print("Vehicle not registered")

        return

    active_session = get_active_session(driver_row[0])

    if active_session is None:

        print("Action: ENTRY")

        start_entry(driver_row, cleaned_qr)

    else:

        print("Action: EXIT")

        process_exit(driver_row, cleaned_qr)

# =====================================================
# ARDUINO MESSAGES
# =====================================================

def handle_arduino_messages():

    global last_arduino_line

    if arduino is None:
        return

    try:

        while arduino.in_waiting:

            raw_line = arduino.readline().decode(
                errors="ignore"
            ).strip()

            if raw_line == "":
                continue

            if raw_line != last_arduino_line:

                print("Arduino:", raw_line)

                last_arduino_line = raw_line

    except Exception as err:

        print("Arduino read error:", err)

# =====================================================
# LIST DRIVERS
# =====================================================

def list_all_drivers():

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT driver_id, name, vehicle_no, wallet
        FROM drivers
    """)

    rows = cur.fetchall()

    print("\n========= DRIVERS IN DATABASE =========")

    for row in rows:

        print(row)

    print("======================================")

    conn.close()

# =====================================================
# QR SCANNER
# =====================================================

def start_qr_scanner():

    cap = cv2.VideoCapture(ENTRYCAMERAINDEX)

    if not cap.isOpened():

        print("Camera not opening")

        return

    # CAMERA SETTINGS
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    print("Scanner started. Press Q to quit.")

    while True:

        ret_val, frame = cap.read()

        if not ret_val:
            continue

        # SMALLER FRAME = FAST SCAN
        frame = cv2.resize(frame, (640, 480))

        try:

            decoded_objects = decode(frame)

        except Exception as err:

            print("Decode Error:", err)

            decoded_objects = []

        for obj in decoded_objects:

            try:

                qr_text = obj.data.decode("utf-8")

                process_qr_scan(qr_text)

                points = obj.polygon

                if len(points) >= 4:

                    for idx in range(len(points)):

                        pt1 = points[idx]
                        pt2 = points[(idx + 1) % len(points)]

                        cv2.line(
                            frame,
                            (pt1.x, pt1.y),
                            (pt2.x, pt2.y),
                            (0, 255, 0),
                            2
                        )

                rect_val = obj.rect

                cv2.putText(
                    frame,
                    qr_text,
                    (rect_val.left, rect_val.top - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 255, 0),
                    2
                )

            except Exception as err:

                print("QR Process Error:", err)

        cv2.imshow("SmartPark QR Scanner", frame)

        handle_arduino_messages()

        key_val = cv2.waitKey(1) & 0xFF

        if key_val == ord("q"):
            break

    cap.release()

    cv2.destroyAllWindows()
if __name__ == "__main__":

    init_database()


    reset_all_slots()

    connect_arduino()

    update_slots_to_arduino()

    list_all_drivers()

    start_qr_scanner()