/*
 * rfid_scanner.ino
 * Hardware: Arduino Uno + MFRC522 RFID Reader + 16x2 I2C LCD + Buzzer
 *
 * Two-Way USB Serial Text Packet Protocol (9600 baud):
 *   Arduino -> Python:
 *     <STATUS:READY>
 *     <CARD:A1B2C3D4>
 *   Python -> Arduino:
 *     <RESULT:Granted:Alice>
 *     <RESULT:Denied:Unknown card>
 *     <RESULT:Waiting:Tap Sup. Card>
 *     <INFO:Card Captured:ID A1B2C3D4>
 *
 * Required Libraries (Arduino IDE -> Library Manager):
 *   1. MFRC522 by GithubCommunity
 *   2. LiquidCrystal I2C by Frank de Brabander
 *
 * Wiring Connections (Arduino Uno):
 *   MFRC522 RFID Reader:
 *     - 3.3V -> 3.3V  (IMPORTANT: Do NOT connect to 5V)
 *     - RST  -> Pin 9
 *     - GND  -> GND
 *     - MISO -> Pin 12
 *     - MOSI -> Pin 11
 *     - SCK  -> Pin 13
 *     - SDA  -> Pin 10 (SS)
 *
 *   16x2 I2C LCD Display:
 *     - VCC  -> 5V
 *     - GND  -> GND
 *     - SDA  -> A4
 *     - SCL  -> A5
 *
 *   Buzzer:
 *     - (+)  -> Pin 8
 *     - (-)  -> GND
 */

#include <SPI.h>
#include <Wire.h>
#include <MFRC522.h>
#include <LiquidCrystal_I2C.h>
#include <string.h>

// ---------------- PIN & HARDWARE SETTINGS ----------------
const uint8_t SS_PIN     = 10;
const uint8_t RST_PIN    = 9;
const uint8_t BUZZER_PIN = 8;

// Most 16x2 I2C backpacks use 0x27; change to 0x3F if the LCD text does not appear
const uint8_t LCD_ADDR = 0x27;
const uint8_t LCD_COLS = 16;
const uint8_t LCD_ROWS = 2;

// Set to true for a passive buzzer (tone), or false for an active buzzer (DC HIGH/LOW)
const bool PASSIVE_BUZZER = true;

const unsigned long DEFAULT_HOLD_MS = 2500;
const unsigned long WAITING_HOLD_MS = 6000;

MFRC522 rfid(SS_PIN, RST_PIN);
LiquidCrystal_I2C lcd(LCD_ADDR, LCD_COLS, LCD_ROWS);

bool showingTempScreen = false;
unsigned long screenResetAt = 0;

// Fixed-size buffer for incoming <TYPE:ARG1:ARG2> packets
char rxBuffer[64];
uint8_t rxIndex = 0;
bool inPacket = false;

// ---------------- LCD HELPERS ----------------
void printLcdLine(uint8_t row, const char *text) {
    lcd.setCursor(0, row);
    uint8_t i = 0;
    while (text[i] != '\0' && i < LCD_COLS) {
        lcd.print(text[i]);
        i++;
    }
    while (i < LCD_COLS) {
        lcd.print(' ');
        i++;
    }
}

void setScreen(const char *line0, const char *line1, unsigned long holdMs) {
    printLcdLine(0, line0);
    printLcdLine(1, line1);
    if (holdMs > 0) {
        showingTempScreen = true;
        screenResetAt = millis() + holdMs;
    } else {
        showingTempScreen = false;
    }
}

void showIdleScreen() {
    setScreen("Workshop Access", "Scan RFID Tag...", 0);
}

// ---------------- BUZZER PATTERNS ----------------
void playPulse(unsigned int freqHz, unsigned long durationMs) {
    if (PASSIVE_BUZZER) {
        tone(BUZZER_PIN, freqHz);
        delay(durationMs);
        noTone(BUZZER_PIN);
        digitalWrite(BUZZER_PIN, LOW);
    } else {
        digitalWrite(BUZZER_PIN, HIGH);
        delay(durationMs);
        digitalWrite(BUZZER_PIN, LOW);
    }
}

void beepScan() {
    playPulse(2000, 70);
}

void beepGranted() {
    playPulse(1800, 80);
    delay(40);
    playPulse(2500, 120);
}

void beepWaiting() {
    playPulse(1400, 80);
    delay(60);
    playPulse(1400, 80);
}

