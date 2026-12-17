"""
FingerPay - Utility Helpers
API calls and misc utilities.
"""

import urllib.request
import json
import random
import string
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# OTP storage (in-memory for now, could be stored in database)
_otp_store = {}


def fetch_product_from_api(barcode: str) -> dict | None:
    """
    Fetch product info from Open Food Facts API.
    Returns dict with name, brand, from_api=True if found.
    Returns None if not found or error.
    """
    if not barcode or not barcode.strip():
        print(f"Invalid barcode: {barcode}")
        return None
    
    barcode = barcode.strip()
    
    # Standard browser User-Agent that API will accept
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    
    try:
        # Try using requests library if available for better reliability
        try:
            import requests
            url = f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
            response = requests.get(url, headers=headers, timeout=8)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == 1 or "product" in data:
                    product = data.get("product", {})
                    name = (
                        product.get("product_name")
                        or product.get("product_name_en")
                        or product.get("abbreviated_product_name")
                        or ""
                    )
                    brand = product.get("brands", "") or product.get("brand", "")
                    if name:
                        full_name = f"{brand} {name}".strip() if brand else name
                        # Try to extract price from product data
                        price = 0.0
                        if "price" in product:
                            try:
                                price = float(product.get("price", 0))
                            except (ValueError, TypeError):
                                price = 0.0
                        
                        gst = 5.0
                        return {
                            "barcode": barcode,
                            "name": full_name,
                            "price": price,
                            "gst": gst,
                            "from_api": True,
                        }
            elif response.status_code == 404:
                print(f"Product not found in API for barcode: {barcode}")
            return None
        except ImportError:
            # Fallback to urllib if requests not available
            pass
        
        # Fallback implementation using urllib
        url = f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
        req = urllib.request.Request(url, headers=headers)
        
        # Create SSL context to handle certificate issues
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            
            if data.get("status") == 1 or "product" in data:
                product = data.get("product", {})
                name = (
                    product.get("product_name")
                    or product.get("product_name_en")
                    or product.get("abbreviated_product_name")
                    or ""
                )
                brand = product.get("brands", "") or product.get("brand", "")
                if name:
                    full_name = f"{brand} {name}".strip() if brand else name
                    # Try to extract price from product data
                    price = 0.0
                    if "price" in product:
                        try:
                            price = float(product.get("price", 0))
                        except (ValueError, TypeError):
                            price = 0.0
                    
                    gst = 5.0
                    return {
                        "barcode": barcode,
                        "name": full_name,
                        "price": price,
                        "gst": gst,
                        "from_api": True,
                    }
        return None
        
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"Product not found in API for barcode: {barcode}")
        elif e.code == 403:
            print(f"API access denied for {barcode} - may need authentication")
        else:
            print(f"API HTTP error: {e.code} for {barcode}")
    except urllib.error.URLError as e:
        print(f"API connection error: {e.reason} for {barcode}")
    except json.JSONDecodeError as e:
        print(f"JSON decode error from API: {e} for {barcode}")
    except Exception as e:
        print(f"API lookup failed for {barcode}: {type(e).__name__} - {e}")

    return None


def generate_otp(otp_type: str = "payment") -> str:
    """
    Generate a 6-digit OTP and store it for verification.
    
    Args:
        otp_type: Type of OTP (e.g., "payment", "login")
    
    Returns:
        Generated OTP as string
    """
    otp = "".join(random.choices(string.digits, k=6))
    _otp_store[otp_type] = otp
    print(f"Generated OTP for {otp_type}: {otp}")
    return otp


def verify_otp(entered_otp: str, otp_type: str = "payment") -> bool:
    """
    Verify the entered OTP against stored OTP.
    
    Args:
        entered_otp: OTP entered by user
        otp_type: Type of OTP to verify
    
    Returns:
        True if OTP is correct, False otherwise
    """
    stored_otp = _otp_store.get(otp_type)
    if stored_otp and stored_otp == entered_otp:
        del _otp_store[otp_type]  # Clear OTP after verification
        return True
    return False


def send_otp_email(email: str, otp: str) -> bool:
    """
    Send OTP to email address (simulated).
    
    Args:
        email: Recipient email address
        otp: OTP to send
    
    Returns:
        True if email would be sent successfully
    """
    try:
        print(f"[SIMULATION] Sending OTP {otp} to {email}")
        # In production, integrate with actual email service
        # For now, just log it
        return True
    except Exception as e:
        print(f"Error sending email: {e}")
        return False


def simulate_fingerprint_scan() -> bool:
    """
    Simulate fingerprint scan verification.
    
    Returns:
        True if fingerprint scan is successful (simulated)
    """
    # Simulate 90% success rate for fingerprint scan
    success = random.random() < 0.9
    if success:
        print("Fingerprint scan: SUCCESS")
    else:
        print("Fingerprint scan: FAILED - Please try again")
    return success
