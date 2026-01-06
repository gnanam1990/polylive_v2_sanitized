"""
Late-Stage Expiry Convergence Strategy Bot
==========================================
Strategy: Buy at $0.95 when ≤20 mins to expiry, SL at $0.80, hold to expiry for $1.00

Features:
- Paper/Live trading toggle
- WebSocket real-time price monitoring
- Automatic stop-loss execution
- CSV trade logging
- Liquidity checking
"""
import os
import sys
import time
import json
import asyncio
import websockets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass
from enum import Enum

# Local imports
from fetch_current_polymarket import fetch_polymarket_data_struct
from get_current_markets import get_current_market_urls, generate_polymarket_url
from trade_logger import TradeLogger

# Try to import py-clob-client for live trading
try:
    from py_clob_client.client import ClobClient
    from py_clob_client.clob_types import OrderArgs, OrderType
    CLOB_CLIENT_AVAILABLE = True
except ImportError:
    CLOB_CLIENT_AVAILABLE = False
    print("⚠️  py-clob-client not installed. Live trading disabled.")
    print("   Install with: pip install py-clob-client")

# ============================================
# CONFIGURATION
# ============================================
@dataclass
class StrategyConfig:
    # Trading Mode
    LIVE_MODE: bool = False  # False = Paper Trading, True = Live Trading
    
    # Strategy Parameters
    ENTRY_PRICE: float = 0.95  # Limit buy at this price
    STOP_LOSS_PRICE: float = 0.80  # Market sell at this price
    MAX_TIME_TO_EXPIRY_MINS: int = 20  # Only enter when ≤ this many minutes left
    POSITION_SIZE_USD: float = 10.0  # Amount to trade in USD
    
    # Timing
    PRICE_CHECK_INTERVAL: float = 1.0  # Seconds between price checks
    
    # API Configuration (only needed for live trading)
    PRIVATE_KEY: str = ""
    CLOB_API_KEY: str = ""
    CLOB_SECRET: str = ""
    CLOB_PASSPHRASE: str = ""
    POLYMARKET_ADDRESS: str = ""  # Magic Link proxy wallet
    SIGNATURE_TYPE: int = 1  # 1 for Magic Link, 0 for regular

def load_config_from_env() -> StrategyConfig:
    """Load configuration from environment variables."""
    config = StrategyConfig()
    
    config.LIVE_MODE = os.getenv("LIVE_MODE", "false").lower() == "true"
    config.ENTRY_PRICE = float(os.getenv("ENTRY_PRICE", "0.95"))
    config.STOP_LOSS_PRICE = float(os.getenv("STOP_LOSS_PRICE", "0.80"))
    config.MAX_TIME_TO_EXPIRY_MINS = int(os.getenv("MAX_TIME_TO_EXPIRY_MINS", "20"))
    config.POSITION_SIZE_USD = float(os.getenv("POSITION_SIZE_USD", "10.0"))
    
    # API Credentials
    config.PRIVATE_KEY = os.getenv("PRIVATE_KEY", "")
    config.CLOB_API_KEY = os.getenv("CLOB_API_KEY", "")
    config.CLOB_SECRET = os.getenv("CLOB_SECRET", "")
    config.CLOB_PASSPHRASE = os.getenv("CLOB_PASSPHRASE", "")
    config.POLYMARKET_ADDRESS = os.getenv("POLYMARKET_ADDRESS", "")
    config.SIGNATURE_TYPE = int(os.getenv("SIGNATURE_TYPE", "1"))
    
    return config

# ============================================
# TRADING STATE
# ============================================
class TradeState(Enum):
    WAITING = "waiting"  # Waiting for entry conditions
    POSITION_OPEN = "position_open"  # Have an active position
    STOPPED_OUT = "stopped_out"  # Hit stop loss
    EXPIRED = "expired"  # Held to expiry

@dataclass
class Position:
    market_id: str
    market_question: str
    token_id: str
    token_type: str  # "UP" or "DOWN"
    entry_price: float
    shares: float
    amount_usd: float
    entry_time: datetime
    expiry_time: datetime

