"""
FingerPay – Barcode Scanner Module (v2.1)
=========================================
Uses QThread so the camera never blocks the UI.

Key improvements over v2.0
--------------------------
• Higher resolution  : 1280 × 720 for sharper barcode detection
• Brightness fix     : cv2.convertScaleAbs(alpha=1.5, beta=50)
• Warm-up delay      : 500 ms before the first decode attempt so the
                       camera's auto-exposure has time to settle
• Fast release       : cap.release() called as soon as a barcode is found
                       (or stop() is invoked), so the camera is never
                       held open longer than necessary
"""

import time

from PyQt5.QtCore import QThread, pyqtSignal

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    from pyzbar.pyzbar import decode as pyzbar_decode
    PYZBAR_AVAILABLE = True
except Exception:
    PYZBAR_AVAILABLE = False


class BarcodeScannerThread(QThread):
    """
    Background thread that:
    1. Opens the webcam at 1280 × 720
    2. Waits 500 ms for auto-exposure to stabilise
    3. Reads frames, applies brightness correction, and decodes barcodes
    4. Emits signals back to the UI thread (never touches widgets directly)

    Signals
    -------
    barcode_detected(str)  – emitted once per unique barcode found
    frame_ready(bytes)     – JPEG-encoded frame for live camera preview
    error_occurred(str)    – human-readable error message
    """

    barcode_detected = pyqtSignal(str)
    frame_ready      = pyqtSignal(bytes)
    error_occurred   = pyqtSignal(str)

    # Brightness / contrast correction coefficients
    # alpha > 1 increases contrast; beta > 0 adds brightness.
    _ALPHA = 1.5
    _BETA  = 50

    def __init__(self, camera_index: int = 0):
        super().__init__()
        self.camera_index  = camera_index
        self._running      = False
        self._last_barcode = ""  # simple debounce

    # ── Public API ─────────────────────────────────────────────────────────

    def stop(self):
        """Signal the thread to finish on the next frame iteration."""
        self._running = False
        self.wait()   # block until run() exits so cap.release() completes

    # ── Thread entry point ─────────────────────────────────────────────────

    def run(self):
        if not CV2_AVAILABLE:
            self.error_occurred.emit(
                "OpenCV not installed.\nRun:  pip install opencv-python"
            )
            return
        if not PYZBAR_AVAILABLE:
            self.error_occurred.emit(
                "pyzbar not installed.\nRun:  pip install pyzbar"
            )
            return

        # Open camera
        cap = cv2.VideoCapture(self.camera_index)
        if not cap.isOpened():
            self.error_occurred.emit(
                "Cannot open webcam.\n"
                "Please check that your camera is connected and not in use."
            )
            return

        # Request 1280 x 720
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

        # Warm-up delay: 500 ms so auto-exposure/AWB can settle (fixes dark frames)
        time.sleep(0.5)

        self._running = True

        try:
            while self._running:
                ret, frame = cap.read()
                if not ret:
                    self.msleep(30)
                    continue

                # Brightness / contrast fix
                bright = cv2.convertScaleAbs(frame, alpha=self._ALPHA, beta=self._BETA)

                # Emit JPEG preview
                ok, buf = cv2.imencode(".jpg", bright)
                if ok:
                    self.frame_ready.emit(bytes(buf))

                # Decode barcodes
                decoded_objects = pyzbar_decode(bright)
                for obj in decoded_objects:
                    barcode = obj.data.decode("utf-8").strip()
                    if barcode and barcode != self._last_barcode:
                        self._last_barcode = barcode

                        # Annotate frame with green box + barcode text
                        pts = obj.polygon
                        if len(pts) == 4:
                            import numpy as np
                            pts_arr = np.array(pts, dtype=np.int32)
                            cv2.polylines(bright, [pts_arr], True, (0, 255, 0), 3)
                        cv2.putText(
                            bright, barcode,
                            (obj.rect.left, max(obj.rect.top - 10, 10)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2,
                        )
                        ok2, buf2 = cv2.imencode(".jpg", bright)
                        if ok2:
                            self.frame_ready.emit(bytes(buf2))

                        self.barcode_detected.emit(barcode)
                        self._running = False  # stop after first hit
                        break

                self.msleep(30)  # ~33 fps
        finally:
            cap.release()   # always release camera


# ── Global Scanner Session Helpers ─────────────────────────────────────────────

def reset_session():
    """Reset scanner hardware and in-memory session state."""
    try:
        from modules.fingerprint_service import reset_session as fp_reset_session
        fp_reset_session()
    except Exception:
        pass


def clear_last_match():
    """Clear last authenticated match from memory."""
    try:
        from modules.fingerprint_service import clear_authenticated_user, clear_fingerprint_cache
        clear_authenticated_user()
        clear_fingerprint_cache()
    except Exception:
        pass

