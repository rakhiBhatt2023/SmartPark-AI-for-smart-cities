import sqlite3

conn = sqlite3.connect("smart_parking.db")
cur = conn.cursor()

# TABLE CREATE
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

drivers = [

(
"0a3388c5-9ff2-4ea0-8dbe-12c5dc6ed08b",
"Mack",
"PB10GS9876",
"9078563423",
280
),

(
"3062717b-96c1-4f3f-a3bf-6843c0de204a",
"John",
"PB12GF3454",
"9876564534",
480
),

(
"136ff9a2-2402-46fd-83bd-ae0f7f83cc90",
"MaaX",
"PB13GF2354",
"7867564323",
820
),

(
"603cb23d-491c-4a63-8072-3bf20f89bebf",
"KIM",
"PB16HG6789",
"6754636787",
680
)

]

for d in drivers:

    # CHECK ALREADY EXISTS OR NOT
    cur.execute(
        "SELECT * FROM drivers WHERE driver_id=?",
        (d[0],)
    )

    existing = cur.fetchone()

    if existing is None:

        cur.execute("""
        INSERT INTO drivers (
            driver_id,
            name,
            vehicle_no,
            phone,
            wallet,
            registered_on
        )
        VALUES (?, ?, ?, ?, ?, datetime('now'))
        """, d)

        print("Added:", d[1])

    else:
        print("Already exists:", d[1])

conn.commit()

print("\n===== ALL DRIVERS =====")

cur.execute("SELECT driver_id,name,vehicle_no,wallet FROM drivers")

for row in cur.fetchall():
    print(row)

conn.close()