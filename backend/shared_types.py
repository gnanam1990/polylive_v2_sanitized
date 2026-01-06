"""
Shared Types for Reactor Architecture
=====================================
Defines the standard data structures used for inter-process communication.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
from enum import Enum

class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"

class OrderType(Enum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"
    FOK = "FOK"  # Fill or Kill
    GTC = "GTC"  # Good Till Cancelled

@dataclass
class TradeData:
    price: float
    size: float
    side: str # "BUY" or "SELL"
    timestamp: datetime

@dataclass
class MarketUpdate:
    """
    Standardized payload from Data Engine to Strategy Engine.
    Represents a snapshot of the market state.
    """
    timestamp: datetime
    slug: str
    question: str
    price_to_beat: float  # Strike price (e.g. 96000)
    current_btc_price: float
    target_time_utc: datetime
    
    # Token prices (Best Ask)
    prices: Dict[str, float]  # e.g., {"Up": 0.55, "Down": 0.45}
    
    # Token IDs for execution
    token_ids: Dict[str, str] # e.g., {"Up": "0x123...", "Down": "0x456..."}
    
    # New for Phase 2: Micro-Alpha
    recent_trades: List[TradeData] = field(default_factory=list)
    
    # New for Phase 3: Wall Detection
    support_walls: List[float] = field(default_factory=list) # Price levels with > $N size
    resistance_walls: List[float] = field(default_factory=list)
    
    
    is_demo: bool = False
    
@dataclass
class OrderRequest:
    """
    Instruction from Strategy Engine to Execution Engine.
    """
    market_slug: str
    token_id: str
    side: OrderSide
    price: float
    size: float  # Number of shares
    order_type: OrderType
    
    # Metadata for logging
    reason: str
    timestamp: datetime = field(default_factory=datetime.now)

@dataclass
class OrderResult:
    """
    Feedback from Execution Engine to Strategy Engine (via Logger).
    """
    success: bool
    order_id: Optional[str]
    message: str
    timestamp: datetime = field(default_factory=datetime.now)
    pnl: Optional[float] = None
