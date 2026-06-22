#include <Servo.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

LiquidCrystal_I2C lcd(0x27, 16, 2);
Servo gateServo;

// =====================================================
// PINS
// =====================================================

const int IR_ENTRY  = 2;
const int IR_EXIT   = 3;

const int RED_LED   = 4;
const int GREEN_LED = 5;

const int SERVO_PIN = 6;

const int SLOT_SENSORS[4] = {7, 8, 9, 10};

const int TOTAL_SLOTS = 4;

// =====================================================
// DISPLAY VARIABLES
// =====================================================

int TOTAL_DISPLAY     = 4;
int AVAILABLE_DISPLAY = 4;

// =====================================================
// VARIABLES
// =====================================================

bool gateOpen = false;

unsigned long lastEntryTrigger = 0;
unsigned long lastExitTrigger  = 0;
unsigned long gateOpenedAt     = 0;
unsigned long lastSensorSend   = 0;

const unsigned long IR_DEBOUNCE_MS  = 3000;
const unsigned long GATE_TIMEOUT_MS = 5000;
const unsigned long SENSOR_SEND_MS  = 2000;

// =====================================================
// LCD HELPERS
// =====================================================

void clearRow(int row) {

  lcd.setCursor(0, row);
  lcd.print("                ");

  lcd.setCursor(0, row);
}

void lcdRow0(const char* msg) {

  clearRow(0);

  lcd.print(msg);
}

void lcdShowSlots() {

  clearRow(1);

  lcd.print("Avl:");
  lcd.print(AVAILABLE_DISPLAY);

  lcd.print("/");

  lcd.print(TOTAL_DISPLAY);
}

void lcdIdle() {

  lcdRow0("SmartPark AI");

  lcdShowSlots();
}

// =====================================================
// LED UPDATE
// =====================================================

void updateParkingLED() {

  if (AVAILABLE_DISPLAY <= 0) {

    digitalWrite(RED_LED, HIGH);
  }
  else {

    digitalWrite(RED_LED, LOW);
  }
}

// =====================================================
// GATE CONTROL
// =====================================================

void openGate() {

  digitalWrite(GREEN_LED, HIGH);
  digitalWrite(RED_LED, LOW);

  gateServo.write(90);
  delay(1000);

  gateServo.write(90);

  Serial.println("SERVO_OPEN");

  gateOpen = true;

  gateOpenedAt = millis();
}

void closeGate() {

  gateServo.write(0);

  delay(1000);

  gateServo.write(0);
  Serial.println("SERVO_CLOSE");

  gateOpen = false;

  digitalWrite(GREEN_LED, LOW);

  updateParkingLED();
}
// =====================================================
// DENY SCREEN
// =====================================================

void showDeny() {

  lcd.clear();

  lcd.setCursor(0, 0);
  lcd.print("Access Denied");

  lcd.setCursor(0, 1);
  lcd.print("Invalid QR");

  digitalWrite(RED_LED, HIGH);

  delay(1500);

  digitalWrite(RED_LED, LOW);

  lcdIdle();
}

// =====================================================
// SENSOR STATUS
// =====================================================

void sendSlotStatus() {

  int occupied = 0;

  Serial.print("SENSORS:");

  for (int i = 0; i < TOTAL_SLOTS; i++) {

    int val = (digitalRead(SLOT_SENSORS[i]) == LOW) ? 1 : 0;

    occupied += val;

    Serial.print(val);

    if (i < TOTAL_SLOTS - 1) {

      Serial.print(",");
    }
  }

  Serial.println();
}

// =====================================================
// SERIAL COMMANDS
// =====================================================

