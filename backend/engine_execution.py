"""
Execution Engine (Process 3)
============================
Handles all interaction with external APIs (ClobClient) and Web3.
Blocking I/O is isolated here.
"""
import time
import queue
import time
import queue
from loguru import logger
import os
from multiprocessing import Queue
from dotenv import load_dotenv

from shared_types import OrderRequest, OrderResult, OrderSide, OrderType

# Import ClobClient lazily or locally to ensure process isolation safety if needed,
# though standard import is fine in multiprocessing.
try:
    from py_clob_client.client import ClobClient
    from py_clob_client.clob_types import OrderArgs, OrderType as ClobOrderType
except ImportError:
    ClobClient = None

def run_execution_engine(execution_queue: Queue, feedback_queue: Queue):
    # Setup Logging
    logger.info("Started Execution Engine")
    
    load_dotenv()
    
    LIVE_MODE = os.getenv("LIVE_MODE", "false").lower() == "true"
    PRIVATE_KEY = os.getenv("PRIVATE_KEY")
    
    client = None
    
    if LIVE_MODE:
        if not ClobClient:
            logger.critical("py-clob-client missing! Cannot run LIVE.")
            return
        if not PRIVATE_KEY:
            logger.critical("PRIVATE_KEY missing! Cannot run LIVE.")
            return
            
        try:
            logger.info("Initializing Polymarket CLOB Client...")
            # Init Client Logic
            host = "https://clob.polymarket.com"
            chain_id = 137
            client = ClobClient(host, key=PRIVATE_KEY, chain_id=chain_id, signature_type=1)
            client.set_api_creds(client.derive_api_key())
            logger.info("CLOB Client Ready.")
        except Exception as e:
            logger.critical(f"Failed to init CLOB Client: {e}")
            return
    else:
        logger.info("Running in PAPER TRADING mode.")

    logger.info("Execution Engine Listening...")

    try:
        while True:
            try:
                # Blokcing get - we want to react immediately
                order: OrderRequest = execution_queue.get()
                
                logger.info(f"Received Order: {order.side.value} {order.size:.2f} shares @ {order.price:.3f} ({order.reason})")
                
                if LIVE_MODE:
                    try:
                        # Convert to CLOB types
                        side = "BUY" if order.side == OrderSide.BUY else "SELL"
                        
                        resp = client.create_and_post_order(
                            OrderArgs(
                                token_id=order.token_id,
                                price=order.price,
                                size=order.size,
                                side=side
                            )
                        )
                        
                        msg = f"Live Order Placed: {resp.get('orderID', 'unknown')}"
                        logger.info(msg)
                        
                        feedback_queue.put(OrderResult(
                            success=True,
                            order_id=resp.get('orderID'),
                            message=msg
                        ))
                        
                    except Exception as e:
                        err_msg = str(e)
                        logger.error(f"Live Order Failed: {err_msg}")
                        feedback_queue.put(OrderResult(
                            success=False,
                            order_id=None,
                            message=err_msg
                        ))
                
                else:
                    # PAPER MODE SIMULATION
                    # Simulate network latency
                    time.sleep(0.1) 
                    
                    msg = f"PAPER FILL: {order.side.value} {order.size:.2f} @ ${order.price:.3f}"
                    logger.info(msg)
                    
                    feedback_queue.put(OrderResult(
                        success=True,
                        order_id="paper_123",
                        message=msg
                    ))

            except KeyboardInterrupt:
                break
                
    except Exception as e:
        logger.critical(f"Execution Engine Crashed: {e}")
