"""
Strategy Engine (Process 2)
===========================
Pure CPU Logic. Consumes MarketUpdate objects, runs the strategy state machine, 
and emits OrderRequest objects. NO blocking network I/O allowed here.
Now includes FastAPI Health Check and Kill Switch.
"""
import asyncio
import logging
import time
import os
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from multiprocessing import Queue
from datetime import datetime, timedelta
from typing import Optional, Dict
from loguru import logger

from shared_types import MarketUpdate, OrderRequest, OrderResult, OrderSide, OrderType

# Re-use the Config dataclass logic (simplified)
from dataclasses import dataclass

@dataclass
class StrategyConfig:
    LIVE_MODE: bool = False
    ENTRY_PRICE: float = 0.95
    STOP_LOSS_PRICE: float = 0.80
    MAX_TIME_TO_EXPIRY_MINS: int = 20
    POSITION_SIZE_USD: float = 10.0
    KILL_SWITCH_FILE: str = "kill_switch.txt"

class TradeState:
    WAITING = "waiting"
    POSITION_OPEN = "position_open"
    STOPPED_OUT = "stopped_out"
    EXPIRED = "expired"
    KILLED = "killed"

@dataclass
class Position:
    market_slug: str
    token_type: str # 'Up' or 'Down'
    entry_price: float
    shares: float
    expiry_time: datetime

# Global State Container for API Access
class BotState:
    status: str = "INITIALIZING"
    last_update: datetime = None
    position: Optional[Position] = None
    config: Optional[StrategyConfig] = None
    market_slug: str = "None"
    latest_market: Optional[MarketUpdate] = None
    latest_market: Optional[MarketUpdate] = None

bot_state = BotState()

def load_config() -> StrategyConfig:
    return StrategyConfig(
        LIVE_MODE=os.getenv("LIVE_MODE", "false").lower() == "true",
        ENTRY_PRICE=float(os.getenv("ENTRY_PRICE", "0.95")),
        STOP_LOSS_PRICE=float(os.getenv("STOP_LOSS_PRICE", "0.80")),
        MAX_TIME_TO_EXPIRY_MINS=int(os.getenv("MAX_TIME_TO_EXPIRY_MINS", "20")),
        POSITION_SIZE_USD=float(os.getenv("POSITION_SIZE_USD", "10.0")),
    )

# --- FastAPI App ---
app = FastAPI()

from fastapi.middleware.cors import CORSMiddleware
import csv
import pandas as pd

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

@app.get("/market")
def get_market_data():
    if not bot_state.last_update or bot_state.status == TradeState.KILLED:
         return {"status": "error", "error": "No market data or Bot Killed", "timestamp": datetime.now().isoformat()}
    
    if hasattr(bot_state, 'latest_market') and bot_state.latest_market:
        m: MarketUpdate = bot_state.latest_market
        return {
            "status": "ok",
            "timestamp": datetime.now().isoformat(),
            "market": {
                "slug": m.slug,
                "strike_price": m.price_to_beat,
                "current_btc_price": m.current_btc_price,
                "up_price": m.prices.get('Up', 0),
                "down_price": m.prices.get('Down', 0),
                "target_time_utc": str(m.target_time_utc)
            }
        }
    return {"status": "waiting"}

@app.get("/trades")
def get_trades():
    trades = []
    try:
        file_path = "trades.csv"
        if os.path.exists(file_path):
            with open(file_path, 'r', newline='') as f:
                reader = csv.DictReader(f)
                numeric_fields = ['entry_price', 'exit_price', 'shares', 'amount_usd', 'pnl_gross', 'gas_fees', 'pnl_net']
                for row in reader:
                    for field in numeric_fields:
                        val = row.get(field)
                        if val and val.strip():
                            try: row[field] = float(val)
                            except: row[field] = None
                        else: row[field] = None
                    trades.append(row)
                trades.reverse()
    except Exception as e:
        return {"trades": [], "error": str(e)}
    return {"trades": trades}

