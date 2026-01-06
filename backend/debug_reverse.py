"""Debug: Reverse engineer slug from Token ID"""
import requests
import json

token_id = "47617879422547846494692032394139453604442873371472950683178836678739577640541"

print(f"Checking Token ID: {token_id}")

# 1. Try finding market by token ID in Gamma API
try:
    # Gamma doesn't document a direct token lookup, but let's try searching markets
    # Searching markets list and filtering client side (expensive but reliable for debug)
    response = requests.get('https://gamma-api.polymarket.com/markets', 
                           params={"clobTokenIds": token_id})
    
    if response.status_code == 200:
        markets = response.json()
        if markets:
            print("Found via clobTokenIds param!")
            print(json.dumps(markets[0], indent=2))
        else:
            print("Not found via clobTokenIds param")
    else:
        print(f"Error {response.status_code}")

except Exception as e:
    print(f"Error: {e}")

# 2. Try the event slug I found directly (why 422?)
slug = "bitcoin-up-or-down-january-5-2am-et"
print(f"\nChecking slug: {slug}")
try:
    r = requests.get(f'https://gamma-api.polymarket.com/events/{slug}')
    print(f"Status: {r.status_code}")
    print(r.text[:500])
except Exception as e:
    print(e)
