import cv2
import qrcode
import serial
import uuid
import sqlite3
import time
import os
import math
from datetime import datetime, timedelta

# Initialize Database
def init_db():
    conn = sqlite3.connect('smart_parking.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS drivers (
            driver_id TEXT PRIMARY KEY,
            name TEXT,
            car_number TEXT,
            car_model TEXT,
            contact TEXT,
            wallet_balance REAL
        )
    ''')
    conn.commit()
    conn.close()

# Driver Registration & QR Generation
def register_driver():
    print("\n--- Driver Registration ---")
    name = input("Enter Driver Name: ")
    car_number = input("Enter Car Number: ")
    car_model = input("Enter Car Model: ")
    contact = input("Enter Contact Number: ")
    
    # Generate unique driver ID
    driver_id = str(uuid.uuid4())
    initial_balance = 100.0  # Default wallet balance
    
    # Store in database
    conn = sqlite3.connect('smart_parking.db')
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO drivers (driver_id, name, car_number, car_model, contact, wallet_balance)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (driver_id, name, car_number, car_model, contact, initial_balance))
    conn.commit()
    conn.close()
    
    # Generate QR Code
    qr_data = f"{driver_id}|{car_number}|{name}|{contact}"
    qr = qrcode.make(qr_data)

    qr_filename = f"QR_{car_number}.png"
    qr.save(qr_filename)
    
    print(f"\n✅ Registration Successful!")
    print(f"🆔 Driver ID: {driver_id}")
    print(f"📷 QR Code saved as: {qr_filename}")

# Setup Arduino Serial Communication
def setup_serial():
    try:
        # Change 'COM3' to the correct port for your Arduino on Windows
        # E.g., COM3, COM4, etc. Using COM3 as default placeholder
        arduino = serial.Serial('COM3', 9600, timeout=1)
        time.sleep(2) # Wait for connection to initialize
        return arduino
    except Exception as e:
        print(f"⚠️ Arduino connection failed (ensure correct COM port and it is plugged in): {e}")
        return None

# Entry Scanning System
def start_scanner():
    print("\n--- Starting Entry Scanner ---")
    print("Press 'q' to quit scanner.")
    
    arduino = setup_serial()
    
    cap = cv2.VideoCapture(0)
    detector = cv2.QRCodeDetector()
    
    scanned_ids = set() # Prevent multiple scans of the same QR in a single session
    
    while True:
        ret, frame = cap.read()
        if not ret:
            print("Failed to grab frame")
            break
            
        data, bbox, _ = detector.detectAndDecode(frame)
        
        if data:
            try:
                # Expecting format: driver_id|car_number|name|contact
                parts = data.split('|')
                if len(parts) == 4:
                    driver_id, car_number, name, contact = parts
                    
                    if driver_id not in scanned_ids:
                        # Verify driver from database
                        conn = sqlite3.connect('smart_parking.db')
                        cursor = conn.cursor()
                        cursor.execute("SELECT * FROM drivers WHERE driver_id=?", (driver_id,))
                        driver = cursor.fetchone()
                        conn.close()
                        
                        if driver:
                            print(f"\n✅ Driver Verified: {name} (Car: {car_number})")

                            # Get entry time from Arduino (format: 'ENTRY:<timestamp>')
                            entry_time = None
                            if arduino and arduino.in_waiting > 0:
                                try:
                                    arduino_line = arduino.readline().decode().strip()
                                    if arduino_line.startswith('ENTRY:'):
                                        entry_time = arduino_line.split(':')[1]
                                        print(f"📥 Received entry time: {entry_time}")
                                except:
                                    pass

                            # If no entry time from Arduino, use current time
                            if not entry_time:
                                entry_time = datetime.now().isoformat()
                                print(f"⏰ Using current time as entry time: {entry_time}")

                            # Send signal to Arduino
                            if arduino:
                                arduino.write(b'SCAN_OK')
                                print("📡 Sent 'SCAN_OK' to Arduino")
                            else:
                                print("⚠️ (Arduino not connected, skipping serial communication)")

                            # Store entry time for later payment processing
                            # In a real system, this would be stored in a sessions table
                            print(f"🔄 Entry recorded for driver {driver_id}")
                            print(f"   Entry time: {entry_time}")
                            print(f"   (Payment will be processed at exit)")

                            scanned_ids.add(driver_id)
                            # Pause briefly to prevent instant re-scans
                            time.sleep(2)
                        else:
                            print(f"\n❌ Unknown Driver ID: {driver_id}")
                            scanned_ids.add(driver_id)
                            time.sleep(2)
            except Exception as e:
                print(f"Error processing QR data: {e}")
                
        # Draw bounding box for visualization if detected
        if bbox is not None:
            for i in range(len(bbox)):
                pt1 = tuple(map(int, bbox[i][0]))
                pt2 = tuple(map(int, bbox[(i+1) % len(bbox)][0]))
                cv2.line(frame, pt1, pt2, color=(0, 255, 0), thickness=2)
                
        cv2.imshow("Smart Parking Scanner", frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
            
    cap.release()
    cv2.destroyAllWindows()
    if arduino:
        arduino.close()

# Exit Scanner - for payment processing
def start_exit_scanner():
    print("\n--- Starting Exit Scanner (Payment Processing) ---")
    print("Press 'q' to quit scanner.")

    arduino = setup_serial()

    cap = cv2.VideoCapture(0)
    detector = cv2.QRCodeDetector()

    scanned_ids = set()  # Prevent multiple scans of the same QR in a single session

    while True:
        ret, frame = cap.read()
        if not ret:
            print("Failed to grab frame")
            break

        data, bbox, _ = detector.detectAndDecode(frame)

        if data:
            try:
                # Expecting format: driver_id|car_number|name|contact
                parts = data.split('|')
                if len(parts) == 4:
                    driver_id, car_number, name, contact = parts

                    if driver_id not in scanned_ids:
                        print(f"\n🚗 Exit detected: {name} (Car: {car_number})")

                        # Get exit time from Arduino (format: 'EXIT:<timestamp>')
                        exit_time = None
                        if arduino and arduino.in_waiting > 0:
                            try:
                                arduino_line = arduino.readline().decode().strip()
                                if arduino_line.startswith('EXIT:'):
                                    exit_time = arduino_line.split(':')[1]
                                    print(f"📥 Received exit time: {exit_time}")
                            except:
                                pass

                        # If no exit time from Arduino, use current time
                        if not exit_time:
                            exit_time = datetime.now().isoformat()
                            print(f"⏰ Using current time as exit time: {exit_time}")

                        # For demo purposes, use a fixed entry time (1 hour ago)
                        # In real system, this would come from the sessions table
                        entry_time = (datetime.now() - timedelta(hours=1)).isoformat()
                        print(f"📋 Using entry time (1 hour ago): {entry_time}")

                        # Process payment
                        print(f"💳 Processing payment...")
                        result = process_payment(driver_id, entry_time, exit_time, arduino)

                        # Display result
                        print("\n" + "="*50)
                        print(f"  Driver: {name}")
                        print(f"  Car: {car_number}")
                        print(f"  Duration: {result['duration_hours']:.2f} hours")
                        print(f"  Fee: Rs.{result['fee']}")
                        print(f"  Status: {result['status']}")
                        if result['status'] == 'SUCCESS':
                            print(f"  New Balance: Rs.{result['new_balance']:.2f}")
                        else:
                            print(f"  Reason: {result['reason']}")
                        print("="*50 + "\n")

                        scanned_ids.add(driver_id)
                        time.sleep(3)
            except Exception as e:
                print(f"Error processing exit: {e}")

        # Draw bounding box for visualization if detected
        if bbox is not None:
            for i in range(len(bbox)):
                pt1 = tuple(map(int, bbox[i][0]))
                pt2 = tuple(map(int, bbox[(i+1) % len(bbox)][0]))
                cv2.line(frame, pt1, pt2, color=(0, 255, 0), thickness=2)

        cv2.imshow("Smart Parking Exit Scanner", frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    if arduino:
        arduino.close()

# Ramandeep's Module: Wallet Payment Functions
def get_wallet_balance(driver_id):
    """Fetch current wallet balance for a driver"""
    conn = sqlite3.connect('smart_parking.db')
    cursor = conn.cursor()
    cursor.execute("SELECT wallet_balance, name, car_number FROM drivers WHERE driver_id=?", (driver_id,))
    result = cursor.fetchone()
    conn.close()
    return result  # (balance, name, car_number) or None

def calculate_fee(entry_time_str, exit_time_str):
    """
    fee = max(20, ceil(duration_hours) * 20)
    Minimum fee is Rs.20 even for < 1 hour.
    """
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

def process_payment(driver_id, entry_time, exit_time, arduino=None):
    """
    Process payment at exit.
    Calculates fee, checks wallet balance, deducts if sufficient.
    Returns dict with payment result.
    """
    # Get driver info
    driver = get_wallet_balance(driver_id)
    if not driver:
        return {
            'driver_id': driver_id,
            'car_number': 'Unknown',
            'fee': 0,
            'status': 'FAILED',
            'new_balance': 0,
            'reason': 'Driver not found'
        }

    wallet_balance, driver_name, car_number = driver

    # Calculate fee
    fee, duration_hours = calculate_fee(entry_time, exit_time)

    # Check balance and process payment
    if wallet_balance >= fee:
        new_balance = wallet_balance - fee
        status = 'SUCCESS'
        reason = None

        # Update database
        conn = sqlite3.connect('smart_parking.db')
        cursor = conn.cursor()
        cursor.execute("UPDATE drivers SET wallet_balance=? WHERE driver_id=?", (new_balance, driver_id))
        conn.commit()
        conn.close()

        # Send to Arduino
        if arduino:
            arduino.write(b'PAY_OK')
            print("📡 Sent 'PAY_OK' to Arduino")
    else:
        new_balance = wallet_balance
        status = 'FAILED'
        reason = 'Low Balance'

        # Send to Arduino
        if arduino:
            arduino.write(b'PAY_FAIL')
            print("📡 Sent 'PAY_FAIL' to Arduino")

    return {
        'driver_id': driver_id,
        'car_number': car_number,
        'fee': fee,
        'status': status,
        'new_balance': new_balance,
        'reason': reason,
        'duration_hours': duration_hours
    }

# Main Menu
def main():
    init_db()
    while True:
        print("\n=== Smart Parking System ===")
        print("1. Register Driver & Generate QR")
        print("2. Start Entry Scanner")
        print("3. Start Exit Scanner (Payment)")
        print("4. Exit")

        choice = input("Enter choice: ")

        if choice == '1':
            register_driver()
        elif choice == '2':
            start_scanner()
        elif choice == '3':
            start_exit_scanner()
        elif choice == '4':
            print("Exiting...")
            break
        else:
            print("Invalid choice. Please try again.")

if __name__ == "__main__":
    main()
