import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from database.repositories.customer_repository import get_all_customers
from database.db import _customers, _save, _db, register_customer

su_custs = get_all_customers()
local_mobiles = [c.get('mobile') for c in _customers()]
for c in su_custs:
    if c.get('mobile') not in local_mobiles:
        print(f"Syncing {c.get('mobile')} to local DB")
        register_customer(c.get('name'), c.get('mobile'), c.get('email'), c.get('bank_name'), c.get('account_number'))