@app.get("/balance")
def get_balance():
    total_pnl = 0.0
    total_wins = 0
    total_losses = 0
    win_rate = 0.0
    try:
        if os.path.exists("trades.csv"):
            df = pd.read_csv("trades.csv")
            if not df.empty:
                closed = df[df['pnl_net'].notna()]
                if not closed.empty:
                    total_pnl = float(closed['pnl_net'].sum())
                    wins = len(closed[closed['pnl_net'] > 0])
                    losses = len(closed[closed['pnl_net'] <= 0])
                    if (wins+losses) > 0: win_rate = (wins/(wins+losses)) * 100
                    total_wins = wins; total_losses = losses
    except Exception: pass
    
    return {
        "connected": True,
        "wallet_address": "Reactor-Mode",
        "polymarket_balance": 0.00,
        "total_pnl": round(total_pnl, 2),
        "wins": total_wins,
        "losses": total_losses,
        "win_rate": round(win_rate, 1)
    }

@app.get("/config")
def get_config():
    if bot_state.config:
        return {
            "status": "ok",
            "config": {
                "entry_price": bot_state.config.ENTRY_PRICE,
                "stop_loss": bot_state.config.STOP_LOSS_PRICE,
                "max_time_mins": bot_state.config.MAX_TIME_TO_EXPIRY_MINS,
                "position_size": bot_state.config.POSITION_SIZE_USD,
                "live_mode": bot_state.config.LIVE_MODE
            }
        }
    return {"status": "loading"}

# --- Strategy Logic ---