void handleSerialCommand(String cmd) {

  cmd.trim();

  Serial.print("Received: ");
  Serial.println(cmd);

  // =====================================================
  // ACCESS GRANTED
  // =====================================================
  if (cmd.startsWith("ACCESS_GRANTED")) {

  lcd.clear();

  lcd.setCursor(0, 0);
  lcd.print("Payment Done");

  lcd.setCursor(0, 1);

  int idx = cmd.indexOf(':');

  if (idx != -1) {

    String amount = cmd.substring(idx + 1);

    lcd.print("Rs ");
    lcd.print(amount);
    lcd.print(" Deduct");
  }
  else {

    lcd.print("Gate Opening");
  }

  // OPEN GATE
  openGate();

  Serial.println("ENTRY_GATE_OPENED");

  // MESSAGE SCREEN HOLD
  delay(3000);

  // CLOSE GATE
  closeGate();

  // SHOW UPDATED SLOTS
  lcdIdle();

  Serial.println("GATE_CLOSED");
  }


  // =====================================================
  // EXIT OK
  // =====================================================

  else if (cmd == "EXIT_OK") {

  lcd.clear();

  lcd.setCursor(0, 0);
  lcd.print("Exit Approved");

  lcd.setCursor(0, 1);
  lcd.print("Gate Opening");

  openGate();

  Serial.println("EXIT_GATE_OPENED");

  delay(3000);

  closeGate();

  lcdIdle();

  Serial.println("GATE_CLOSED");
  }

  // =====================================================
  // DENIED
  // =====================================================

  else if (cmd == "DENIED") {

    showDeny();

    Serial.println("ACCESS_DENIED");
  }

  // =====================================================
  // TOTAL UPDATE
  // =====================================================

  else if (cmd.startsWith("TOTAL:")) {

    TOTAL_DISPLAY = cmd.substring(6).toInt();

    if (!gateOpen) {
      lcdShowSlots();
    }
    Serial.println("TOTAL_UPDATED");
  }

  // =====================================================
  // AVAILABLE UPDATE
  // =====================================================

  else if (cmd.startsWith("AVAILABLE:")) {

  AVAILABLE_DISPLAY = cmd.substring(10).toInt();

  if (!gateOpen) {
    lcdShowSlots();
  }

  updateParkingLED();

  Serial.println("AVAILABLE_UPDATED");
  }

  // =====================================================
  // SLOT STATUS
  // =====================================================

  else if (cmd.startsWith("SLOT:")) {

    Serial.println("SLOT_STATUS_UPDATED");
  }

  // =====================================================
  // MANUAL ENTRY OPEN
  // =====================================================

  else if (cmd == "OPEN_ENTRY") {

    lcdRow0("Entry Open");

    lcdShowSlots();

    openGate();

    Serial.println("ENTRY_GATE_OPENED");
  }

  // =====================================================
  // MANUAL EXIT OPEN
  // =====================================================

  else if (cmd == "OPEN_EXIT") {

    lcdRow0("Exit Open");

    lcdShowSlots();

    openGate();

    Serial.println("EXIT_GATE_OPENED");
  }

  // =====================================================
  // CLOSE GATE
  // =====================================================

  else if (cmd == "CLOSE_GATE") {

    closeGate();

    lcdRow0("Gate Closed");

    lcdShowSlots();

    Serial.println("GATE_CLOSED");
  }

  // =====================================================
  // GET SENSOR STATUS
  // =====================================================

  else if (cmd == "GET_SENSORS") {

    sendSlotStatus();
  }
}

// =====================================================
// SETUP
// =====================================================

void setup() {

  Serial.begin(9600);

  lcd.init();
  lcd.backlight();

  pinMode(IR_ENTRY, INPUT);
  pinMode(IR_EXIT, INPUT);

  pinMode(RED_LED, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);

  for (int i = 0; i < TOTAL_SLOTS; i++) {

    pinMode(SLOT_SENSORS[i], INPUT_PULLUP);
  }

  digitalWrite(RED_LED, LOW);
  digitalWrite(GREEN_LED, LOW);

  // =====================================================
  // SERVO INIT
  // =====================================================

    // =====================================================
  // SERVO INIT
  // =====================================================

  gateServo.attach(SERVO_PIN);

  delay(500);

  gateServo.write(0);

  delay(1000);

  lcd.clear();

  lcd.setCursor(0, 0);
  lcd.print("SmartPark AI");

  lcd.setCursor(0, 1);
  lcd.print("System Ready");

  delay(1500);

  lcdIdle();

  Serial.println("ARDUINO_READY");

  // sendSlotStatus();
}

// =====================================================
// LOOP
// =====================================================

void loop() {

  unsigned long now = millis();

  // =====================================================
  // SERIAL
  // =====================================================

  if (Serial.available()) {

    String cmd = Serial.readStringUntil('\n');

    handleSerialCommand(cmd);
  }

  // =====================================================
  // AUTO CLOSE
  // =====================================================

  // if (gateOpen && (now - gateOpenedAt > GATE_TIMEOUT_MS)) {

  //   closeGate();

  //   lcdIdle();

  //   Serial.println("GATE_AUTO_CLOSED");
  // }

  // =====================================================
  // ENTRY SENSOR
  // =====================================================

  if (digitalRead(IR_ENTRY) == LOW &&
      (now - lastEntryTrigger > IR_DEBOUNCE_MS)) {

    lastEntryTrigger = now;

    Serial.println("IR_ENTRY");
  }

  // =====================================================
  // EXIT SENSOR
  // =====================================================

  if (digitalRead(IR_EXIT) == LOW &&
      (now - lastExitTrigger > IR_DEBOUNCE_MS)) {

    lastExitTrigger = now;

    Serial.println("IR_EXIT");
  }

  // =====================================================
  // SENSOR UPDATE
  // =====================================================

  // if (now - lastSensorSend > SENSOR_SEND_MS) {

  //   lastSensorSend = now;

  //   sendSlotStatus();
  // }
}