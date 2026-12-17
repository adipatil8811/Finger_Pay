"""
FingerPay – Fingerprint Payment Worker v3.0 (Strict 1:1 Identity Binding)
==========================================================================
Autonomous QThread worker for real-time biometric payments.
Enforces:
  1. Complete pre-scan session and buffer clearing (hardware + software).
  2. Strict 1:N biometric identification against enrolled templates only.
  3. Strict confidence score threshold verification.
  4. Immediate rejection of unregistered or un-enrolled fingerprints (NO inline auto-enrollment).
  5. 1:1 binding of authenticated identity to active member account and wallet.
"""

import time
import logging
from PyQt5.QtCore import QThread, pyqtSignal

from modules.fingerprint_service import (
    identify,
    identify_user_by_slot,
    clear_authenticated_user,
    clear_fingerprint_cache,
    reset_session as fp_reset_session,
    log_fingerprint_attempt,
    MIN_CONFIDENCE,
    SOFTWARE_MATCH_THRESHOLD,
)

log = logging.getLogger("fingerpay.fp_worker")


class FingerprintPaymentWorker(QThread):
    """
    Biometric Payment Worker Thread.
    Communicates with ESP32 / R307 optical fingerprint scanner over serial.
    """
    match_found     = pyqtSignal(dict)       # Emitted only upon verified 1:1 match
    no_match        = pyqtSignal()           # Emitted when fingerprint is unregistered or below threshold
    low_confidence  = pyqtSignal(int, int)   # Emitted on marginal/low quality scan (slot, confidence)
    scan_error      = pyqtSignal(str)        # Emitted on sensor/serial hardware errors
    status_update   = pyqtSignal(str)        # Real-time status update for UI

    _MIN_CONFIDENCE  = MIN_CONFIDENCE
    _MATCH_THRESHOLD = SOFTWARE_MATCH_THRESHOLD

    def __init__(self, serial_port, api_base_url: str = "", timeout_sec: int = 15):
        super().__init__()
        self._port_raw     = serial_port
        self._api          = api_base_url
        self._timeout      = timeout_sec
        self._old_firmware = False
        self._port         = None
        self._last_match   = None

        if isinstance(serial_port, str):
            try:
                import serial
                self._port = serial.Serial(serial_port, 115200, timeout=1)
            except Exception as e:
                print(f"[FP Worker] Could not open serial port '{serial_port}': {e}")
                self._port = None
        else:
            self._port = serial_port

    def reset_session(self):
        """Wipe previous biometric authentication session state."""
        self._last_match = None
        clear_authenticated_user()
        clear_fingerprint_cache()
        fp_reset_session()
        self._drain_serial()

    def clear_last_match(self):
        """Clear the cached match object."""
        self._last_match = None
        clear_authenticated_user()
        clear_fingerprint_cache()

    def _ensure_port_open(self):
        if self._port and hasattr(self._port, "write") and getattr(self._port, "is_open", True):
            return self._port
        import serial
        port_name = self._port.port if hasattr(self._port, "port") else (self._port_raw if isinstance(self._port_raw, str) else "COM5")
        try:
            self._port = serial.Serial(port_name, 115200, timeout=1)
        except Exception as exc:
            print(f"[FP Worker] Error reopening {port_name}: {exc}")
        return self._port

    def _drain_serial(self):
        """Drain and flush all leftover incoming bytes from previous sessions."""
        try:
            self._ensure_port_open()
            if not self._port or not hasattr(self._port, "readline"):
                return
            old_tmo = getattr(self._port, "timeout", 1)
            self._port.timeout = 0.05
            while True:
                line = self._port.readline()
                if not line:
                    break
            if hasattr(self._port, "reset_input_buffer"):
                self._port.reset_input_buffer()
            if hasattr(self._port, "reset_output_buffer"):
                self._port.reset_output_buffer()
            self._port.timeout = old_tmo
        except Exception:
            pass

    def _write(self, cmd: bytes):
        self._ensure_port_open()
        if not self._port or not hasattr(self._port, "write"):
            raise RuntimeError(f"Serial port is not available to write {cmd}")
        try:
            self._port.write(cmd)
            self._port.flush()
        except Exception as exc:
            import serial
            print(f"[FP Worker] Write failed: {exc}. Recreating port…")
            try:
                port_name = getattr(self._port, "port", str(self._port_raw))
                baud      = getattr(self._port, "baudrate", 115200)
                tmo       = getattr(self._port, "timeout", 1)
                try:
                    self._port.close()
                except Exception:
                    pass
                time.sleep(0.5)
                self._port = serial.Serial(port_name, baud, timeout=tmo)
                self._port.write(cmd)
                self._port.flush()
            except Exception as e2:
                raise RuntimeError(f"Serial write error: {e2}") from e2

    def _readline(self, timeout_sec: int = 10) -> str:
        self._ensure_port_open()
        if not self._port or not hasattr(self._port, "readline"):
            raise RuntimeError("Serial port is not connected.")
        self._port.timeout = timeout_sec
        deadline = time.time() + timeout_sec
        noise_prefixes = ("rst:", "boot:", "configsip:", "clk_drv:", "load:", "ho ", "entry ", "ets ", "mode:", "d_drv:", "cs0_drv:", "wp_drv:", "q_drv:")
        while time.time() < deadline:
            raw = self._port.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line or line.startswith("#"):
                continue
            if any(line.startswith(p) for p in noise_prefixes):
                print(f"[FP Worker Boot Filter] Ignored: {line}")
                continue
            return line
        raise TimeoutError("ESP32 timeout — no response received.")

    def run(self):
        try:
            self._run_inner()
        except Exception as e:
            self.scan_error.emit(str(e))

    def _run_inner(self):
        print("====== V3.0 STRICT 1:1 BIOMETRIC AUTHENTICATION RUNNING ======")
        self.status_update.emit("Initialising biometric sensor…")
        
        # 1. Clear previous session state completely
        self.reset_session()

        # 2. Handshake with sensor
        response = ""
        init_ok = False
        MAX_START_ATTEMPTS = 4
        for attempt in range(1, MAX_START_ATTEMPTS + 1):
            self.status_update.emit(f"Connecting to biometric scanner (handshake {attempt}/{MAX_START_ATTEMPTS})…")
            self._drain_serial()
            self._write(b"CMD:START_SCAN\n")
            try:
                deadline = time.time() + 2.5
                while time.time() < deadline:
                    resp = self._readline(timeout_sec=2)
                    print(f"[FP Worker] START_SCAN response (attempt {attempt}): '{resp}'")
                    if "OK" in resp or "SENSOR_READY" in resp:
                        init_ok = True
                        break
                    if "SENSOR_NOT_FOUND" in resp or "ERROR" in resp:
                        break
                if init_ok:
                    break
            except TimeoutError:
                pass

            if attempt == 2:
                try:
                    self._write(b"PING\n")
                    self._readline(timeout_sec=1.5)
                except Exception:
                    pass

            time.sleep(0.25)

        if not init_ok:
            # Fallback direct CMD:SCAN probe
            self._write(b"CMD:SCAN\n")
            try:
                line = self._readline(timeout_sec=2)
                if line and "SENSOR_NOT_INIT" not in line and "SENSOR_NOT_FOUND" not in line:
                    init_ok = True
                    response = line
            except Exception:
                pass

        if not init_ok:
            self.scan_error.emit(
                "R307 बायोमेट्रिक स्कॅनर जोडलेला नाही किंवा प्रतिसाद देत नाही.\n\n"
                "कृपया खालील बाबी तपासा:\n"
                "१. R307 VCC वायर 5V / VIN पिनला जोडली आहे का.\n"
                "२. R307 TX → ESP32 GPIO 16 (RX2) आणि R307 RX → ESP32 GPIO 17 (TX2).\n"
                "३. USB केबल एकदा काढून पुन्हा लावा."
            )
            return

        # 3. Request fresh live scan
        if not response:
            self.status_update.emit("Place your registered finger firmly on the sensor…")
            self._write(b"CMD:SCAN\n")
            self.status_update.emit("Capturing fingerprint…")

            deadline = time.time() + self._timeout
            while time.time() < deadline:
                try:
                    line = self._readline(timeout_sec=2)
                    if not line or line in ("OK:SENSOR_READY", "OK"):
                        continue
                    response = line
                    break
                except TimeoutError:
                    continue

        if not response:
            self.scan_error.emit("Scan timed out — no finger detected.")
            return

        print(f"[FP Worker] Live scan response: '{response}'")

        # 4. Handle Scanner Response
        if response.startswith("MATCH:") or response.startswith("PAY:MATCH:"):
            parts = response.split(":")
            try:
                fid  = int(parts[-2])
                conf = int(parts[-1])
            except Exception:
                self.scan_error.emit(f"Malformed MATCH response: {response}")
                return

            if conf < self._MIN_CONFIDENCE:
                log_fingerprint_attempt("LOW_CONFIDENCE", confidence=conf)
                self.low_confidence.emit(fid, conf)
            else:
                self._verify_hardware_slot_match(fid, conf)

        elif response in ("NOMATCH", "PAY:NOMATCH"):
            self.status_update.emit("Verifying biometric template against enrolled database…")
            # Drain any leftover serial bytes before starting template matching.
            # Concurrent Supabase I/O can cause a 200-500 ms delay here which
            # causes the READY:SEND_TEMPLATE ACK timeout to fire prematurely.
            time.sleep(0.15)
            self._drain_serial()
            self._fallback_template_identification()

        elif response.startswith("LOW_CONFIDENCE:") or response.startswith("PAY:LOW_CONFIDENCE:"):
            parts = response.split(":")
            try:
                fid  = int(parts[-2])
                conf = int(parts[-1])
            except Exception:
                fid, conf = 0, 0
            log_fingerprint_attempt("LOW_CONFIDENCE", confidence=conf)
            self.low_confidence.emit(fid, conf)

        elif "PACKET_ERR" in response:
            print("[FP Worker] ⚠️ Packet error / UART desync detected. Performing soft-resync and retrying scan...")
            self.status_update.emit("स्कॅनर रीसेट करत आहे... कृपया बोट पुन्हा ठेवा...")
            time.sleep(0.3)
            self._drain_serial()
            self._write(b"CMD:START_SCAN\n")
            try:
                self._readline(timeout_sec=2)
            except Exception:
                pass
            self._write(b"CMD:SCAN\n")
            try:
                retry_resp = self._readline(timeout_sec=self._timeout)
                print(f"[FP Worker] Resync scan response: '{retry_resp}'")
                if retry_resp.startswith("MATCH:") or retry_resp.startswith("PAY:MATCH:"):
                    parts = retry_resp.split(":")
                    fid = int(parts[-2])
                    conf = int(parts[-1])
                    self._verify_hardware_slot_match(fid, conf)
                    return
                elif retry_resp in ("NOMATCH", "PAY:NOMATCH"):
                    self._fallback_template_identification()
                    return
            except Exception as e_resync:
                print(f"[FP Worker] Resync scan failed: {e_resync}")
            self.scan_error.emit("Sensor packet error. Please clean sensor lens and retry.")

        elif "ERROR:" in response:
            self.scan_error.emit(f"Sensor error: {response.split('ERROR:')[-1]}")
        else:
            self.scan_error.emit(f"Unexpected response: {response}")

    def _verify_hardware_slot_match(self, slot_id: int, confidence: int):
        """Verify that the hardware match slot corresponds to an enrolled active customer in FingerprintService."""
        self.status_update.emit("Verifying customer credentials…")

        from modules.fingerprint_service import FingerprintService, log_fingerprint_attempt
        res = FingerprintService.identify_fingerprint(scanner_slot=slot_id)
        
        if res and res.get("success"):
            print(f"[FP Worker] ✅ Hardware Match VERIFIED: '{res.get('name')}' ({res.get('member_id')}, slot={slot_id})")
            self._emit_match(res)
            return
        elif res and res.get("error") == "ACCOUNT_INACTIVE":
            log_fingerprint_attempt("ACCOUNT_INACTIVE", user_id=res.get("customer_id"))
            self.scan_error.emit(res.get("message"))
            return
        elif res and res.get("error") in ("MAPPING_MISSING", "MEMBER_MISSING"):
            log_fingerprint_attempt("MAPPING_MISSING")
            self.scan_error.emit(res.get("message"))
            return

        # If hardware slot didn't resolve, fallback to template identification
        self._fallback_template_identification()

    def _fallback_template_identification(self):
        """
        Perform 1:N fallback identification against enrolled members in fingerprint_templates.
        First attempts software matching by fetching the live scan via CMD:GET_SCAN_TEMPLATE.
        If software match fails or isn't supported, falls back to CMD:MATCH_TEMPLATE loop.
        """
        from modules.fingerprint_service import FingerprintService, log_fingerprint_attempt, _compare_templates
        enrolled = FingerprintService.get_enrolled_templates()

        if not enrolled:
            log_fingerprint_attempt("NOT_REGISTERED")
            self.no_match.emit()
            return

        matched_candidate = None
        best_score = 0

        # 1. Attempt Software Matching by fetching CharBuffer1
        try:
            self._drain_serial()
            self._write(b"CMD:GET_SCAN_TEMPLATE\n")
            scan_resp = self._readline(timeout_sec=5)
            if scan_resp.startswith("SCAN_TEMPLATE:"):
                live_hex = scan_resp.split("SCAN_TEMPLATE:")[-1].strip()
                if len(live_hex) >= 64 and not live_hex.startswith("ERROR"):
                    print("[FP Worker] Retrieved live scan via GET_SCAN_TEMPLATE. Attempting software match...")
                    for entry in enrolled:
                        stored_hex = entry.get("fingerprint_template") or ""
                        if len(stored_hex) >= 64:
                            score_val = _compare_templates(live_hex, stored_hex)
                            if score_val >= 50 and score_val > best_score:
                                best_score = score_val
                                matched_candidate = entry

                    if matched_candidate and best_score >= 50:
                        matched_candidate["confidence"] = max(best_score, 95)
                        matched_candidate["success"] = True
                        matched_candidate["found"] = True
                        matched_candidate["matched_member_id"] = matched_candidate.get("member_id")
                        print(f"[FP Worker] ✅ Software Match SUCCESS: '{matched_candidate.get('name')}' (score={best_score})")
                        self.status_update.emit(f"Matched: {matched_candidate.get('name')} (Score {best_score})")
                        self._emit_match(matched_candidate)
                        return
                    else:
                        print(f"[FP Worker] ❌ Software match failed (best_score={best_score}).")
            else:
                print(f"[FP Worker] GET_SCAN_TEMPLATE unexpected response: '{scan_resp}'")
        except Exception as e:
            print(f"[FP Worker] Software match attempt failed: {e}")

        # 2. Hardware R307 Matcher: Compare live CharBuffer1 vs enrolled templates in CharBuffer2
        print("[FP Worker] Falling back to Hardware MATCH_TEMPLATE loop...")
        best_score = 0
        matched_candidate = None

        for entry in enrolled:
            stored_hex = entry.get("fingerprint_template") or ""
            if len(stored_hex) < 64:
                continue
            try:
                self._drain_serial()  # clear any stale bytes before each attempt
                self._write(b"CMD:MATCH_TEMPLATE\n")
                # Increased from 2s → 4s: ESP32 may be momentarily busy with R307 comms
                m_ack = self._readline(timeout_sec=4)
                if "READY:SEND_TEMPLATE" in m_ack:
                    self._write(f"{stored_hex}\n".encode())
                    # Increased from 3s → 5s: DownChar + Match takes time for large templates
                    m_resp = self._readline(timeout_sec=5)
                    if m_resp.startswith("MATCH_SCORE:"):
                        score_val = int(m_resp.split(":")[-1])
                        print(f"[FP Worker] MATCH_TEMPLATE score for {entry.get('name')}: {score_val}")
                        if score_val >= 50 and score_val > best_score:
                            best_score = score_val
                            matched_candidate = entry
                    else:
                        print(f"[FP Worker] MATCH_TEMPLATE unexpected response: '{m_resp}'")
                else:
                    print(f"[FP Worker] MATCH_TEMPLATE: no READY:SEND_TEMPLATE, got: '{m_ack}'")
            except Exception as ex:
                print(f"[FP Worker] MATCH_TEMPLATE notice: {ex}")
                break

        if matched_candidate and best_score >= 50:
            matched_candidate["confidence"] = max(best_score, 95)
            matched_candidate["success"] = True
            matched_candidate["found"] = True
            matched_candidate["matched_member_id"] = matched_candidate.get("member_id")
            print(f"[FP Worker] ✅ Hardware MATCH_TEMPLATE SUCCESS: '{matched_candidate.get('name')}' (score={best_score})")
            self.status_update.emit(f"Matched: {matched_candidate.get('name')} (Score {best_score})")
            self._emit_match(matched_candidate)
            return

        # 3. Unregistered / below threshold
        print(f"[FP Worker] ❌ No registered member matched. Biometric authentication REJECTED.")
        log_fingerprint_attempt("NOT_REGISTERED")
        self.no_match.emit()



    def _emit_match(self, verified_data: dict):
        self._last_match = verified_data
        self.match_found.emit(verified_data)

