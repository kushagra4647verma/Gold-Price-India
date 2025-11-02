#!/usr/bin/env python3
"""
Simple Gold Price API - Surat Edition 🇮🇳
Fetch 24K gold price from Groww Surat page
Caches price daily at 8:00 AM IST
"""

from flask import Flask, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime, time
from threading import Thread, Lock
import time as time_module
import pytz

app = Flask(__name__)
CORS(app) 

class GoldPriceCache:
    def __init__(self):
        self.price_24k = None
        self.last_fetch_date = None
        self.fetch_time = time(8, 0)  # 8:00 AM
        self.timezone = pytz.timezone('Asia/Kolkata')
        self.lock = Lock()
        self.error_message = None
        
    def should_fetch(self):
        """Check if we need to fetch new price"""
        now = datetime.now(self.timezone)
        
        # If never fetched, fetch now
        if self.last_fetch_date is None:
            return True
            
        # If it's a new day and past 8 AM, fetch
        if now.date() > self.last_fetch_date:
            if now.time() >= self.fetch_time:
                return True
                
        return False
    
    def get_price(self):
        """Get cached price or fetch if needed"""
        with self.lock:
            if self.should_fetch():
                self._fetch_and_cache()
            
            if self.price_24k is None:
                return None, self.error_message or "No price data available"
                
            return self.price_24k, None
    
    def _fetch_and_cache(self):
        """Internal method to fetch and cache price"""
        print(f"\n[{datetime.now(self.timezone)}] Fetching fresh gold price...")
        price, error = fetch_24k_price_surat()
        
        if error:
            print(f"❌ Error fetching price: {error}")
            self.error_message = error
            # Keep old price if fetch fails
        else:
            self.price_24k = price
            self.last_fetch_date = datetime.now(self.timezone).date()
            self.error_message = None
            print(f"✅ Price updated: ₹{price:.2f}/gram")
            print(f"   Next update: Tomorrow at 8:00 AM")

# Global cache instance
price_cache = GoldPriceCache()

# ============================================
# BACKGROUND SCHEDULER
# ============================================

def schedule_daily_fetch():
    """Background thread to check and fetch price at 8 AM daily"""
    while True:
        try:
            now = datetime.now(price_cache.timezone)
            target = datetime.combine(now.date(), price_cache.fetch_time)
            target = price_cache.timezone.localize(target)
            
            # If we missed 8 AM today, target tomorrow
            if now >= target:
                target = target.replace(day=target.day + 1)
            
            # Calculate seconds until next 8 AM
            sleep_seconds = (target - now).total_seconds()
            
            print(f"\n⏰ Next price update scheduled for: {target}")
            print(f"   Sleeping for {sleep_seconds/3600:.1f} hours...")
            
            time_module.sleep(sleep_seconds)
            
            # Fetch new price
            price_cache.get_price()
            
        except Exception as e:
            print(f"❌ Scheduler error: {e}")
            time_module.sleep(300)  # Sleep 5 min on error

# ============================================
# WEB SCRAPING
# ============================================

def fetch_24k_price_surat():
    """
    Fetch 24K gold price (per gram) from Groww Surat page
    Returns: (price, error)
    """
    url = "https://groww.in/gold-rates/gold-rate-today-in-surat"
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        # Look for element with ₹ inside and numeric content
        text = soup.get_text(" ", strip=True)
        matches = re.findall(r'₹\s?([\d,]+\.?\d*)', text)

        # Choose a realistic per gram gold price
        for m in matches:
            price = float(m.replace(",", ""))
            if 5000 < price < 20000:
                return price, None

        # Fallback: try to find elements with class "bodyLargeHeavy"
        spans = soup.find_all("span", class_="bodyLargeHeavy")
        for s in spans:
            txt = s.get_text(strip=True)
            if "₹" in txt or re.search(r'\d', txt):
                match = re.search(r'₹?\s?([\d,]+\.?\d*)', txt)
                if match:
                    price = float(match.group(1).replace(",", ""))
                    if 5000 < price < 20000:
                        return price, None

        return None, "Could not locate valid 24K price on Groww Surat page"

    except requests.exceptions.Timeout:
        return None, "Request timeout"
    except requests.exceptions.RequestException as e:
        return None, f"Network error: {str(e)}"
    except Exception as e:
        return None, f"Parsing error: {str(e)}"

# ============================================
# API ROUTES
# ============================================

@app.route('/api/gold/24k')
def get_24k_only():
    price_24k, error = price_cache.get_price()
    if error:
        return jsonify({'success': False, 'error': error}), 500
    return jsonify({
        'success': True,
        'city': 'Surat',
        'price': round(price_24k, 2),
        'unit': 'INR per gram',
        'date': price_cache.last_fetch_date.isoformat()
    })
@app.route('/')
def home():
    return jsonify({
        'message': '🏙️ Gold Price API - Surat 🇮🇳',
        'endpoints': ['/api/gold/24k'],
        'note': 'Use /api/gold/24k to get the latest 24K gold rate for Surat'
    })

def start_background_tasks():
    print("\n🔄 Fetching initial price...")
    price_cache.get_price()
    scheduler_thread = Thread(target=schedule_daily_fetch, daemon=True)
    scheduler_thread.start()
    print("✅ Background scheduler started")

start_background_tasks()
