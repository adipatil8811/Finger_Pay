"""
Janhit Gramin Bigarsheti Sahakari Patsanstha Marya, Yermala
जनहित ग्रामीण बिगरशेती सहकारी पतसंस्था मर्या. येरमाळा
==================================================================
Global Real-Time Balance Synchronization & Event Bus
==================================================================
Provides an application-wide event bus and unified API for real-time
balance updates, passbook ledger synchronization, and dashboard refreshes.
"""

from PyQt5.QtCore import QObject, pyqtSignal


class BalanceEventBus(QObject):
    """
    Application-wide singleton event bus.
    Emits signals whenever a balance is updated (debit, credit, transfer, top-up, withdrawal, merchant payment).
    """
    # balance_updated: (customer_id_or_mobile, transaction_details_dict)
    balance_updated = pyqtSignal(object, object)

    # transaction_recorded: (transaction_details_dict)
    transaction_recorded = pyqtSignal(object)

    # global_refresh_requested: ()
    global_refresh_requested = pyqtSignal()


# Singleton instance
balance_bus = BalanceEventBus()


def notify_balance_updated(customer_id=None, details=None):
    """Notify all UI components across the application that balances have changed."""
    try:
        balance_bus.balance_updated.emit(customer_id, details or {})
        balance_bus.global_refresh_requested.emit()
    except Exception as e:
        print(f"[BalanceBus] notify_balance_updated notice: {e}")


def notify_transaction_recorded(txn_data=None):
    """Notify all UI components that a new transaction was committed."""
    try:
        balance_bus.transaction_recorded.emit(txn_data or {})
        balance_bus.global_refresh_requested.emit()
    except Exception as e:
        print(f"[BalanceBus] notify_transaction_recorded notice: {e}")
