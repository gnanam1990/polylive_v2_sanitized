"""
Fetch current Polymarket BTC market data
With manual market configuration support
Refactored for Phase 3: Uses ORJSON and HTTPX
"""
import httpx
import orjson
import datetime
import pytz
import os
import random
import json # Fallback for complex object dumps if needed
from dotenv import load_dotenv
from shared_types import TradeData

# Load environment variables
load_dotenv()

# Configuration
POLYMARKET_EVENTS_URL = "https://gamma-api.polymarket.com/events"
POLYMARKET_MARKETS_URL = "https://gamma-api.polymarket.com/markets"
CLOB_API_URL = "https://clob.polymarket.com/book"
BINANCE_PRICE_URL = "https://api.binance.com/api/v3/ticker/price"
BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
CLOB_TRADES_URL = "https://clob.polymarket.com/trades"
SYMBOL = "BTCUSDT"

def get_clob_price(token_id):
    """Get best ask price from CLOB order book."""
    try:
        # Use httpx for synchronous requests (to keep logic simple for now)
        # In a full async engine we would await this. 
        # Since Data Engine polls in a loop, synchronous httpx is fine or we use Client.
        with httpx.Client() as client:
            response = client.get(CLOB_API_URL, params={"token_id": token_id}, timeout=10)
            response.raise_for_status()
            data = orjson.loads(response.content)
            
            bids = data.get('bids', [])
            asks = data.get('asks', [])
            
            best_bid = max([float(b['price']) for b in bids]) if bids else 0.0
            best_ask = min([float(a['price']) for a in asks]) if asks else 0.0
            
            if best_bid > 0 and best_ask > 0:
                return (best_bid + best_ask) / 2
            elif best_ask > 0:
                return best_ask
            elif best_bid > 0:
                return best_bid
            return 0.0
    except Exception as e:
        print(f"Error getting CLOB price: {e}")
        return 0.0

def find_active_btc_market():
    """Find any active BTC market on Polymarket."""
    try:
        with httpx.Client() as client:
            # Try gamma markets endpoint
            response = client.get(
                POLYMARKET_MARKETS_URL, 
                params={"active": "true", "closed": "false", "limit": 500},
                timeout=10
            )
            response.raise_for_status()
            markets = orjson.loads(response.content)
        
        
        # Search for BTC markets
        for m in markets:
            question = m.get('question', '').lower()
            if ('bitcoin' in question or 'btc' in question) and len(m.get('clobTokenIds', '[]')) >= 2:
                # Parse token IDs and outcomes
                clob_ids = m.get('clobTokenIds', '[]')
                if isinstance(clob_ids, str):
                    clob_ids = orjson.loads(clob_ids)
                
                outcomes = m.get('outcomes', '[]')
                if isinstance(outcomes, str):
                    outcomes = orjson.loads(outcomes)
                
                if len(clob_ids) >= 2 and len(outcomes) >= 2:
                    return {
                        'question': m.get('question', ''),
                        'slug': m.get('slug', ''),
                        'condition_id': m.get('conditionId', ''),
                        'token_ids': clob_ids,
                        'outcomes': outcomes,
                        'end_date': m.get('endDate', '')
                    }
        
        return None
    except Exception as e:
        print(f"Error finding market: {e}")
        return None

def get_binance_current_price():
    """Get current BTC price from Binance."""
    try:
        with httpx.Client() as client:
            response = client.get(BINANCE_PRICE_URL, params={"symbol": SYMBOL}, timeout=10)
            response.raise_for_status()
            data = orjson.loads(response.content)
            return float(data["price"]), None
    except Exception as e:
        return None, str(e)

def get_binance_open_price(target_time_utc):
    """Get BTC opening price for the specified hour."""
    try:
        timestamp_ms = int(target_time_utc.timestamp() * 1000)
        params = {
            "symbol": SYMBOL,
            "interval": "1h",
            "startTime": timestamp_ms,
            "limit": 1
        }
        with httpx.Client() as client:
            response = client.get(BINANCE_KLINES_URL, params=params, timeout=10)
            response.raise_for_status()
            data = orjson.loads(response.content)
        
        if not data:
            return None, "Candle not found" # orjson loads returns python obj

        
        open_price = float(data[0][1])
        return open_price, None
    except Exception as e:
        return None, str(e)

