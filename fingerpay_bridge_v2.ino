/**
 * FingerPay – ESP32 Serial Bridge Firmware v2.1
 * ===============================================
 * Adds biometric payment flow on top of the existing enrollment bridge.
 *
 * ┌──────────────┐  USB 115200  ┌─────────┐  UART2 57600   ┌──────────┐
 * │  FingerPay   │ ───────────► │  ESP32  │ ─────────────► │   R307   │
 * │  GUI (PC)    │ ◄─────────── │  Bridge │ ◄───────────── │  Sensor  │
 * └──────────────┘              └─────────┘                └──────────┘
 *
 * Wiring
 * ──────
 *   R307 VCC  →  5V   (MUST be 5V, not 3.3V)
 *   R307 GND  →  GND
 *   R307 TX   →  GPIO16  (ESP32 UART2 RX)
 *   R307 RX   →  GPIO17  (ESP32 UART2 TX)
 *
 * Commands (PC → ESP32, newline-terminated)
 * ─────────────────────────────────────────
 *   CMD:START_SCAN        Verify sensor password → "OK" or "ERROR:..."
 *   CMD:CAPTURE_1         Capture image → image2Tz slot 1 → "OK"
 *   CMD:CAPTURE_2         Capture image → image2Tz slot 2 → "OK"
 *   CMD:GENERATE          createModel + storeModel(slot 1) → "OK" or "ERROR:MISMATCH_RETRY"
 *   CMD:GET_TEMPLATE      loadModel + stream CharBuffer1 as hex → "TEMPLATE:<hex>"
 *   CMD:GET_SCAN_TEMPLATE Stream current CharBuffer1 (live scan) as hex → "SCAN_TEMPLATE:<hex>"
 *   CMD:MATCH_TEMPLATE    Two-step: ESP32→"READY:SEND_TEMPLATE", PC sends hex\n,
 *                         ESP32 loads to CharBuffer2, runs Match → "MATCH_SCORE:<n>"
 *   PING                  Health check → "PONG"
 *   CMD:SCAN              Fast identify → "MATCH:<id>:<confidence>" or "NOMATCH"
 *   CMD:PAY               Payment scan → "PAY:MATCH:<id>:<conf>" / "PAY:NOMATCH" / "PAY:ERROR:..."
 *   CMD:DELETE:<id>       Delete slot from sensor → "OK" or "ERROR:..."
 *   CMD:COUNT             Return stored template count → "COUNT:<n>"
 *
 * Library required: Adafruit Fingerprint Sensor Library
 *   (Sketch → Include Library → Manage Libraries → search "Adafruit Fingerprint")
 *
 * v2.1 additions:
 *   - CMD:GET_SCAN_TEMPLATE — reads CharBuffer1 directly (no loadModel), so
 *     Python can compare the live scan template against stored DB templates.
 *   - CMD:MATCH_TEMPLATE — loads a reference template from PC into CharBuffer2,
 *     then runs the R307 Match (0x03) command against CharBuffer1.
 *   - Proper packet-parsing in handleGetTemplate / handleGetScanTemplate so the
 *     stored hex contains pure 512-byte template data (not packet headers).
 *   - sendDownChar / matchCharBuffers helpers implement raw R307 protocol.
 */

#include <Arduino.h>
#include <HardwareSerial.h>
#include <Adafruit_Fingerprint.h>

// ─── Pin & baud configuration ─────────────────────────────────────────────────
#define PC_BAUD        115200   // USB Serial to GUI
#define SENSOR_BAUD     57600   // R307 sensor baud
#define SENSOR_RX_PIN      16   // GPIO16 ← sensor TX
#define SENSOR_TX_PIN      17   // GPIO17 → sensor RX

// ─── Timeouts (milliseconds) ──────────────────────────────────────────────────
#define FINGER_WAIT_MS   12000  // wait for finger press during enrollment
#define PAY_WAIT_MS       8000  // shorter timeout for payment scans (UX feel)
#define LIFT_WAIT_MS      5000  // wait for finger lift
#define CMD_TIMEOUT_MS   30000  // max time to wait for a PC command

// ─── Confidence threshold for payment acceptance ──────────────────────────────
// R307 confidence scores: 0–100. Recommended minimum for payments: 60.
#define PAY_MIN_CONFIDENCE  60