void beepDenied() {
    playPulse(500, 380);
}

// ---------------- SERIAL PACKET BRIDGE ----------------
void sendPacket(const char *type, const char *payload) {
    Serial.print('<');
    Serial.print(type);
    Serial.print(':');
    Serial.print(payload);
    Serial.println('>');
}

void handlePacket(char *packet) {
    // Expected format inside <...>: TYPE:ARG1 or TYPE:ARG1:ARG2
    char *sep1 = strchr(packet, ':');
    if (sep1 == NULL) {
        return;
    }
    *sep1 = '\0';
    const char *type = packet;
    char *arg1 = sep1 + 1;

    const char *arg2 = "";
    char *sep2 = strchr(arg1, ':');
    if (sep2 != NULL) {
        *sep2 = '\0';
        arg2 = sep2 + 1;
    }

    if (strcmp(type, "RESULT") == 0) {
        if (strcmp(arg1, "Granted") == 0) {
            setScreen("Access Granted", arg2[0] ? arg2 : "Welcome", DEFAULT_HOLD_MS);
            beepGranted();
        } else if (strcmp(arg1, "Waiting") == 0) {
            setScreen("Need Supervisor", arg2[0] ? arg2 : "Tap Sup. Card...", WAITING_HOLD_MS);
            beepWaiting();
        } else {
            setScreen("Access Denied!", arg2[0] ? arg2 : "Unauthorized", DEFAULT_HOLD_MS);
            beepDenied();
        }
    } else if (strcmp(type, "INFO") == 0) {
        setScreen(arg1, arg2, DEFAULT_HOLD_MS);
    }
}

void readSerialPackets() {
    while (Serial.available() > 0) {
        char c = (char)Serial.read();
        if (c == '<') {
            inPacket = true;
            rxIndex = 0;
        } else if (c == '>' && inPacket) {
            rxBuffer[rxIndex] = '\0';
            inPacket = false;
            handlePacket(rxBuffer);
        } else if (inPacket) {
            if (rxIndex < sizeof(rxBuffer) - 1) {
                rxBuffer[rxIndex++] = c;
            } else {
                inPacket = false;
                rxIndex = 0;
            }
        }
    }
}

// ---------------- RFID HELPERS ----------------
String getUidHex(const MFRC522::Uid &uid) {
    String content = "";
    for (byte i = 0; i < uid.size; i++) {
        if (uid.uidByte[i] < 0x10) {
            content += "0";
        }
        content += String(uid.uidByte[i], HEX);
    }
    content.toUpperCase();
    return content;
}

void checkI2CAddress() {
    Wire.beginTransmission(LCD_ADDR);
    if (Wire.endTransmission() != 0) {
        sendPacket("WARN", "NO_LCD_AT_CONFIGURED_ADDR");
        Wire.beginTransmission(0x3F);
        if (Wire.endTransmission() == 0) {
            sendPacket("TIP", "LCD_FOUND_AT_0x3F");
        }
    }
}

// ---------------- ARDUINO LIFECYCLE ----------------
void setup() {
    Serial.begin(9600);

    pinMode(BUZZER_PIN, OUTPUT);
    digitalWrite(BUZZER_PIN, LOW);

    Wire.begin();
    checkI2CAddress();

    lcd.init();
    lcd.backlight();
    showIdleScreen();

    SPI.begin();
    rfid.PCD_Init();

    sendPacket("STATUS", "READY");
}

void loop() {
    // 1. Always process incoming packets from Python first
    readSerialPackets();

    // 2. Return LCD to idle screen once the display hold timer expires
    if (showingTempScreen && (long)(millis() - screenResetAt) >= 0) {
        showIdleScreen();
    }

    // 3. Check if a new RFID tag has entered the reader's field
    if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) {
        return;
    }

    String uidHex = getUidHex(rfid.uid);

    // Send framed UID packet over USB Serial first so Python can reply while scan chirp plays
    sendPacket("CARD", uidHex.c_str());

    // Immediate scan feedback on LCD & buzzer (works standalone or before Python replies)
    String idLine = (uidHex.length() <= 12) ? ("ID: " + uidHex) : uidHex.substring(0, 16);
    setScreen("Card Scanned", idLine.c_str(), DEFAULT_HOLD_MS);
    beepScan();

    // Halt the tag so holding it on the reader triggers once per tap
    rfid.PICC_HaltA();
    rfid.PCD_StopCrypto1();
}
