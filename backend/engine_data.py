"""
Data Engine (Process 1)
=======================
Responsible for fetching market data and pushing standardized updates to the queue.
Hybrid approach: Uses polling for reliable market discovery + (Optional) WebSocket for high-speed updates.

Currently implements optimized polling to ensure compatibility with existing logic, 
readied for WS upgrade.
"""
import time
import queue
import time
import queue
from loguru import logger
from multiprocessing import Queue
from datetime import datetime
import traceback

# Import existing logic but wrap it
from fetch_current_polymarket import fetch_polymarket_data_struct
from shared_types import MarketUpdate

def run_data_engine(market_queue: Queue, update_interval: float = 1.0):
    """
    Main loop for the Data Engine process.
    """
    # Setup process-local logging via loguru (handled by main config mostly, but we ensure output)
    logger.info("Started Data Engine")

    last_slug = None
    
    try:
        while True:
            start_time = time.time()
            
            # Fetch data using the robust existing logic
            # In Phase 2/3, we can replace this with a permanent WebSocket connection
            # for even lower latency.
            raw_data, err = fetch_polymarket_data_struct()
            
            if err:
                logger.error(f"Fetch error: {err}")
            elif raw_data:
                # Transform to standardized MarketUpdate
                
                # Map token IDs to outcomes for easy lookup
                # outcomes: ['Up', 'Down'], token_ids: ['0x...', '0x...']
                token_map = {}
                if 'outcomes' in raw_data and 'token_ids' in raw_data:
                    for i, outcome in enumerate(raw_data['outcomes']):
                        if i < len(raw_data['token_ids']):
                            token_map[outcome] = raw_data['token_ids'][i]

                update = MarketUpdate(
                    timestamp=datetime.now(),
                    slug=raw_data['slug'],
                    question=raw_data['question'],
                    price_to_beat=float(raw_data.get('price_to_beat') or 0),
                    current_btc_price=float(raw_data.get('current_price') or 0),
                    target_time_utc=raw_data['target_time_utc'], # Already datetime object from fetcher
                    prices=raw_data.get('prices', {}),
                    token_ids=token_map,
                    is_demo=raw_data.get('is_demo', False)
                )
                
                # Log when market changes
                if update.slug != last_slug:
                    logger.info(f"Tracking Market: {update.slug} | Strike: ${update.price_to_beat}")
                    last_slug = update.slug
                
                # Push to queue (Non-blocking)
                try:
                    # Clear old data if queue is full to ensure freshness? 
                    # For now, just put. The strategy should consume fast enough.
                    market_queue.put(update, block=False)
                except queue.Full:
                    logger.warning("Market Queue Full! Strategy falling behind?")
            
            # Smart Sleep: Maintain precise interval
            elapsed = time.time() - start_time
            sleep_time = max(0.1, update_interval - elapsed)
            time.sleep(sleep_time)

    except KeyboardInterrupt:
        logger.info("Stopping Data Engine...")
    except Exception as e:
        logger.critical(f"Data Engine Crashed: {e}")
        traceback.print_exc()