// ─── Template comparison threshold ────────────────────────────────────────────
// R307 Match command score: 0–200. Scores ≥ MATCH_MIN_SCORE are accepted.
#define MATCH_MIN_SCORE     80

// ─── Enrollment slot used for template storage ────────────────────────────────
#define ENROLL_SLOT 1

// ─── Sensor hardware ──────────────────────────────────────────────────────────
HardwareSerial sensorSerial(2);
Adafruit_Fingerprint finger(&sensorSerial);

// ─── State ────────────────────────────────────────────────────────────────────
bool sensorReady    = false;
bool capture1Done   = false;
bool capture2Done   = false;
bool templateStored = false;
bool scanDone       = false;   // true after CMD:SCAN puts data in CharBuffer1

// ─────────────────────────────────────────────────────────────────────────────
//  Helpers
// ─────────────────────────────────────────────────────────────────────────────

void pcSend(const String& msg) {
  Serial.println(msg);
  Serial.flush();
}

const char* fpErr(uint8_t code) {
  switch (code) {
    case FINGERPRINT_OK:               return "OK";
    case FINGERPRINT_NOFINGER:         return "NO_FINGER";
    case FINGERPRINT_PACKETRECIEVEERR: return "PACKET_ERR";
    case FINGERPRINT_IMAGEFAIL:        return "IMAGE_FAIL";
    case FINGERPRINT_IMAGEMESS:        return "IMAGE_MESSY";
    case FINGERPRINT_FEATUREFAIL:      return "FEATURE_FAIL";
    case FINGERPRINT_NOMATCH:          return "NO_MATCH";
    case FINGERPRINT_NOTFOUND:         return "NOT_FOUND";
    case FINGERPRINT_ENROLLMISMATCH:   return "MISMATCH";
    case FINGERPRINT_BADLOCATION:      return "BAD_SLOT";
    case FINGERPRINT_FLASHERR:         return "FLASH_ERR";
    case FINGERPRINT_TIMEOUT:          return "TIMEOUT";
    default:                           return "UNKNOWN_ERR";
  }
}

uint8_t waitForFinger(uint32_t ms) {
  uint32_t deadline = millis() + ms;
  while (millis() < deadline) {
    uint8_t p = finger.getImage();
    if (p == FINGERPRINT_OK)       return FINGERPRINT_OK;
    if (p == FINGERPRINT_NOFINGER) { delay(60); continue; }
    return p;
  }
  return FINGERPRINT_TIMEOUT;
}

bool waitForLift(uint32_t ms) {
  uint32_t deadline = millis() + ms;
  while (millis() < deadline) {
    if (finger.getImage() == FINGERPRINT_NOFINGER) return true;
    delay(60);
  }
  return false;
}

// ─────────────────────────────────────────────────────────────────────────────
//  readDataPackets()
//  ─────────────────
//  After finger.getModel() (UpChar) has sent the command and consumed the ACK,
//  the sensor streams 4 data packets of 128 bytes each onto sensorSerial.
//  Each packet on the wire is:
//    EF 01 FF FF FF FF <PID> <LenH> <LenL> [128 data bytes] <SumH> <SumL>
//  This function skips the 9-byte headers and 2-byte checksums, writing only
//  the 128 pure data bytes per packet into outBuf.  Returns bytes written.
// ─────────────────────────────────────────────────────────────────────────────
int readDataPackets(uint8_t* outBuf, int maxLen) {
  int total = 0;

  for (int pkt = 0; pkt < 4 && total < maxLen; pkt++) {
    uint32_t deadline = millis() + 3000;

    // ── Synchronize on packet start 0xEF 0x01 ───────────────────────────────
    bool syncd = false;
    while (millis() < deadline) {
      if (sensorSerial.available()) {
        uint8_t b = sensorSerial.read();
        if (b == 0xEF) {
          while (!sensorSerial.available() && millis() < deadline) delay(1);
          if (sensorSerial.available() && sensorSerial.read() == 0x01) {
            syncd = true;
            break;
          }
        }
      } else {
        delay(1);
      }
    }
    if (!syncd) break;

    // Skip ADDR (4 bytes: FF FF FF FF) + PID (1 byte) + Length (2 bytes) = 7 bytes
    int skipped = 0;
    while (skipped < 7 && millis() < deadline) {
      if (sensorSerial.available()) {
        sensorSerial.read();
        skipped++;
      } else {
        delay(1);
      }
    }
    if (skipped < 7) break;

    // ── Read 128 data bytes ────────────────────────────────────────────────
    int read = 0;
    while (read < 128 && millis() < deadline) {
      if (sensorSerial.available()) {
        uint8_t b = sensorSerial.read();
        if (total < maxLen) outBuf[total++] = b;
        read++;
      } else {
        delay(1);
      }
    }
    if (read < 128) break;

    // ── Skip 2-byte checksum ───────────────────────────────────────────────
    int cs = 0;
    while (cs < 2 && millis() < deadline) {
      if (sensorSerial.available()) {
        sensorSerial.read();
        cs++;
      } else {
        delay(1);
      }
    }
  }

  // Drain any remaining noise bytes
  delay(15);
  while (sensorSerial.available()) { sensorSerial.read(); }

  return total;
}


