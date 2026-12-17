"""
FingerPay – Razorpay Checkout Dialog
======================================
A PyQt5 QDialog that embeds a QWebEngineView and renders the official
Razorpay JS checkout script inside the desktop application.

Flow
----
1. Caller creates an order via RazorpayClient.create_order().
2. Caller opens this dialog, passing the order dict + customer info.
3. The dialog renders a minimal HTML page that calls razorpay.open().
4. On payment.success → emits payment_success signal → dialog accepts.
5. On payment.failed / modal dismiss → emits payment_failed signal → dialog rejects.

Signals
-------
    payment_success(payment_id: str, order_id: str, signature: str)
    payment_failed(reason: str)

Example
-------
    rz     = RazorpayClient()
    order  = rz.create_order(amount=grand_total, receipt_id=invoice_num)
    dlg    = RazorpayCheckoutDialog(
                 order=order, customer=customer_dict,
                 key_id=rz.key_id, merchant_name="FingerPay Store",
                 parent=self
             )
    dlg.payment_success.connect(handle_success)
    dlg.payment_failed.connect(handle_failure)
    dlg.exec_()
"""

import json
import logging
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout
from PyQt5.QtCore    import Qt, pyqtSignal, QUrl, QObject, pyqtSlot
from PyQt5.QtGui     import QFont

log = logging.getLogger("fingerpay.checkout")

# ─────────────────────────────────────────────────────────────────────────────
# Try importing QWebEngineView.  If not installed fall back to a mock that
# opens the Razorpay payment link in the system browser instead.
# ─────────────────────────────────────────────────────────────────────────────
try:
    from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEnginePage
    from PyQt5.QtWebChannel       import QWebChannel
    _WEB_ENGINE_AVAILABLE = True
    log.info("QWebEngineView available — using embedded checkout.")
except ImportError:
    _WEB_ENGINE_AVAILABLE = False
    log.warning(
        "PyQtWebEngine not installed. "
        "Falling back to mock-success dialog. "
        "Run: pip install PyQtWebEngine"
    )


# ─────────────────────────────────────────────────────────────────────────────
# JavaScript ↔ Python bridge (registered with QWebChannel)
# ─────────────────────────────────────────────────────────────────────────────
class _PaymentBridge(QObject):
    """Exposed to JS as window.pyBridge — receives success / failure callbacks."""

    success_received = pyqtSignal(str, str, str)   # payment_id, order_id, signature
    failure_received = pyqtSignal(str)              # reason string

    @pyqtSlot(str, str, str)
    def onSuccess(self, payment_id: str, order_id: str, signature: str):
        log.info("JS→Python success: payment_id=%s order_id=%s", payment_id, order_id)
        self.success_received.emit(payment_id, order_id, signature)

    @pyqtSlot(str)
    def onFailure(self, reason: str):
        log.warning("JS→Python failure: %s", reason)
        self.failure_received.emit(reason)


# ─────────────────────────────────────────────────────────────────────────────
# Checkout HTML template
# ─────────────────────────────────────────────────────────────────────────────
_CHECKOUT_HTML = """\
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8"/>
<title>FingerPay Checkout</title>
<style>
  body {{
    margin:0; padding:0;
    background:#0f172a;
    display:flex; align-items:center; justify-content:center;
    height:100vh;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    color:#e2e8f0;
  }}
  .loader {{
    text-align:center;
  }}
  .loader h2 {{ color:#60a5fa; margin-bottom:8px; }}
  .loader p  {{ color:#94a3b8; font-size:13px; }}
  .spinner {{
    width:48px; height:48px; border:4px solid #334155;
    border-top:4px solid #3b82f6; border-radius:50%;
    animation: spin 0.9s linear infinite; margin: 24px auto;
  }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
</style>
</head>
<body>
<div class="loader">
  <h2>💳 Opening Razorpay Checkout…</h2>
  <div class="spinner"></div>
  <p>Secure payment powered by Razorpay</p>
</div>

<!-- Razorpay Checkout Script -->
<script src="https://checkout.razorpay.com/v1/checkout.js"></script>

<!-- Qt WebChannel bridge -->
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>

<script>
var pyBridge = null;

// Initialize the QWebChannel bridge
new QWebChannel(qt.webChannelTransport, function(channel) {{
    pyBridge = channel.objects.pyBridge;
    openRazorpay();
}});

function openRazorpay() {{
    var options = {{
        "key":         "{key_id}",
        "amount":      {amount_paise},
        "currency":    "INR",
        "name":        "{merchant_name}",
        "description": "Fingerprint Verified Payment",
        "order_id":    "{order_id}",
        "prefill": {{
            "name":    "{customer_name}",
            "email":   "{customer_email}",
            "contact": "{customer_mobile}"
        }},
        "theme": {{
            "color": "#3b82f6"
        }},
        "modal": {{
            "ondismiss": function() {{
                if (pyBridge) pyBridge.onFailure("Payment cancelled by user.");
            }}
        }},
        "handler": function(response) {{
            if (pyBridge) {{
                pyBridge.onSuccess(
                    response.razorpay_payment_id,
                    response.razorpay_order_id,
                    response.razorpay_signature
                );
            }}
        }}
    }};

    var rzp = new Razorpay(options);
    rzp.on("payment.failed", function(resp) {{
        if (pyBridge) pyBridge.onFailure(resp.error.description || "Payment failed.");
    }});
    rzp.open();
}}
</script>
</body>
</html>
"""


