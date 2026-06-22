import sqlite3
import os

DB_NAME = "smartpark.db"

def create_database():
    """DB aur tables banao"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Drivers table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS drivers (
            driver_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            car_number TEXT NOT NULL,
            wallet_balance REAL DEFAULT 0.0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Parking slots table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS parking_slots (
            slot_id INTEGER PRIMARY KEY,
            is_occupied INTEGER DEFAULT 0,
            occupied_by TEXT,
            FOREIGN KEY (occupied_by) REFERENCES drivers(driver_id)
        )
    """)

    # 4 slots initialize karo agar exist nahi karte
    for i in range(1, 5):
        cursor.execute("""
            INSERT OR IGNORE INTO parking_slots (slot_id, is_occupied, occupied_by)
            VALUES (?, 0, NULL)
        """, (i,))

    # Parking records table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS parking_records (
            record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            driver_id TEXT NOT NULL,
            slot_id INTEGER,
            entry_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            exit_time TIMESTAMP,
            fee_paid REAL DEFAULT 0.0,
            FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
        )
    """)

    # Scan logs table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS scan_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            driver_id TEXT,
            scan_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            result TEXT,
            reason TEXT
        )
    """)

    conn.commit()
    conn.close()
    print("✅ Database aur tables successfully ban gayi!")


def add_driver(driver_id, name, car_number, wallet_balance=100.0):
    """Naya driver add karo"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO drivers (driver_id, name, car_number, wallet_balance)
            VALUES (?, ?, ?, ?)
        """, (driver_id, name, car_number, wallet_balance))
        conn.commit()
        print(f"✅ Driver added: {driver_id} | {name} | {car_number} | ₹{wallet_balance}")
    except sqlite3.IntegrityError:
        print(f"⚠️  Driver ID '{driver_id}' already exists!")
    finally:
        conn.close()


def view_all_drivers():
    """Saare drivers dekho"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT driver_id, name, car_number, wallet_balance FROM drivers")
    drivers = cursor.fetchall()
    conn.close()

    if not drivers:
        print("⚠️  Koi driver registered nahi hai abhi.")
        return

    print("\n" + "="*60)
    print(f"{'ID':<10} {'Name':<20} {'Car No':<15} {'Wallet'}")
    print("="*60)
    for d in drivers:
        print(f"{d[0]:<10} {d[1]:<20} {d[2]:<15} ₹{d[3]}")
    print("="*60 + "\n")


def add_wallet_balance(driver_id, amount):
    """Driver ki wallet mein balance add karo"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE drivers SET wallet_balance = wallet_balance + ?
        WHERE driver_id = ?
    """, (amount, driver_id))
    if cursor.rowcount == 0:
        print(f"❌ Driver '{driver_id}' nahi mila!")
    else:
        conn.commit()
        cursor.execute("SELECT wallet_balance FROM drivers WHERE driver_id = ?", (driver_id,))
        new_bal = cursor.fetchone()[0]
        print(f"✅ ₹{amount} add kiye | {driver_id} ka naya balance: ₹{new_bal}")
    conn.close()


def delete_driver(driver_id):
    """Driver remove karo"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM drivers WHERE driver_id = ?", (driver_id,))
    if cursor.rowcount == 0:
        print(f"❌ Driver '{driver_id}' nahi mila!")
    else:
        conn.commit()
        print(f"✅ Driver '{driver_id}' delete ho gaya.")
    conn.close()


def view_parking_status():
    """Slots ka status dekho"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT ps.slot_id, ps.is_occupied, d.name, d.car_number
        FROM parking_slots ps
        LEFT JOIN drivers d ON ps.occupied_by = d.driver_id
    """)
    slots = cursor.fetchall()
    conn.close()

    print("\n" + "="*50)
    print("🅿️  PARKING SLOTS STATUS")
    print("="*50)
    for s in slots:
        status = "🔴 OCCUPIED" if s[1] else "🟢 FREE"
        driver_info = f"→ {s[2]} ({s[3]})" if s[2] else ""
        print(f"Slot {s[0]}: {status} {driver_info}")
    print("="*50 + "\n")


def view_scan_logs(limit=10):
    """Last N scan logs dekho"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT driver_id, scan_time, result, reason
        FROM scan_logs ORDER BY scan_time DESC LIMIT ?
    """, (limit,))
    logs = cursor.fetchall()
    conn.close()

    print(f"\n📋 Last {limit} Scan Logs:")
    print("="*70)
    for l in logs:
        print(f"{l[1]} | {l[0]} | {l[2]} | {l[3]}")
    print("="*70 + "\n")


# ─── INTERACTIVE MENU ─────────────────────────────────────────
def menu():
    create_database()  # pehle DB ensure karo

    while True:
        print("\n🚗 SmartPark — DB Manager")
        print("1. Driver add karo")
        print("2. Saare drivers dekho")
        print("3. Wallet balance add karo")
        print("4. Driver delete karo")
        print("5. Parking slots status")
        print("6. Scan logs dekho")
        print("0. Exit")

        choice = input("\nOption chuno: ").strip()

        if choice == "1":
            did = input("Driver ID (e.g. DRV001): ").strip()
            name = input("Driver ka naam: ").strip()
            car = input("Car number (e.g. PB10AB1234): ").strip()
            bal = float(input("Wallet balance (default 100): ") or 100)
            add_driver(did, name, car, bal)

        elif choice == "2":
            view_all_drivers()

        elif choice == "3":
            did = input("Driver ID: ").strip()
            amt = float(input("Kitne rupye add karne hain: "))
            add_wallet_balance(did, amt)

        elif choice == "4":
            did = input("Driver ID: ").strip()
            confirm = input(f"Sure ho? '{did}' delete hoga (y/n): ")
            if confirm.lower() == 'y':
                delete_driver(did)

        elif choice == "5":
            view_parking_status()

        elif choice == "6":
            n = int(input("Kitne logs dekhne hain (default 10): ") or 10)
            view_scan_logs(n)

        elif choice == "0":
            print("Bye! 👋")
            break
        else:
            print("❌ Galat option, dobara try karo.")


if __name__ == "__main__":
    menu()