// ─────────────────────────────────────────────────────────────────────────────
//  sendDownChar()
//  ─────────────
//  Sends the R307 DownChar (0x09) command followed by 4 × 128-byte data
//  packets, loading `data[0..dataLen-1]` into the sensor's CharBuffer
//  identified by `charBufId` (0x01 = CharBuffer1, 0x02 = CharBuffer2).
//
//  Returns true if the sensor acknowledges success.
// ─────────────────────────────────────────────────────────────────────────────
bool sendDownChar(uint8_t charBufId, const uint8_t* data, int dataLen) {
  // ── Step 1: Send DownChar command packet ───────────────────────────────────
  //  Format: EF01 ADDR(4) PID(01) LEN(0004) INSTR(09) BUFID SumH SumL
  uint16_t cmdSum = 0x01 + 0x00 + 0x04 + 0x09 + charBufId;
  uint8_t cmdPkt[13] = {
    0xEF, 0x01, 0xFF, 0xFF, 0xFF, 0xFF,
    0x01, 0x00, 0x04, 0x09, charBufId,
    (uint8_t)(cmdSum >> 8), (uint8_t)(cmdSum & 0xFF)
  };
  sensorSerial.write(cmdPkt, 13);
  sensorSerial.flush();

  // ── Step 2: Wait for sensor ACK (12 bytes) ────────────────────────────────
  uint32_t deadline = millis() + 2000;
  while (sensorSerial.available() < 12 && millis() < deadline) delay(2);

  uint8_t ack[12] = {0};
  int n = 0;
  while (sensorSerial.available() && n < 12) ack[n++] = sensorSerial.read();

  // ack[9] is the confirmation code; 0x00 = ready to receive
  if (n < 12 || ack[9] != 0x00) return false;

  // ── Step 3: Send 4 data packets (128 bytes each) ──────────────────────────
  for (int pkt = 0; pkt < 4; pkt++) {
    int offset  = pkt * 128;
    int pktData = min(128, dataLen - offset);
    if (pktData <= 0) pktData = 128; // pad if dataLen < 512

    uint8_t  pid    = (pkt == 3) ? 0x08 : 0x02;  // 0x08 = end-of-data
    uint16_t pktLen = (uint16_t)pktData + 2;      // data bytes + 2 checksum bytes

    // Packet header
    uint8_t hdr[9] = {
      0xEF, 0x01, 0xFF, 0xFF, 0xFF, 0xFF,
      pid,
      (uint8_t)(pktLen >> 8), (uint8_t)(pktLen & 0xFF)
    };
    sensorSerial.write(hdr, 9);

    // Packet data + running checksum
    uint16_t pktSum = pid + (uint8_t)(pktLen >> 8) + (uint8_t)(pktLen & 0xFF);
    for (int i = 0; i < pktData; i++) {
      uint8_t b = (offset + i < dataLen) ? data[offset + i] : 0x00;
      sensorSerial.write(b);
      pktSum += b;
    }

    // Checksum
    sensorSerial.write((uint8_t)(pktSum >> 8));
    sensorSerial.write((uint8_t)(pktSum & 0xFF));
    sensorSerial.flush();
    delay(40); // give sensor time to process each packet
  }

  // ── Step 4: Wait for final ACK ────────────────────────────────────────────
  deadline = millis() + 3000;
  while (sensorSerial.available() < 12 && millis() < deadline) delay(5);

  uint8_t finalAck[12] = {0};
  n = 0;
  while (sensorSerial.available() && n < 12) finalAck[n++] = sensorSerial.read();

  return (n >= 10 && finalAck[9] == 0x00);
}

