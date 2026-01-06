"""Debug: Find the hourly BTC markets using the crypto category"""
import requests
import json

# The event slug from the screenshot: bitcoin-up-or-down-january-5-2-3am-et
# Let's try to find the correct slug pattern

print("Searching for Bitcoin Up or Down markets...")

# Try the event slug directly
test_slugs = [
    "bitcoin-up-or-down",
    "bitcoin-up-or-down-january-5",
    "btc-up-or-down",
    "bitcoin-above-on-january-5",
    "bitcoin-price-on-january-5"
]

for slug in test_slugs:
    try:
        response = requests.get(f'https://gamma-api.polymarket.com/events/{slug}')
        if response.status_code == 200:
            event = response.json()
            print(f"\n✓ Found: {slug}")
            print(f"  Title: {event.get('title', '')}")
            markets = event.get('markets', [])
            for m in markets[:2]:
                print(f"  Market: {m.get('question', '')[:50]}")
                
                outcomes = m.get('outcomes', '[]')
                if isinstance(outcomes, str):
                    outcomes = json.loads(outcomes)
                clob_ids = m.get('clobTokenIds', '[]')
                if isinstance(clob_ids, str):
                    clob_ids = json.loads(clob_ids)
                    
                for i, tid in enumerate(clob_ids[:2]):
                    try:
                        book = requests.get(f'https://clob.polymarket.com/book?token_id={tid}').json()
                        bids = book.get('bids', [])
                        asks = book.get('asks', [])
                        best_bid = max([float(b['price']) for b in bids]) if bids else 0
                        best_ask = min([float(a['price']) for a in asks]) if asks else 0
                        outcome = outcomes[i] if i < len(outcomes) else f"Token{i}"
                        print(f"    {outcome}: bid=${best_bid:.2f}, ask=${best_ask:.2f}")
                    except:
                        pass
        else:
            print(f"✗ {slug}: {response.status_code}")
    except Exception as e:
        print(f"✗ {slug}: Error - {e}")

# Search gamma with specific queries
print("\n\nSearching gamma API for 'up or down' markets...")
response = requests.get('https://gamma-api.polymarket.com/events', 
                       params={"active": "true", "closed": "false", "limit": 100})
events = response.json()

updown = [e for e in events if 'up or down' in e.get('title', '').lower() or 
                               'up/down' in e.get('title', '').lower() or
                               'updown' in e.get('slug', '').lower()]
print(f"Found {len(updown)} 'up or down' events")
for e in updown[:3]:
    print(f"  - {e.get('title', '')[:60]}")
    print(f"    Slug: {e.get('slug', '')}")