def get_recent_trades(token_id: str):
    """Fetch recent trades from CLOB for Micro-Alpha analysis."""
    try:
        with httpx.Client() as client:
            # Polymarket CLOB Trades endpoint
            response = client.get(
                CLOB_TRADES_URL, 
                params={"asset_id": token_id, "limit": 20},
                timeout=5
            )
            if response.status_code == 200:
                raw_trades = orjson.loads(response.content)
                parsed_trades = []
                for t in raw_trades:
                    # CLOB trade format: {'price': '0.5', 'size': '10', 'side': 'BUY', ...}
                    parsed_trades.append(TradeData(
                        price=float(t.get('price', 0)),
                        size=float(t.get('size', 0)),
                        side=str(t.get('side', 'UNKNOWN')).upper(),
                        timestamp=datetime.datetime.now() # Simplify TS
                    ))
                return parsed_trades
    except Exception as e:
        pass
    return []

def generate_current_slug():
    """
    Generate the expected Polymarket slug for the current hourly market.
    Pattern: bitcoin-up-or-down-[month]-[day]-[hour][am/pm]-et
    Example: bitcoin-up-or-down-january-5-2pm-et
    """
    try:
        # Polymarket uses Eastern Time (ET)
        et_tz = pytz.timezone('US/Eastern')
        now_et = datetime.datetime.now(et_tz)
        
        # We want the market expiring at the start of the Next hour?
        # Or the current hour window? 
        # Based on findings: "January 5, 2AM ET" usually usually refers to the expiry or start.
        # Evidence shows "2AM ET" market exists at 2:30 AM. So it refers to the Start Time.
        # So if it is 2:30 AM, we want the "2am" slug.
        
        # Start of current hour
        start_time = now_et.replace(minute=0, second=0, microsecond=0)
        
        # Expiry is next hour
        expiry_time = start_time + datetime.timedelta(hours=1)
        
        # Format parts using START time
        month = start_time.strftime("%B").lower()  # january
        day = start_time.day                       # 5
        
        # Hour formatting: '2pm'
        hour_num = int(start_time.strftime("%I"))  # 2
        am_pm = start_time.strftime("%p").lower()  # pm
        hour_str = f"{hour_num}{am_pm}"
        
        slug = f"bitcoin-up-or-down-{month}-{day}-{hour_str}-et"
        return slug, expiry_time
        
    except Exception as e:
        print(f"Error generating slug: {e}")
        return None, None