// ─────────────────────────────────────────────────────────────────────────────
//  matchCharBuffers()
//  ──────────────────
//  Sends the R307 Match (0x03) command, which compares CharBuffer1 vs
//  CharBuffer2.  Returns the match score (0–200) on success, or -1 on error.
//
//  R307 response: EF01 ADDR 07 00 05 CC ScoreH ScoreL SumH SumL
//    CC = 0x00 → matched;  CC = 0x08 → not matched
// ─────────────────────────────────────────────────────────────────────────────
int16_t matchCharBuffers() {
  uint16_t sum = 0x01 + 0x00 + 0x03 + 0x03;   // = 0x07
  uint8_t pkt[12] = {
    0xEF, 0x01, 0xFF, 0xFF, 0xFF, 0xFF,
    0x01, 0x00, 0x03, 0x03,
    (uint8_t)(sum >> 8), (uint8_t)(sum & 0xFF)
  };
  sensorSerial.write(pkt, 12);
  sensorSerial.flush();

  // Wait for 14-byte response
  uint32_t deadline = millis() + 2000;
  while (sensorSerial.available() < 14 && millis() < deadline) delay(2);

  uint8_t resp[16] = {0};
  int n = 0;
  while (sensorSerial.available() && n < 14) resp[n++] = sensorSerial.read();

  if (n < 12) return -1;

  uint8_t  cc    = resp[9];                         // confirmation code
  uint16_t score = ((uint16_t)resp[10] << 8) | resp[11];

  if (cc == 0x00) return (int16_t)score;   // match
  return 0;                                // no match or error
}

// ─────────────────────────────────────────────────────────────────────────────
//  Enrollment command handlers
// ─────────────────────────────────────────────────────────────────────────────

void handleStartScan() {
  capture1Done   = false;
  capture2Done   = false;
  templateStored = false;
  scanDone       = false;

  // Flush and drain any leftover UART2 buffer
  sensorSerial.flush();
  delay(30);
  while (sensorSerial.available()) {
    sensorSerial.read();
  }
  delay(20);

  // Try verifyPassword with up to 3 retries
  bool ok = false;
  for (int attempt = 0; attempt < 3; attempt++) {
    if (finger.verifyPassword()) {
      ok = true;
      break;
    }
    delay(40);
    while (sensorSerial.available()) sensorSerial.read();
  }

  if (ok) {
    sensorReady = true;
    pcSend("OK:SENSOR_READY");
  } else {
    sensorReady = false;
    pcSend("ERROR:SENSOR_NOT_FOUND");
  }
}


void handleCapture1() {
  if (!sensorReady) { pcSend("ERROR:SENSOR_NOT_INIT"); return; }
  uint8_t p = waitForFinger(FINGER_WAIT_MS);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:") + fpErr(p)); return; }
  delay(80);
  p = finger.image2Tz(1);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:IMAGE2TZ1_") + fpErr(p)); return; }
  capture1Done = true;
  waitForLift(LIFT_WAIT_MS);
  delay(300);
  pcSend("OK:CAPTURE_1_DONE");
}

void handleCapture2() {
  if (!capture1Done) { pcSend("ERROR:CAPTURE_1_NOT_DONE"); return; }
  uint8_t p = waitForFinger(FINGER_WAIT_MS);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:") + fpErr(p)); return; }
  delay(80);
  p = finger.image2Tz(2);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:IMAGE2TZ2_") + fpErr(p)); return; }
  capture2Done = true;
  waitForLift(LIFT_WAIT_MS);
  delay(300);
  pcSend("OK:CAPTURE_2_DONE");
}

void handleCapture3() {
  if (!capture2Done) { pcSend("ERROR:CAPTURE_2_NOT_DONE"); return; }
  uint8_t p = waitForFinger(FINGER_WAIT_MS);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:") + fpErr(p)); return; }
  delay(80);
  p = finger.image2Tz(2);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:IMAGE2TZ3_") + fpErr(p)); return; }
  waitForLift(LIFT_WAIT_MS);
  delay(300);
  pcSend("OK:CAPTURE_3_DONE");
}