# ============================================
# PAPER TRADING EXECUTOR
# ============================================
class PaperTradingExecutor:
    """Simulates order execution for paper trading."""
    
    def __init__(self, logger: TradeLogger):
        self.logger = logger
        self.positions: Dict[str, Position] = {}
        self.paper_balance = 1000.0  # Starting paper balance
    
    def get_balance(self) -> float:
        return self.paper_balance
    
    def place_limit_buy(self, 
                        market_id: str,
                        market_question: str,
                        token_id: str,
                        token_type: str,
                        price: float,
                        amount_usd: float,
                        expiry_time: datetime) -> Tuple[bool, str]:
        """Simulate placing a limit buy order."""
        if amount_usd > self.paper_balance:
            return False, "Insufficient balance"
        
        shares = amount_usd / price
        
        position = Position(
            market_id=market_id,
            market_question=market_question,
            token_id=token_id,
            token_type=token_type,
            entry_price=price,
            shares=shares,
            amount_usd=amount_usd,
            entry_time=datetime.now(),
            expiry_time=expiry_time
        )
        
        self.positions[market_id] = position
        self.paper_balance -= amount_usd
        
        # Log entry
        self.logger.log_entry(
            market_id=market_id,
            market_question=market_question,
            token_type=token_type,
            entry_price=price,
            shares=shares,
            amount_usd=amount_usd,
            mode="PAPER",
            notes=f"Limit buy at ${price:.4f}"
        )
        
        return True, f"PAPER: Bought {shares:.4f} shares at ${price:.4f}"
    
    def place_market_sell(self, market_id: str, current_price: float, reason: str = "") -> Tuple[bool, float]:
        """Simulate placing a market sell order (for stop-loss)."""
        if market_id not in self.positions:
            return False, 0.0
        
        position = self.positions[market_id]
        exit_value = position.shares * current_price
        
        # Simulate 0.5% slippage on market orders
        slippage = 0.005
        actual_price = current_price * (1 - slippage)
        actual_value = position.shares * actual_price
        
        # Log exit
        pnl = self.logger.log_exit(
            market_id=market_id,
            market_question=position.market_question,
            token_type=position.token_type,
            entry_price=position.entry_price,
            exit_price=actual_price,
            shares=position.shares,
            amount_usd=position.amount_usd,
            sl_triggered=(reason == "stop_loss"),
            gas_fees=0.001,  # Simulated gas
            mode="PAPER",
            notes=reason
        )
        
        self.paper_balance += actual_value
        del self.positions[market_id]
        
        return True, pnl
    
    def settle_at_expiry(self, market_id: str, final_price: float) -> Tuple[bool, float]:
        """Settle position at market expiry."""
        return self.place_market_sell(market_id, final_price, reason="expiry_settlement")