def fetch_polymarket_data_struct():
    """
    Fetches Polymarket BTC market data dynamically.
    Automatically finds the correct hourly market based on time.
    """
    try:
        # 1. Generate the expected slug for right now
        target_slug, target_expiry = generate_current_slug()
        market_found = None
        
        if target_slug:
            print(f"Looking for market slug: {target_slug}")
            try:
                # Try to fetch via event slug using query param (path param returns 422)
                with httpx.Client() as client:
                    response = client.get(POLYMARKET_EVENTS_URL, params={"slug": target_slug}, timeout=5)
                    
                    if response.status_code == 200:
                        events = orjson.loads(response.content)
                        if events and isinstance(events, list):
                            event = events[0]
                            markets = event.get('markets', [])
                            if markets:
                                m = markets[0]
                                clob_ids = m.get('clobTokenIds', '[]')
                                if isinstance(clob_ids, str): clob_ids = orjson.loads(clob_ids)
                                outcomes = m.get('outcomes', '[]')
                                if isinstance(outcomes, str): outcomes = orjson.loads(outcomes)
                            
                            market_found = {
                                'question': m.get('question', ''),
                                'slug': event.get('slug', ''),
                                'token_ids': clob_ids,
                                'outcomes': outcomes,
                                'target_time_utc': m.get('endDate') # Use endDate from API if available
                            }
            except Exception as e:
                print(f"Error fetching specific slug: {e}")

        # 2. If dynamic lookup failed, try a fallback search
        if not market_found:
            market_found = find_active_btc_market()

        if market_found:
            # Get prices for each token
            prices = {}
            for i, outcome in enumerate(market_found['outcomes']):
                if i < len(market_found['token_ids']):
                    token_id = market_found['token_ids'][i]
                    price = get_clob_price(token_id)
                    prices[outcome] = price
            
            # Get Reference Data from Binance
            current_price, _ = get_binance_current_price()
            now = datetime.datetime.now(pytz.utc)
            
            # Use found expiry or calculate next hour
            if market_found.get('target_time_utc'):
                 if isinstance(market_found['target_time_utc'], str):
                     try:
                        expiry_time = datetime.datetime.fromisoformat(market_found['target_time_utc'].replace('Z', '+00:00'))
                     except:
                        expiry_time = target_expiry.astimezone(pytz.utc) if target_expiry else (now + datetime.timedelta(hours=1))
                 else:
                     expiry_time = market_found['target_time_utc']
            else:
                 expiry_time = target_expiry.astimezone(pytz.utc) if target_expiry else (now + datetime.timedelta(hours=1))

            # Approximate strike price logic if not explicitly in data
            # Typically strike is the Open price of the hour.
            # We'll use Binance Open for the current hour as a proxy.
            strike_hour = expiry_time - datetime.timedelta(hours=1)
            strike_price, _ = get_binance_open_price(strike_hour)
            
            strike_price, _ = get_binance_open_price(strike_hour)
            
            # Fetch recent trades for Micro-Alpha (Phase 2)
            # We'll fetch trades for the "favorite" token or just the first one found
            recent_trades = []
            if market_found.get('token_ids'):
                # Try getting trades for the first token ID (usually Up or Down)
                # In real HFT we'd get both, but sampling one is enough for "flow" proxy
                 recent_trades = get_recent_trades(market_found['token_ids'][0])

            return {
                "price_to_beat": strike_price or (current_price),
                "current_price": current_price,
                "prices": prices,
                "slug": market_found['slug'],
                "question": market_found['question'],
                "target_time_utc": expiry_time,
                "token_ids": market_found['token_ids'],
                "outcomes": market_found['outcomes'],
                "recent_trades": recent_trades,
                "is_demo": False
            }, None
        
        # 3. Fallback to Demo Data (only if absolutely nothing found)
        # ... existing demo data logic ...
        now = datetime.datetime.now(pytz.utc)
        current_price, _ = get_binance_current_price()
        next_hour = now.replace(minute=0, second=0, microsecond=0) + datetime.timedelta(hours=1)
        current_hour = now.replace(minute=0, second=0, microsecond=0)
        strike, _ = get_binance_open_price(current_hour)
        
        # Calculate realistic demo prices
        if current_price and strike:
            price_change = (current_price - strike) / strike
            if price_change > 0.002: up_prob = min(0.85, 0.55 + price_change * 10)
            elif price_change < -0.002: up_prob = max(0.15, 0.45 + price_change * 10)
            else: up_prob = 0.50 + random.uniform(-0.05, 0.05)
        else:
            up_prob = random.uniform(0.45, 0.55)
        
        return {
            "price_to_beat": strike or 92000,
            "current_price": current_price or 92500,
            "prices": {"Up": round(up_prob, 3), "Down": round(1 - up_prob, 3)},
            "slug": "demo-btc-1hr-market",
            "question": "[DEMO - SEARCHING] Waiting for hourly market...",
            "target_time_utc": next_hour,
            "token_ids": ["demo_up", "demo_down"],
            "outcomes": ["Up", "Down"],
            "is_demo": True
        }, None
        
    except Exception as e:
        return None, str(e)

def main():
    """Test the market fetching."""
    print("Testing market fetch...")
    data, err = fetch_polymarket_data_struct()
    
    if err:
        print(f"Error: {err}")
        return
    
    print(f"\nMarket: {data.get('question', data.get('slug', 'Unknown'))}")
    print(f"Demo Mode: {data.get('is_demo', 'Unknown')}")
    print(f"Strike Price: ${data['price_to_beat']:,.2f}" if data['price_to_beat'] else "Strike: N/A")
    print(f"Current BTC: ${data['current_price']:,.2f}" if data['current_price'] else "BTC: N/A")
    print(f"Expiry: {data['target_time_utc']}")
    print(f"\nToken Prices:")
    for outcome, price in data['prices'].items():
        print(f"  {outcome}: ${price:.4f}")

if __name__ == "__main__":
    main()