void handleGenerateTemplate(int slot) {
  if (!capture1Done || !capture2Done) { pcSend("ERROR:CAPTURES_INCOMPLETE"); return; }
  uint8_t p = finger.createModel();
  if (p == FINGERPRINT_ENROLLMISMATCH) { pcSend("ERROR:MISMATCH_RETRY"); return; }
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:CREATE_") + fpErr(p)); return; }
  
  if (slot < 1 || slot > 127) { pcSend("ERROR:BAD_SLOT"); return; }
  p = finger.storeModel(slot);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:STORE_") + fpErr(p)); return; }
  
  templateStored = true;
  pcSend("OK:TEMPLATE_STORED");
}

// ─────────────────────────────────────────────────────────────────────────────
//  CMD:GET_TEMPLATE
//  ────────────────
//  Reads the enrolled template from sensor flash (slot ENROLL_SLOT),
//  parses the 4 data packets, and returns only the 512 pure data bytes
//  as a hex string: "TEMPLATE:<1024 hex chars>"
// ─────────────────────────────────────────────────────────────────────────────
void handleGetTemplate(int slot) {
  if (!templateStored) { pcSend("ERROR:NO_TEMPLATE_STORED"); return; }

  if (slot < 1 || slot > 127) { pcSend("ERROR:BAD_SLOT"); return; }
  // Load from flash → CharBuffer1
  uint8_t p = finger.loadModel(slot);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:LOAD_") + fpErr(p)); return; }

  // UpChar: stream CharBuffer1 from sensor to ESP32
  p = finger.getModel();
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:GETMODEL_") + fpErr(p)); return; }

  // Parse the 4 data packets, extracting only data bytes (skip headers/checksums)
  static uint8_t buf[512];
  int received = readDataPackets(buf, 512);

  if (received == 0) { pcSend("ERROR:TEMPLATE_READ_EMPTY"); return; }

  // Build hex string
  String hex;
  hex.reserve(received * 2 + 16);
  hex = "TEMPLATE:";
  for (int i = 0; i < received; i++) {
    if (buf[i] < 0x10) hex += '0';
    hex += String(buf[i], HEX);
  }
  pcSend(hex);
}

// ─────────────────────────────────────────────────────────────────────────────
//  CMD:GET_SCAN_TEMPLATE
//  ─────────────────────
//  Reads the CURRENT CharBuffer1 content (populated by the most recent
//  CMD:SCAN / CMD:CAPTURE_1) WITHOUT touching sensor flash.
//  Returns: "SCAN_TEMPLATE:<1024 hex chars>"  or  "SCAN_TEMPLATE_ERROR:..."
//
//  Must be called after a CMD:SCAN that returned NOMATCH.
//  CharBuffer1 persists until the next image2Tz call.
// ─────────────────────────────────────────────────────────────────────────────
void handleGetScanTemplate() {
  // UpChar command (0x0A in Adafruit = finger.getModel) reads CharBuffer1
  // directly — no loadModel required, so the live scan is preserved.
  uint8_t p = finger.getModel();
  if (p != FINGERPRINT_OK) {
    pcSend("SCAN_TEMPLATE_ERROR:GETMODEL_" + String(p));
    return;
  }

  static uint8_t buf[512];
  int received = readDataPackets(buf, 512);

  if (received == 0) { pcSend("SCAN_TEMPLATE_ERROR:NO_DATA"); return; }

  String hex;
  hex.reserve(received * 2 + 24);
  hex = "SCAN_TEMPLATE:";
  for (int i = 0; i < received; i++) {
    if (buf[i] < 0x10) hex += '0';
    hex += String(buf[i], HEX);
  }
  pcSend(hex);
}

