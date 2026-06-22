import serial
import time
import threading

# ─────────────────────────────────────────────
#  Configuration
# ─────────────────────────────────────────────
SERIAL_PORT   = "COM9"
BAUD_RATE     = 9600
GATE_OPEN_SEC = 5
TOTAL_SLOTS   = 4
DEBOUNCE_SEC  = 8


# ─────────────────────────────────────────────
#  Thread-safe shared state
# ─────────────────────────────────────────────
class SharedState:
    def __init__(self):
        self._lock           = threading.Lock()
        self.available_slots = TOTAL_SLOTS
        self.gate_is_open    = False

    def set(self, **kwargs):
        with self._lock:
            for k, v in kwargs.items():
                setattr(self, k, v)

    def get(self, key):
        with self._lock:
            return getattr(self, key, None)


state = SharedState()


# ─────────────────────────────────────────────
#  Arduino serial wrapper
# ─────────────────────────────────────────────
class ArduinoSerial:
    def __init__(self, port, baud):
        try:
            self.ser = serial.Serial(port, baud, timeout=1)
            time.sleep(2)
            print(f"[Arduino] Connected on {port}")
        except Exception as e:
            print(f"[Arduino] SIMULATION mode — Reason: {e}")
            self.ser = None

    def send(self, cmd):
        if self.ser:
            self.ser.write((cmd + "\n").encode())
        print(f"[Arduino] <- {cmd}")

    def readline(self):
        if self.ser:
            return self.ser.readline().decode("utf-8", errors="ignore").strip()
        return ""

    def close(self):
        if self.ser:
            self.ser.close()


# ─────────────────────────────────────────────
#  Core parking logic
# ─────────────────────────────────────────────
class ParkingModule:
    def __init__(self, arduino: ArduinoSerial):
        self.arduino          = arduino
        self.gate_busy        = False
        self.last_entry_time  = 0
        self.last_exit_time   = 0        # ← exit debounce timer

    # ── gate control ─────────────────────────────────────────────────────────
    def _gate_worker(self):
        self.gate_busy = True
        state.set(gate_is_open=True)

        self.arduino.send("GATE_OPEN")
        time.sleep(GATE_OPEN_SEC)
        self.arduino.send("GATE_CLOSE")

        state.set(gate_is_open=False)
        self.gate_busy = False

    def open_gate(self):
        threading.Thread(target=self._gate_worker, daemon=True).start()

    # ── LED + LCD helpers ────────────────────────────────────────────────────
    def _update_leds(self, available: int):
        if available == 0:
            self.arduino.send("RED_ON")
        else:
            self.arduino.send("RED_OFF")

    def _update_lcd(self, available: int):
        if available == 0:
            self.arduino.send("LCD_FULL")
        else:
            self.arduino.send("LCD_CLOSE")

    # ── entry handler ────────────────────────────────────────────────────────
    def _handle_entry(self):
        now = time.time()
        if now - self.last_entry_time < DEBOUNCE_SEC:
            print("[DEBOUNCE] Ignored duplicate IR_ENTRY")
            return
        self.last_entry_time = now

        print("\n[CAR] ENTRY detected!")
        available = state.get("available_slots")
        print(f"[SLOTS] Total: {TOTAL_SLOTS} | Available: {available}")

        if self.gate_busy:
            print("[WARN] Gate already open, ignoring entry...")
            return

        if available > 0:
            new_slots = available - 1
            state.set(available_slots=new_slots)
            self.arduino.send(f"SLOTS:{new_slots}")
            print(f"[OK] Slot allotted! Remaining: {new_slots}/{TOTAL_SLOTS}")
            self._update_leds(new_slots)
            self.open_gate()
        else:
            print("[FULL] Parking full! Gate will not open.")
            self.arduino.send("SLOT_FULL")
            self._update_leds(0)
            self._update_lcd(0)

    # ── exit handler ─────────────────────────────────────────────────────────
    def _handle_exit(self):
        # Exit debounce
        now = time.time()
        if now - self.last_exit_time < DEBOUNCE_SEC:
            print("[DEBOUNCE] Ignored duplicate IR_EXIT")
            return
        self.last_exit_time = now

        if self.gate_busy:
            print("[WARN] Gate busy, ignoring spurious EXIT signal...")
            return

        print("\n[CAR] EXIT detected!")
        available = state.get("available_slots")

        if available >= TOTAL_SLOTS:
            print("[WARN] EXIT ignored — slots already at maximum.")
            return

        new_slots = available + 1
        state.set(available_slots=new_slots)
        self.arduino.send(f"SLOTS:{new_slots}")
        print(f"[SLOTS] Slot free! Available: {new_slots}/{TOTAL_SLOTS}")
        self._update_leds(new_slots)
        self._update_lcd(new_slots)

    # ── main loop ────────────────────────────────────────────────────────────
    def run(self):
        self.arduino.send(f"SLOTS:{TOTAL_SLOTS}")
        self._update_leds(TOTAL_SLOTS)

        while True:
            line = self.arduino.readline()
            if not line:
                continue

            if line == "IR_ENTRY":
                self._handle_entry()
            elif line == "IR_EXIT":
                self._handle_exit()
            else:
                print(f"[UNKNOWN] {line}")


# ─────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────
def run_smartpark():
    arduino = ArduinoSerial(SERIAL_PORT, BAUD_RATE)
    parking = ParkingModule(arduino)

    print("\n[START] SmartPark AI — System Started")
    print(f"[INFO]  Total Slots : {TOTAL_SLOTS}")
    print(f"[INFO]  Gate Open   : {GATE_OPEN_SEC}s")
    print(f"[INFO]  Debounce    : {DEBOUNCE_SEC}s")
    print("[INFO]  Waiting for vehicle...\n")

    try:
        parking.run()
    except KeyboardInterrupt:
        print("\n[STOP] System stopped by user.")
    finally:
        arduino.close()


if __name__ == "__main__":
    run_smartpark()