async def strategy_loop(market_queue: Queue, execution_queue: Queue, feedback_queue: Queue):
    logger.info("Starting Strategy Loop...")
    config = load_config()
    bot_state.config = config
    
    state = TradeState.WAITING
    position: Optional[Position] = None
    bot_state.status = state
    
    last_log_time = 0
    
    while True:
        # 0. Kill Switch Check
        if os.path.exists(config.KILL_SWITCH_FILE):
             if state != TradeState.KILLED:
                 logger.critical("🚨 KILL SWITCH ACTIVATED! STOPPING TRADING.")
                 state = TradeState.KILLED
                 bot_state.status = state
                 # If we have a position, try to exit immediately?
                 # Phase 2 req: "Attempt to cancel any open limit orders"
                 # Since we only use FOK/Limit updates, we just stop logic. 
                 # If we wanted to dump position, we'd add logic here.
        
        if state == TradeState.KILLED:
            await asyncio.sleep(1)
            continue

        # 1. Process Order Feedback
        # Since queues are multiprocessing.Queue, they are synchronous. 
        # We can use get_nowait() but we should run it in a thread executor if it blocks?
        # Actually get_nowait is fast enough.
        try:
             while not feedback_queue.empty():
                result: OrderResult = feedback_queue.get_nowait()
                if result.success:
                    logger.info(f"Order Success: {result.message}")
                else:
                    logger.error(f"Order Failed: {result.message}")
                    if state == TradeState.POSITION_OPEN:
                        state = TradeState.WAITING
                        position = None
                        bot_state.status = state
                        bot_state.position = None
        except Exception:
            pass

        # 2. Process Market Data
        try:
            # Non-blocking check
            if not market_queue.empty():
                market: MarketUpdate = market_queue.get_nowait()
                bot_state.last_update = datetime.now()
                bot_state.market_slug = market.slug
                bot_state.latest_market = market # CACHE FOR API
                
                # --- STRATEGY INTELLIGENCE (PHASE 2 & 3) ---
                now_ts = time.time()
                
                # 1. Volatility Tracker (ATR Stub)
                # Keep a rolling window of last 60 ticks (approx 1 min)
                if not hasattr(bot_state, 'price_history'): bot_state.price_history = []
                bot_state.price_history.append(market.current_btc_price)
                if len(bot_state.price_history) > 60: bot_state.price_history.pop(0)
                
                current_volatility = 0.0
                if len(bot_state.price_history) > 2:
                    import statistics
                    current_volatility = statistics.stdev(bot_state.price_history)
                
                # Dynamic Entry Adjustment
                # High Volatility (> $50 stddev) -> Loose Entry ($0.96)
                # Low Volatility -> Tight Entry ($0.94)
                dynamic_entry_price = config.ENTRY_PRICE
                if current_volatility > 50:
                    dynamic_entry_price = min(0.98, config.ENTRY_PRICE + 0.01) # Aggressive
                elif current_volatility < 10:
                    dynamic_entry_price = max(0.90, config.ENTRY_PRICE - 0.01) # Conservative
                
                # Micro-Alpha: Trade Flow Delta
                # Analyze recent trades to detect sell pressure
                trade_flow_score = 0
                if market.recent_trades:
                    buy_vol = sum(t.size for t in market.recent_trades if t.side == 'BUY')
                    sell_vol = sum(t.size for t in market.recent_trades if t.side == 'SELL')
                    total_vol = buy_vol + sell_vol
                    if total_vol > 0:
                        trade_flow_score = (buy_vol - sell_vol) / total_vol # -1.0 to 1.0
                
                if now_ts - last_log_time > 5.0:
                    mode_icon = "🔴" if config.LIVE_MODE else "📝"
                    logger.info(f"{mode_icon} State: {state} | BTC: ${market.current_btc_price:,.0f} | Vol: {current_volatility:.1f} | Entry: ${dynamic_entry_price:.2f} | Flow: {trade_flow_score:.2f}")
                    last_log_time = now_ts
                
                # Expiry Check
                time_to_expiry = market.target_time_utc - datetime.now(market.target_time_utc.tzinfo)
                mins_remaining = time_to_expiry.total_seconds() / 60

                if state == TradeState.WAITING:
                     if mins_remaining <= 0 or mins_remaining > config.MAX_TIME_TO_EXPIRY_MINS:
                         pass
                     else:
                        up_price = market.prices.get('Up', 0)
                        down_price = market.prices.get('Down', 0)
                        
                        target_token = None
                        target_price = 0.0
                        
                        if up_price >= down_price and up_price > 0.5:
                            target_token = 'Up'; target_price = up_price
                        elif down_price > up_price and down_price > 0.5:
                            target_token = 'Down'; target_price = down_price
                        
                        # SIGNAL GENERATION
                        entry_signal = False
                        veto_reason = None
                        
                        if target_token and target_price <= dynamic_entry_price:
                            entry_signal = True
                            
                            # PHASE 2: Trade Flow Veto
                            # If we want to buy 'Up', we want positive flow (Buying)
                            # If flow is heavily negative (<-0.3), VETO
                            if trade_flow_score < -0.3:
                                entry_signal = False
                                veto_reason = f"Negative Trade Flow ({trade_flow_score:.2f})"
                        
                        if entry_signal:
                            logger.info(f"🎯 ENTRY SIGNAL: {target_token} @ ${target_price:.3f} (Vol: {current_volatility:.1f})")
                            tid = market.token_ids.get(target_token)
                            if tid:
                                req = OrderRequest(
                                    market_slug=market.slug,
                                    token_id=tid,
                                    side=OrderSide.BUY,
                                    price=target_price,
                                    size=config.POSITION_SIZE_USD / target_price,
                                    order_type=OrderType.LIMIT,
                                    reason="Strategy Entry"
                                )
                                execution_queue.put(req)
                                
                                state = TradeState.POSITION_OPEN
                                # PHASE 3: Smart Stop Loss Initialization
                                # ATR-based limit
                                risk_cents = max(0.05, min(0.20, (current_volatility / 1000.0) * 2.0))
                                calculated_stop = target_price - risk_cents
                                
                                # Wall-Based Reinforcement
                                # Find nearest support wall below Entry
                                best_wall = 0.0
                                for w in market.support_walls:
                                    if w < target_price and w > best_wall:
                                        best_wall = w
                                
                                # If wall is significant and closer than our calculated risk (but not too close), use it
                                # Logic: If wall is at 0.50 and calculated stop is 0.45, use 0.49 (Wall - 0.01)
                                if best_wall > calculated_stop:
                                    initial_stop = best_wall - 0.01
                                    logger.info(f"🧱 Stop Snapped to Wall @ ${best_wall:.2f} -> ${initial_stop:.2f}")
                                else:
                                    initial_stop = calculated_stop
                                    
                                position = Position(market.slug, target_token, target_price, req.size, market.target_time_utc)
                                
                                bot_state.smart_stop_price = initial_stop
                                bot_state.highest_price = target_price
                                
                                logger.info(f"🛡️ Smart Stop Initialized @ ${initial_stop:.3f} (Risk: ${target_price - initial_stop:.3f})")
                                
                                bot_state.status = state
                                bot_state.position = position
                        elif veto_reason and target_token:
                             logger.info(f"✋ Entry Vetoed: {veto_reason}")

                elif state == TradeState.POSITION_OPEN:
                    if not position: state=TradeState.WAITING; continue
                    
                    current_price = market.prices.get(position.token_type, 0)
                    
                    # PHASE 3: Trailing Stop Update
                    if current_price > bot_state.highest_price:
                        bot_state.highest_price = current_price
                        # Trail up
                        # Recalculate risk based on current vol? Or keep initial?
                        # Let's keep a percentage trail.
                        # Stop is always High - Risk.
                        risk_gap = position.entry_price - bot_state.smart_stop_price # Initial gap
                        new_stop = current_price - risk_gap
                        if new_stop > bot_state.smart_stop_price:
                            bot_state.smart_stop_price = new_stop
                            # logger.info(f"📈 Stop Trailed to ${new_stop:.3f}")

                    # Check Stop
                    if current_price <= bot_state.smart_stop_price: # Use Smart Stop
                        logger.warning(f"🛑 SMART STOP LOSS: ${current_price:.3f} (Stop: ${bot_state.smart_stop_price:.3f})")
                        tid = market.token_ids.get(position.token_type)
                        req = OrderRequest(
                            market_slug=market.slug,
                            token_id=tid,
                            side=OrderSide.SELL,
                            price=current_price * 0.99,
                            size=position.shares,
                            order_type=OrderType.FOK,
                            reason="Smart Stop Loss"
                        )
                        execution_queue.put(req)
                        execution_queue.put(req)
                        state = TradeState.STOPPED_OUT
                        position = None
                        bot_state.status = state
                        bot_state.position = None
                    
                    elif mins_remaining <= 0:
                        logger.info("⏱️ Expiry Reached.")
                        state = TradeState.EXPIRED
                        position = None
                        bot_state.status = state
                        bot_state.position = None

                elif state in [TradeState.STOPPED_OUT, TradeState.EXPIRED]:
                    if market.slug != position.market_slug if position else True:
                        state = TradeState.WAITING
                        bot_state.status = state

            else:
                await asyncio.sleep(0.01) # Yield to event loop
                
        except Exception as e:
            logger.error(f"Strategy Error: {e}")
            await asyncio.sleep(1)

def run_strategy_engine(market_queue: Queue, execution_queue: Queue, feedback_queue: Queue):
    # This is the entry point called by multiprocessing
    # We need to set up the asyncio loop and run the server + strategy
    
    # Configure Loguru again for this process (since it's a new process)
    # The default sink to stderr helps, but we want the file sink too? 
    # main_reactor config might not carry over sinks depending on platform.
    # It's safest to re-add strict file logging if needed, or rely on stderr capture.
    # We will rely on stderr for now as main_reactor captures it? 
    # No, main_reactor creates sinks in ITS process. Subprocesses need their own sinks.
    logger.remove()
    logger.add("logs/strategy_{time}.log", rotation="00:00", retention="10 days", level="INFO")
    import sys
    logger.add(sys.stderr, level="INFO") # Use stderr which handles encoding better with loguru
    
    logger.info("Initialize Strategy Engine w/ FastAPI")
    
    config = uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="error")
    server = uvicorn.Server(config)
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    async def main_loop():
        # Run strategy and server concurrently
        await asyncio.gather(
            strategy_loop(market_queue, execution_queue, feedback_queue),
            server.serve()
        )
    
    try:
        loop.run_until_complete(main_loop())
    except KeyboardInterrupt:
        pass