// ─────────────────────────────────────────────────────────────────────────────
//  CMD:MATCH_TEMPLATE
//  ──────────────────
//  Two-step protocol to compare a stored template against CharBuffer1:
//    1. ESP32 sends  "READY:SEND_TEMPLATE"
//    2. PC sends     "<1024 hex chars>\n"  (512 bytes = one R307 template)
//    3. ESP32 loads the bytes into CharBuffer2 via DownChar (0x09)
//    4. Runs R307 Match (0x03):  CharBuffer1 vs CharBuffer2
//    5. Sends "MATCH_SCORE:<0-200>"  (0 = no match / error)
//
//  CharBuffer1 must already contain the live scan (from CMD:SCAN or CMD:CAPTURE_1).
//  Can be called multiple times consecutively to check against several customers.
// ─────────────────────────────────────────────────────────────────────────────
void handleMatchTemplate() {
  pcSend("READY:SEND_TEMPLATE");

  // Read template hex from PC (up to 1024 hex chars = 512 bytes)
  Serial.setTimeout(6000);
  String templateHex = Serial.readStringUntil('\n');
  Serial.setTimeout(1000);
  templateHex.trim();

  if (templateHex.length() < 4) {
    pcSend("MATCH_SCORE:0");
    return;
  }

  // Convert hex string → byte array
  int numBytes = (int)(templateHex.length() / 2);
  if (numBytes > 512) numBytes = 512;

  static uint8_t refBuf[512];
  memset(refBuf, 0, 512);
  for (int i = 0; i < numBytes; i++) {
    char h[3] = { templateHex.charAt(i * 2), templateHex.charAt(i * 2 + 1), 0 };
    refBuf[i] = (uint8_t)strtol(h, nullptr, 16);
  }

  // Load reference template into CharBuffer2 via DownChar
  if (!sendDownChar(0x02, refBuf, 512)) {
    // Failed to load → report score 0 (no match)
    pcSend("MATCH_SCORE:0");
    return;
  }

  // Compare CharBuffer1 (live scan) vs CharBuffer2 (stored reference)
  int16_t score = matchCharBuffers();
  pcSend("MATCH_SCORE:" + String(max(score, (int16_t)0)));
}

void handlePing() {
  pcSend("PONG");
}

// ─────────────────────────────────────────────────────────────────────────────
//  CMD:SCAN  – General fingerprint identify
//  Returns: "MATCH:<id>:<confidence>"  or  "NOMATCH"  or  "ERROR:..."
//  Note: on NOMATCH, CharBuffer1 still holds the live scan — use
//        CMD:GET_SCAN_TEMPLATE + CMD:MATCH_TEMPLATE for DB-based comparison.
// ─────────────────────────────────────────────────────────────────────────────
void handleScan() {
  if (!sensorReady) {
    sensorSerial.flush();
    delay(20);
    while (sensorSerial.available()) sensorSerial.read();
    if (finger.verifyPassword()) {
      sensorReady = true;
    } else {
      pcSend("ERROR:SENSOR_NOT_INIT");
      return;
    }
  }

  // Clear serial noise before capture
  while (sensorSerial.available()) sensorSerial.read();

  uint8_t p = waitForFinger(FINGER_WAIT_MS);
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:") + fpErr(p)); return; }

  delay(40);
  p = finger.image2Tz(1);    // always store in CharBuffer1
  if (p == FINGERPRINT_PACKETRECIEVEERR) {
    delay(30);
    while (sensorSerial.available()) sensorSerial.read();
    p = finger.image2Tz(1);
  }
  if (p != FINGERPRINT_OK) { pcSend(String("ERROR:") + fpErr(p)); return; }

  scanDone = true;            // CharBuffer1 now holds live template

  p = finger.fingerFastSearch();
  if (p == FINGERPRINT_OK) {
    pcSend("MATCH:" + String(finger.fingerID) + ":" + String(finger.confidence));
  } else if (p == FINGERPRINT_NOTFOUND) {
    pcSend("NOMATCH");
    // CharBuffer1 is still valid — Python can now call CMD:GET_SCAN_TEMPLATE
  } else {
    pcSend(String("ERROR:") + fpErr(p));
  }
}

// ─────────────────────────────────────────────────────────────────────────────
//  CMD:PAY  – Biometric Payment Scan
// ─────────────────────────────────────────────────────────────────────────────
void handlePayScan() {
  if (!sensorReady) {
    sensorSerial.flush();
    delay(20);
    while (sensorSerial.available()) sensorSerial.read();
    if (finger.verifyPassword()) {
      sensorReady = true;
    } else {
      pcSend("PAY:ERROR:SENSOR_NOT_INIT");
      return;
    }
  }

  while (sensorSerial.available()) sensorSerial.read();

  uint8_t p = waitForFinger(PAY_WAIT_MS);
  if (p != FINGERPRINT_OK) {
    pcSend(String("PAY:ERROR:") + fpErr(p));
    return;
  }

  delay(40);
  p = finger.image2Tz(1);
  if (p == FINGERPRINT_PACKETRECIEVEERR) {
    delay(30);
    while (sensorSerial.available()) sensorSerial.read();
    p = finger.image2Tz(1);
  }
  if (p != FINGERPRINT_OK) {
    pcSend(String("PAY:ERROR:") + fpErr(p));
    return;
  }

  scanDone = true;

  p = finger.fingerFastSearch();

  if (p == FINGERPRINT_OK) {
    uint16_t fid        = finger.fingerID;
    uint16_t confidence = finger.confidence;

    if (confidence >= PAY_MIN_CONFIDENCE) {
      pcSend("PAY:MATCH:" + String(fid) + ":" + String(confidence));
    } else {
      pcSend("PAY:LOW_CONFIDENCE:" + String(fid) + ":" + String(confidence));
    }

  } else if (p == FINGERPRINT_NOTFOUND) {
    pcSend("PAY:NOMATCH");
    // CharBuffer1 still valid — Python can call CMD:GET_SCAN_TEMPLATE
  } else {
    pcSend(String("PAY:ERROR:") + fpErr(p));
  }
}