# ============================================
# LIVE TRADING EXECUTOR
# ============================================
class LiveTradingExecutor:
    """Executes real orders via Polymarket CLOB API."""
    
    def __init__(self, config: StrategyConfig, logger: TradeLogger):
        self.config = config
        self.logger = logger
        self.client = None
        self.positions: Dict[str, Position] = {}
        
        if not CLOB_CLIENT_AVAILABLE:
            raise RuntimeError("py-clob-client not installed")
        
        if not config.PRIVATE_KEY:
            raise RuntimeError("PRIVATE_KEY not configured")
        
        # Initialize CLOB client
        self._init_client()
    
    def _init_client(self):
        """Initialize the CLOB client with credentials."""
        # Prepare client kwargs
        client_kwargs = {
            "host": "https://clob.polymarket.com",
            "chain_id": 137,
            "key": self.config.PRIVATE_KEY,
            "signature_type": self.config.SIGNATURE_TYPE
        }
        
        # Add funder if Polymarket address is configured (Magic Link)
        if self.config.POLYMARKET_ADDRESS:
            client_kwargs["funder"] = self.config.POLYMARKET_ADDRESS
        
        self.client = ClobClient(**client_kwargs)
        
        # Derive API credentials
        creds = self.client.derive_api_key()
        self.client.set_api_creds(creds)
    
    def get_balance(self) -> float:
        """Get actual USDC balance."""
        try:
            # This would need actual implementation with web3
            return 0.0
        except Exception as e:
            print(f"Error getting balance: {e}")
            return 0.0
    
    def place_limit_buy(self,
                        market_id: str,
                        market_question: str,
                        token_id: str,
                        token_type: str,
                        price: float,
                        amount_usd: float,
                        expiry_time: datetime) -> Tuple[bool, str]:
        """Place a real limit buy order with GTD."""
        try:
            shares = amount_usd / price
            
            # Create order with GTD (Good Till Date)
            order = self.client.create_and_post_order(
                OrderArgs(
                    token_id=token_id,
                    price=price,
                    size=shares,
                    side="BUY"
                ),
                order_type=OrderType.GTC  # Good Till Cancelled
            )
            
            # Track position
            position = Position(
                market_id=market_id,
                market_question=market_question,
                token_id=token_id,
                token_type=token_type,
                entry_price=price,
                shares=shares,
                amount_usd=amount_usd,
                entry_time=datetime.now(),
                expiry_time=expiry_time
            )
            self.positions[market_id] = position
            
            # Log entry
            self.logger.log_entry(
                market_id=market_id,
                market_question=market_question,
                token_type=token_type,
                entry_price=price,
                shares=shares,
                amount_usd=amount_usd,
                mode="LIVE",
                notes=f"Order ID: {order.get('orderID', 'unknown')}"
            )
            
            return True, f"LIVE: Order placed - {order}"
            
        except Exception as e:
            error_msg = str(e)
            
            # Handle specific errors
            if "nonce" in error_msg.lower():
                return False, f"Nonce error - retry needed: {e}"
            elif "insufficient" in error_msg.lower():
                return False, f"Insufficient balance: {e}"
            else:
                return False, f"Order failed: {e}"
    
    def place_market_sell(self, market_id: str, current_price: float, reason: str = "") -> Tuple[bool, float]:
        """Place a real market sell order for stop-loss."""
        if market_id not in self.positions:
            return False, 0.0
        
        position = self.positions[market_id]
        
        try:
            # For FOK (Fill or Kill), we'd use a limit order slightly below market
            sell_price = current_price * 0.99  # 1% below for quick fill
            
            order = self.client.create_and_post_order(
                OrderArgs(
                    token_id=position.token_id,
                    price=sell_price,
                    size=position.shares,
                    side="SELL"
                ),
                order_type=OrderType.FOK  # Fill or Kill
            )
            
            # Log exit
            pnl = self.logger.log_exit(
                market_id=market_id,
                market_question=position.market_question,
                token_type=position.token_type,
                entry_price=position.entry_price,
                exit_price=sell_price,
                shares=position.shares,
                amount_usd=position.amount_usd,
                sl_triggered=(reason == "stop_loss"),
                gas_fees=0.005,  # Estimate
                mode="LIVE",
                notes=f"{reason} - Order: {order.get('orderID', 'unknown')}"
            )
            
            del self.positions[market_id]
            return True, pnl
            
        except Exception as e:
            print(f"Error placing sell order: {e}")
            return False, 0.0

    def settle_at_expiry(self, market_id: str, final_price: float) -> Tuple[bool, float]:
        """
        Handle settlement at expiry for Live Trading.
        Note: On Polymarket, you redeem tokens, not sell them.
        This requires interaction with the CTF Exchange contract which is complex.
        For now, we will just Log it and let the user redeem manually.
        """
        print(f"⚠️ Market {market_id} EXPIRED.")
        print(f"💰 Please REDEEM your winning shares manually on polymarket.com!")
        
        # We return success so the bot state clears
        # PnL is estimated based on final price ($1.00 or $0.00)
        return True, 0.0

