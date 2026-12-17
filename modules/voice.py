"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Authentic Marathi Female Voice Feedback Module (Maharashtra Cooperative Banking)
"""

import os
import time
import threading
import logging
import platform
import ctypes

log = logging.getLogger("janhit.voice")

AUDIO_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "audio")


def _play_audio_file(filename: str):
    """
    Play an audio file (.mp3 / .wav) asynchronously via Windows MCI.
    Thread-safe and non-blocking.
    """
    path = os.path.abspath(os.path.join(AUDIO_DIR, filename))
    if not os.path.exists(path):
        log.warning("Audio file not found: %s", path)
        return

    if platform.system() == "Windows":
        try:
            alias = f"vox_{int(time.time() * 1000) % 100000}"
            # Close any previous instance
            ctypes.windll.winmm.mciSendStringW(f'close {alias}', None, 0, 0)
            # Open and play
            res = ctypes.windll.winmm.mciSendStringW(f'open "{path}" type mpegvideo alias {alias}', None, 0, 0)
            if res == 0:
                ctypes.windll.winmm.mciSendStringW(f'play {alias} from 0', None, 0, 0)
                # Let it play in background, close after 4 seconds
                def _cleanup():
                    time.sleep(4.0)
                    try:
                        ctypes.windll.winmm.mciSendStringW(f'close {alias}', None, 0, 0)
                    except Exception:
                        pass
                threading.Thread(target=_cleanup, daemon=True).start()
                return
        except Exception as exc:
            log.warning("Windows MCI audio error for %s: %s", filename, exc)


class VoiceFeedback:
    """
    High-fidelity Marathi Female Voice Feedback Engine.
    Tone: Warm, polite, respectful, Maharashtra cooperative banking announcement style.
    """

    def __init__(self, rate: int = 145, volume: float = 1.0):
        self._lock = threading.Lock()
        os.makedirs(AUDIO_DIR, exist_ok=True)

    @property
    def enabled(self) -> bool:
        return True

    def play_sound(self, filename: str):
        """Dispatches audio clip playback in a background daemon thread."""
        t = threading.Thread(target=_play_audio_file, args=(filename,), daemon=True)
        t.start()

    # ── Official Marathi Female Announcements ────────────────────────────────

    def scan_prompt(self):
        """
        Played when fingerprint scanner is activated:
        'कृपया आपले फिंगरप्रिंट नोंदवा.'
        """
        log.info("voice.scan_prompt → 'कृपया आपले फिंगरप्रिंट नोंदवा.'")
        self.play_sound("scan_prompt.mp3")

    def scan_repeat(self):
        """
        Played if no fingerprint is detected within 5 seconds:
        'कृपया आपले फिंगरप्रिंट पुन्हा नोंदवा.'
        """
        log.info("voice.scan_repeat → 'कृपया आपले फिंगरप्रिंट पुन्हा नोंदवा.'")
        self.play_sound("scan_repeat.mp3")

    def payment_success(self, customer_name: str = None, amount: float = None):
        """
        Played upon successful biometric verification / payment:
        'आपला फिंगरप्रिंट यशस्वीरित्या पडताळण्यात आला आहे.'
        """
        log.info("voice.payment_success → 'आपला फिंगरप्रिंट यशस्वीरित्या पडताळण्यात आला आहे.'")
        self.play_sound("verification_success.mp3")

    def not_recognized(self):
        """
        Played when fingerprint verification fails / mismatch:
        'फिंगरप्रिंट जुळला नाही. कृपया पुन्हा प्रयत्न करा.'
        """
        log.info("voice.not_recognized → 'फिंगरप्रिंट जुळला नाही. कृपया पुन्हा प्रयत्न करा.'")
        self.play_sound("verification_failed.mp3")

    def low_confidence(self):
        """
        Played when fingerprint scan is partial or unclear:
        'कृपया बोट मध्यभागी घट्ट ठेवा.'
        """
        log.info("voice.low_confidence → 'कृपया बोट मध्यभागी घट्ट ठेवा.'")
        self.play_sound("low_confidence.mp3")

    def sensor_error(self):
        """
        Played when hardware sensor is disconnected or communication fails:
        'स्कॅनर जोडलेला नाही. कृपया पुन्हा प्रयत्न करा.'
        """
        log.info("voice.sensor_error → 'स्कॅनर जोडलेला नाही. कृपया पुन्हा प्रयत्न करा.'")
        self.play_sound("sensor_error.mp3")

    def timeout(self):
        """
        Played on timeout:
        'फिंगरप्रिंट जुळला नाही. कृपया पुन्हा प्रयत्न करा.'
        """
        log.info("voice.timeout → 'फिंगरप्रिंट जुळला नाही. कृपया पुन्हा प्रयत्न करा.'")
        self.play_sound("verification_failed.mp3")

    def greet(self, customer_name: str):
        """Fallback greeting (silent or custom)."""
        pass
