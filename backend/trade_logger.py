"""
Trade Logger - CSV logging for trade records
"""
import csv
import os
from datetime import datetime
from typing import Optional

class TradeLogger:
    def __init__(self, log_file: str = "trades.csv"):
        self.log_file = log_file
        self._ensure_file_exists()
    
    def _ensure_file_exists(self):
        """Create CSV file with headers if it doesn't exist."""
        if not os.path.exists(self.log_file):
            with open(self.log_file, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'timestamp',
                    'market_id',
                    'market_question',
                    'token_type',
                    'action',
                    'entry_price',
                    'exit_price',
                    'shares',
                    'amount_usd',
                    'sl_triggered',
                    'sl_trigger_time',
                    'pnl_gross',
                    'gas_fees',
                    'pnl_net',
                    'mode',
                    'notes'
                ])
    
    def log_entry(self, 
                  market_id: str,
                  market_question: str,
                  token_type: str,
                  entry_price: float,
                  shares: float,
                  amount_usd: float,
                  mode: str = "PAPER",
                  notes: str = ""):
        """Log a trade entry."""
        with open(self.log_file, 'a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                datetime.now().isoformat(),
                market_id,
                market_question[:50],  # Truncate long questions
                token_type,
                'ENTRY',
                f"{entry_price:.4f}",
                '',  # exit_price
                f"{shares:.4f}",
                f"{amount_usd:.2f}",
                '',  # sl_triggered
                '',  # sl_trigger_time
                '',  # pnl_gross
                '',  # gas_fees
                '',  # pnl_net
                mode,
                notes
            ])
    
    def log_exit(self,
                 market_id: str,
                 market_question: str,
                 token_type: str,
                 entry_price: float,
                 exit_price: float,
                 shares: float,
                 amount_usd: float,
                 sl_triggered: bool = False,
                 gas_fees: float = 0.0,
                 mode: str = "PAPER",
                 notes: str = ""):
        """Log a trade exit (stop-loss or expiry)."""
        pnl_gross = (exit_price - entry_price) * shares
        pnl_net = pnl_gross - gas_fees
        
        with open(self.log_file, 'a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                datetime.now().isoformat(),
                market_id,
                market_question[:50],
                token_type,
                'EXIT',
                f"{entry_price:.4f}",
                f"{exit_price:.4f}",
                f"{shares:.4f}",
                f"{amount_usd:.2f}",
                'YES' if sl_triggered else 'NO',
                datetime.now().isoformat() if sl_triggered else '',
                f"{pnl_gross:.4f}",
                f"{gas_fees:.4f}",
                f"{pnl_net:.4f}",
                mode,
                notes
            ])
        
        return pnl_net
    
    def get_summary(self) -> dict:
        """Get trading summary from log file."""
        if not os.path.exists(self.log_file):
            return {"total_trades": 0, "total_pnl": 0}
        
        total_pnl = 0.0
        trade_count = 0
        wins = 0
        losses = 0
        
        with open(self.log_file, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['action'] == 'EXIT' and row['pnl_net']:
                    pnl = float(row['pnl_net'])
                    total_pnl += pnl
                    trade_count += 1
                    if pnl > 0:
                        wins += 1
                    else:
                        losses += 1
        
        return {
            "total_trades": trade_count,
            "wins": wins,
            "losses": losses,
            "win_rate": wins / trade_count if trade_count > 0 else 0,
            "total_pnl": total_pnl
        }


if __name__ == "__main__":
    # Test logger
    logger = TradeLogger("test_trades.csv")
    
    logger.log_entry(
        market_id="test123",
        market_question="Will BTC be up in 1 hour?",
        token_type="UP",
        entry_price=0.95,
        shares=10.5,
        amount_usd=10.0,
        mode="PAPER"
    )
    
    pnl = logger.log_exit(
        market_id="test123",
        market_question="Will BTC be up in 1 hour?",
        token_type="UP",
        entry_price=0.95,
        exit_price=1.00,
        shares=10.5,
        amount_usd=10.0,
        sl_triggered=False,
        gas_fees=0.01,
        mode="PAPER"
    )
    
    print(f"Test trade P/L: ${pnl:.4f}")
    print(f"Summary: {logger.get_summary()}")