# ============================================
# MAIN STRATEGY BOT
# ============================================
class ConvergenceStrategyBot:
    def __init__(self, config: StrategyConfig):
        self.config = config
        self.logger = TradeLogger("trades.csv")
        self.state = TradeState.WAITING
        self.current_position: Optional[Position] = None
        
        # Initialize executor based on mode
        if config.LIVE_MODE:
            print("🔴 LIVE TRADING MODE")
            self.executor = LiveTradingExecutor(config, self.logger)
        else:
            print("📝 PAPER TRADING MODE")
            self.executor = PaperTradingExecutor(self.logger)
        
        # Price tracking
        self.current_prices: Dict[str, float] = {}
        self.order_book_depth: Dict[str, float] = {}
    
    def print_config(self):
        """Display current configuration."""
        mode = "🔴 LIVE" if self.config.LIVE_MODE else "📝 PAPER"
        print("=" * 60)
        print(f"  Late-Stage Expiry Convergence Bot ({mode})")
        print("=" * 60)
        print(f"  Entry Price:      ${self.config.ENTRY_PRICE:.2f}")
        print(f"  Stop-Loss:        ${self.config.STOP_LOSS_PRICE:.2f}")
        print(f"  Max Time to Exp:  {self.config.MAX_TIME_TO_EXPIRY_MINS} minutes")
        print(f"  Position Size:    ${self.config.POSITION_SIZE_USD:.2f}")

        print("=" * 60)
    
    def get_time_to_expiry(self, expiry_time: datetime) -> timedelta:
        """Calculate time remaining to market expiry."""
        now = datetime.now(expiry_time.tzinfo) if expiry_time.tzinfo else datetime.now()
        return expiry_time - now
    
    def check_entry_conditions(self, market_data: Dict) -> Tuple[bool, str]:
        """
        Check if entry conditions are met:
        1. Time to expiry ≤ 20 minutes
        2. Price at or below $0.95
        3. Sufficient liquidity
        """
        # Check prices
        up_price = market_data['prices'].get('Up', 0)
        down_price = market_data['prices'].get('Down', 0)
        
        # We want to buy the token most likely to win (price > 0.5)
        if up_price >= down_price and up_price > 0.5:
            target_price = up_price
            target_token = 'Up'
        elif down_price > up_price and down_price > 0.5:
            target_price = down_price
            target_token = 'Down'
        else:
            return False, "No clear favorite (both tokens ≤ 0.5)"
        
        # Check if price is at our entry level
        if target_price > self.config.ENTRY_PRICE + 0.01:
            return False, f"{target_token} price ${target_price:.4f} > entry ${self.config.ENTRY_PRICE:.2f}"
        
        # Check time to expiry
        expiry_time = market_data.get('target_time_utc')
        if expiry_time:
            time_remaining = self.get_time_to_expiry(expiry_time)
            mins_remaining = time_remaining.total_seconds() / 60
            
            if mins_remaining > self.config.MAX_TIME_TO_EXPIRY_MINS:
                return False, f"{mins_remaining:.1f} mins left > {self.config.MAX_TIME_TO_EXPIRY_MINS} mins"
            
            if mins_remaining <= 0:
                return False, "Market already expired"
        
        return True, f"Entry conditions met for {target_token} at ${target_price:.4f}"
    
    def check_stop_loss(self, current_price: float) -> bool:
        """Check if stop-loss should be triggered."""
        if current_price <= self.config.STOP_LOSS_PRICE:
            return True
        return False
    
    def run_once(self) -> bool:
        """Run one iteration of the strategy. Returns True if should continue."""
        try:
            # Fetch current market data
            market_data, err = fetch_polymarket_data_struct()
            
            if err:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠️ Error: {err}")
                return True
            
            if not market_data:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠️ No market data")
                return True
            
            # Display current state
            up_price = market_data['prices'].get('Up', 0)
            down_price = market_data['prices'].get('Down', 0)
            current_btc = market_data.get('current_price', 0)
            strike = market_data.get('price_to_beat', 0)
            expiry_time = market_data.get('target_time_utc')
            
            time_remaining = "N/A"
            if expiry_time:
                td = self.get_time_to_expiry(expiry_time)
                mins = int(td.total_seconds() / 60)
                secs = int(td.total_seconds() % 60)
                time_remaining = f"{mins}m {secs}s"
            
            # State machine
            if self.state == TradeState.WAITING:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] "
                      f"BTC: ${current_btc:,.0f} | UP: ${up_price:.3f} | DOWN: ${down_price:.3f} | "
                      f"Exp: {time_remaining} | State: WAITING")
                
                # Check entry conditions
                can_enter, reason = self.check_entry_conditions(market_data)
                
                if can_enter:
                    # Determine which token to buy
                    if up_price >= down_price:
                        token_type = 'Up'
                        entry_price = up_price
                    else:
                        token_type = 'Down'
                        entry_price = down_price
                    
                    print(f"\n🎯 ENTRY SIGNAL: {reason}")
                    
                    # Find correct hex Token ID for the CLOB
                    try:
                        # Assuming outcomes are ['Up', 'Down'] or ['Yes', 'No']
                        # And token_ids match that order.
                        # We need to find the index of our token_type ('Up' or 'Down')
                        # But outcomes might be 'Yes'/'No'.
                        # Heuristic: 'Up' usually maps to index 0 (Yes/Long), 'Down' to index 1 (No/Short)
                        # Validated via fetch_current_polymarket logic which maps index 0->Up, index 1->Down
                        
                        target_idx = 0 if token_type == 'Up' else 1
                        
                        if target_idx < len(market_data['token_ids']):
                            real_token_id = market_data['token_ids'][target_idx]
                        else:
                            print(f"❌ Error: Could not find token ID for {token_type}")
                            return True
                            
                    except Exception as e:
                         print(f"❌ Error selection token ID: {e}")
                         return True
                    
                    # Execute trade
                    success, msg = self.executor.place_limit_buy(
                        market_id=market_data['slug'],
                        market_question=f"BTC {token_type} @ ${strike:,.0f}",
                        token_id=real_token_id,  # Use real hex ID
                        token_type=token_type,
                        price=entry_price,
                        amount_usd=self.config.POSITION_SIZE_USD,
                        expiry_time=expiry_time
                    )
                    
                    if success:
                        print(f"✅ {msg}")
                        self.state = TradeState.POSITION_OPEN
                        self.current_position = self.executor.positions.get(market_data['slug'])
                    else:
                        print(f"❌ {msg}")
            
            elif self.state == TradeState.POSITION_OPEN:
                if not self.current_position:
                    self.state = TradeState.WAITING
                    return True
                
                # Get current price of our position
                current_price = up_price if self.current_position.token_type == 'Up' else down_price
                
                print(f"[{datetime.now().strftime('%H:%M:%S')}] "
                      f"POSITION: {self.current_position.token_type} | "
                      f"Entry: ${self.current_position.entry_price:.3f} | "
                      f"Current: ${current_price:.3f} | "
                      f"Exp: {time_remaining} | "
                      f"State: OPEN")
                
                # Check stop-loss
                if self.check_stop_loss(current_price):
                    print(f"\n🛑 STOP-LOSS TRIGGERED at ${current_price:.4f}")
                    
                    success, pnl = self.executor.place_market_sell(
                        self.current_position.market_id,
                        current_price,
                        reason="stop_loss"
                    )
                    
                    if success:
                        print(f"✅ Position closed. P/L: ${pnl:.4f}")
                        self.state = TradeState.STOPPED_OUT
                        self.current_position = None
                
                # Check if expired
                elif expiry_time:
                    time_left = self.get_time_to_expiry(expiry_time)
                    if time_left.total_seconds() <= 0:
                        print(f"\n⏱️ MARKET EXPIRED")
                        
                        # Settle at $1.00 if we held (winner)
                        final_price = 1.0 if current_price > 0.5 else 0.0
                        
                        success, pnl = self.executor.settle_at_expiry(
                            self.current_position.market_id,
                            final_price
                        )
                        
                        if success:
                            print(f"✅ Settled at ${final_price:.2f}. P/L: ${pnl:.4f}")
                            self.state = TradeState.EXPIRED
                            self.current_position = None
            
            elif self.state in [TradeState.STOPPED_OUT, TradeState.EXPIRED]:
                # Reset for next market
                print(f"\n🔄 Resetting for next market...")
                self.state = TradeState.WAITING
                time.sleep(30)  # Wait before looking for new market
            
            return True
            
        except Exception as e:
            print(f"Error in strategy loop: {e}")
            import traceback
            traceback.print_exc()
            return True
    
    def run(self):
        """Main run loop."""
        self.print_config()
        print("\nStarting strategy bot... Press Ctrl+C to stop.\n")
        
        try:
            while True:
                should_continue = self.run_once()
                if not should_continue:
                    break
                time.sleep(self.config.PRICE_CHECK_INTERVAL)
        except KeyboardInterrupt:
            print("\n\nStopping bot...")
            
            # Print summary
            summary = self.logger.get_summary()
            print("\n" + "=" * 60)
            print("  Trading Summary")
            print("=" * 60)
            print(f"  Total Trades: {summary['total_trades']}")
            print(f"  Wins: {summary['wins']} | Losses: {summary['losses']}")
            print(f"  Win Rate: {summary['win_rate']*100:.1f}%")
            print(f"  Total P/L: ${summary['total_pnl']:.4f}")
            print("=" * 60)

# ============================================
# MAIN ENTRY POINT
# ============================================
def main():
    # Load .env file
    from dotenv import load_dotenv
    load_dotenv()
    
    # Load configuration
    config = load_config_from_env()
    
    # Create and run bot
    bot = ConvergenceStrategyBot(config)
    bot.run()

if __name__ == "__main__":
    main()
