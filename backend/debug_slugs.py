"""Debug: Find the correct slug pattern for current/next hour"""
import requests
import datetime
import pytz

et_tz = pytz.timezone('US/Eastern')
now_et = datetime.datetime.now(et_tz)
print(f"Current ET time: {now_et}")

# Targets: 2AM, 3AM, 4AM
targets = [
    now_et.replace(minute=0, second=0, microsecond=0) + datetime.timedelta(hours=h) 
    for h in [0, 1, 2]
]

print("\nTesting slugs:")
for t in targets:
    month = t.strftime("%B").lower()
    day = t.day
    hour_num = int(t.strftime("%I"))
    am_pm = t.strftime("%p").lower()
    
    # Variations
    slugs = [
        f"bitcoin-up-or-down-{month}-{day}-{hour_num}{am_pm}-et", # 3am-et
        f"bitcoin-up-or-down-{month}-{day}-{hour_num}-{am_pm}-et", # 3-am-et
        f"bitcoin-up-or-down-{month}-{day:02d}-{hour_num}{am_pm}-et", # 05-3am-et
        f"bitcoin-above-on-{month}-{day}", # fallback pattern
        f"bitcoin-price-on-{month}-{day}"
    ]
    
    for s in slugs:
        try:
            r = requests.get(f'https://gamma-api.polymarket.com/events/{s}')
            if r.status_code == 200:
                print(f"  [FOUND] {s}")
                print(f"    Title: {r.json().get('title')}")
            else:
                print(f"  [404] {s}")
        except:
            print(f"  [ERR] {s}")
