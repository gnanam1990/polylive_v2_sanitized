"""
Get current 1HR Bitcoin market URLs for Polymarket
"""
import datetime
import pytz

def generate_polymarket_url(target_time_utc):
    """
    Generate Polymarket event URL for Bitcoin 1HR market.
    """
    # Convert to Eastern Time for slug
    et = pytz.timezone('US/Eastern')
    target_et = target_time_utc.astimezone(et)
    
    month = target_et.strftime('%B').lower()
    day = target_et.day
    hour = target_et.hour
    
    # Format hour (e.g., 1pm, 12am)
    if hour == 0:
        hour_str = "12am"
    elif hour < 12:
        hour_str = f"{hour}am"
    elif hour == 12:
        hour_str = "12pm"
    else:
        hour_str = f"{hour - 12}pm"
    
    slug = f"bitcoin-up-or-down-{month}-{day}-{hour_str}-et"
    return f"https://polymarket.com/event/{slug}"

def get_current_market_urls():
    """
    Returns a dictionary with the current active market URL for Polymarket.
    'Current' is the market for the current hour.
    """
    now = datetime.datetime.now(pytz.utc)
    
    # Target time is the current full hour
    target_time = now.replace(minute=0, second=0, microsecond=0)
    
    polymarket_url = generate_polymarket_url(target_time)
    
    return {
        "polymarket": polymarket_url,
        "target_time_utc": target_time,
        "target_time_et": target_time.astimezone(pytz.timezone('US/Eastern'))
    }

if __name__ == "__main__":
    urls = get_current_market_urls()
    
    print(f"Current Time (UTC): {datetime.datetime.now(pytz.utc)}")
    print(f"Target Market Time (ET): {urls['target_time_et']}")
    print("-" * 50)
    print(f"Polymarket: {urls['polymarket']}")