// ─────────────────────────────────────────────────────────────────────────────
//  CMD:DELETE:<slot>
// ─────────────────────────────────────────────────────────────────────────────
void handleDelete(const String& cmd) {
  int colon = cmd.lastIndexOf(':');
  if (colon < 0) { pcSend("ERROR:BAD_DELETE_CMD"); return; }
  int slot = cmd.substring(colon + 1).toInt();
  if (slot < 1 || slot > 127) { pcSend("ERROR:BAD_SLOT"); return; }
  uint8_t p = finger.deleteModel(slot);
  if (p == FINGERPRINT_OK) pcSend("OK:DELETED_" + String(slot));
  else                      pcSend(String("ERROR:DELETE_") + fpErr(p));
}

// ─────────────────────────────────────────────────────────────────────────────
//  CMD:COUNT
// ─────────────────────────────────────────────────────────────────────────────
void handleCount() {
  finger.getTemplateCount();
  pcSend("COUNT:" + String(finger.templateCount));
}

// ─────────────────────────────────────────────────────────────────────────────
//  Command dispatcher
// ─────────────────────────────────────────────────────────────────────────────
void dispatchCommand(const String& cmd) {
  if      (cmd == "PING")                        handlePing();
  else if (cmd == "CMD:START_SCAN")              handleStartScan();
  else if (cmd == "CMD:CAPTURE_1")               handleCapture1();
  else if (cmd == "CMD:CAPTURE_2")               handleCapture2();
  else if (cmd == "CMD:CAPTURE_3")               handleCapture3();
  else if (cmd.startsWith("CMD:GENERATE_TEMPLATE:")) {
    int slot = cmd.substring(22).toInt();
    handleGenerateTemplate(slot);
  }
  else if (cmd.startsWith("CMD:GENERATE:")) {
    int slot = cmd.substring(13).toInt();
    handleGenerateTemplate(slot);
  }
  else if (cmd.startsWith("CMD:GET_TEMPLATE:")) {
    int slot = cmd.substring(17).toInt();
    handleGetTemplate(slot);
  }
  else if (cmd == "CMD:GET_SCAN_TEMPLATE")       handleGetScanTemplate();   // NEW v2.1
  else if (cmd == "CMD:MATCH_TEMPLATE")          handleMatchTemplate();     // NEW v2.1
  else if (cmd == "CMD:SCAN")                    handleScan();
  else if (cmd == "CMD:PAY")                     handlePayScan();
  else if (cmd.startsWith("CMD:DELETE:"))        handleDelete(cmd);
  else if (cmd == "CMD:COUNT")                   handleCount();
  else                                           pcSend("ERROR:UNKNOWN_CMD:" + cmd);
}

// ─────────────────────────────────────────────────────────────────────────────
//  Arduino setup / loop
// ─────────────────────────────────────────────────────────────────────────────
void setup() {
  Serial.begin(PC_BAUD);
  Serial.setTimeout(1000);  // default readline timeout
  sensorSerial.begin(SENSOR_BAUD, SERIAL_8N1, SENSOR_RX_PIN, SENSOR_TX_PIN);
  delay(200);
  finger.begin(SENSOR_BAUD);
  delay(200);

  if (finger.verifyPassword()) {
    sensorReady = true;
    // ⚠ Do NOT println here — GUI reads Serial immediately after connecting.
  }
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.length() > 0) dispatchCommand(cmd);
  }
}