# ─────────────────────────────────────────────────────────────────────────────
# Dialog (embedded Razorpay)
# ─────────────────────────────────────────────────────────────────────────────
class RazorpayCheckoutDialog(QDialog):
    """
    Embedded Razorpay checkout dialog.

    Parameters
    ----------
    order         : dict returned by RazorpayClient.create_order()
    customer      : dict with keys: name, email, mobile
    key_id        : Razorpay public key (RAZORPAY_KEY_ID)
    merchant_name : Displayed in the Razorpay modal header
    parent        : Parent QWidget
    """

    payment_success = pyqtSignal(str, str, str)   # payment_id, order_id, signature
    payment_failed  = pyqtSignal(str)             # reason

    def __init__(
        self,
        order: dict,
        customer: dict,
        key_id: str,
        merchant_name: str = "FingerPay",
        parent=None,
    ):
        super().__init__(parent)
        self._order    = order
        self._customer = customer
        self._key_id   = key_id
        self._merchant = merchant_name

        self.setWindowTitle("💳  Razorpay Checkout — FingerPay")
        self.setModal(True)
        self.setMinimumSize(860, 640)

        if _WEB_ENGINE_AVAILABLE:
            self._build_webengine_ui()
        else:
            self._build_fallback_ui()

    # ── WebEngine path ────────────────────────────────────────────────────────

    def _build_webengine_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._view   = QWebEngineView()
        self._bridge = _PaymentBridge()
        self._channel = QWebChannel()
        self._channel.registerObject("pyBridge", self._bridge)
        self._view.page().setWebChannel(self._channel)

        # Wire bridge signals → dialog signals
        self._bridge.success_received.connect(self._on_js_success)
        self._bridge.failure_received.connect(self._on_js_failure)

        html = _CHECKOUT_HTML.format(
            key_id          = self._key_id,
            amount_paise    = self._order.get("amount", 0),
            order_id        = self._order.get("id", ""),
            merchant_name   = self._merchant,
            customer_name   = self._customer.get("name",   ""),
            customer_email  = self._customer.get("email",  ""),
            customer_mobile = self._customer.get("mobile", ""),
        )
        self._view.setHtml(html, QUrl("https://checkout.razorpay.com"))
        layout.addWidget(self._view)

    def _on_js_success(self, payment_id: str, order_id: str, signature: str):
        self.payment_success.emit(payment_id, order_id, signature)
        self.accept()

    def _on_js_failure(self, reason: str):
        self.payment_failed.emit(reason)
        self.reject()

    # ── Fallback path (no QWebEngineView installed) ───────────────────────────

    def _build_fallback_ui(self):
        """Shows a simple dialog explaining the missing dependency."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignCenter)

        icon = QLabel("⚠️")
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("font-size:48px;")
        layout.addWidget(icon)

        title = QLabel("PyQtWebEngine not installed")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size:18px; font-weight:700; color:#1a202c;")
        layout.addWidget(title)

        msg = QLabel(
            "To enable the embedded Razorpay checkout,\n"
            "run the following command and restart FingerPay:\n\n"
            "pip install PyQtWebEngine"
        )
        msg.setAlignment(Qt.AlignCenter)
        msg.setStyleSheet("font-size:13px; color:#4a5568;")
        layout.addWidget(msg)

        amount_inr = self._order.get("amount", 0) / 100
        order_info = QLabel(
            f"Order ID: {self._order.get('id','')}\n"
            f"Amount: ₹{amount_inr:.2f}"
        )
        order_info.setAlignment(Qt.AlignCenter)
        order_info.setStyleSheet(
            "font-size:13px; color:#2b6cb0; font-family:monospace;"
        )
        layout.addWidget(order_info)

        btn_row = QHBoxLayout()
        ok_btn = QPushButton("✅  Simulate Success (Demo)")
        ok_btn.setStyleSheet(
            "background:#38a169; color:white; border:none; border-radius:8px;"
            "padding:10px 24px; font-size:13px; font-weight:600;"
        )
        ok_btn.clicked.connect(self._simulate_success)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet(
            "background:#e2e8f0; color:#4a5568; border:none; border-radius:8px;"
            "padding:10px 24px; font-size:13px;"
        )
        cancel_btn.clicked.connect(self.reject)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

    def _simulate_success(self):
        """Emit a mock success so the full Supabase + invoice flow is exercised."""
        import time
        fake_pid = f"pay_MOCK_{int(time.time())}"
        fake_sig = "MOCK_SIGNATURE"
        self.payment_success.emit(fake_pid, self._order.get("id",""), fake_sig)
        self.accept()
