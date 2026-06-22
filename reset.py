import sqlite3

conn = sqlite3.connect("smart_parking.db")
c = conn.cursor()

# Reset parking records
c.execute("""
    UPDATE parkingrecords
    SET status='COMPLETED',
        exittime=datetime('now')
    WHERE status='PARKED'
""")

# Free all slots
c.execute("""
    UPDATE parkingslots
    SET isoccupied=0,
        driver_id=NULL
""")

# Close active sessions
c.execute("""
    UPDATE sessions
    SET status='COMPLETED',
        exit_time=datetime('now')
    WHERE status='ACTIVE'
""")

conn.commit()
conn.close()

print("✅ Reset complete!")