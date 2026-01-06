"""
Polymarket 1HR API
Clean API for Polymarket trading - no Kalshi.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fetch_current_polymarket import fetch_polymarket_data_struct
import datetime
import os
from dotenv import load_dotenv

app = FastAPI(title="Polymarket 1HR Trading API")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def health_check():
    return {"status": "ok", "timestamp": datetime.datetime.now().isoformat()}

@app.get("/market")
def get_market_data():
    """
    Get current 1HR Bitcoin market data from Polymarket.
    """
    data, err = fetch_polymarket_data_struct()
    
    if err:
        return {
            "status": "error",
            "error": err,
            "timestamp": datetime.datetime.now().isoformat()
        }
    
    if not data:
        return {
            "status": "error", 
            "error": "No market data available",
            "timestamp": datetime.datetime.now().isoformat()
        }
    
    return {
        "status": "ok",
        "timestamp": datetime.datetime.now().isoformat(),
        "market": {
            "slug": data.get("slug"),
            "strike_price": data.get("price_to_beat"),
            "current_btc_price": data.get("current_price"),
            "up_price": data['prices'].get('Up', 0),
            "down_price": data['prices'].get('Down', 0),
            "target_time_utc": str(data.get("target_time_utc"))
        }
    }

@app.get("/prices")
def get_prices():
    """
    Get just the current UP/DOWN prices.
    """
    data, err = fetch_polymarket_data_struct()
    
    if err or not data:
        return {"up": 0, "down": 0, "error": err}
    
    return {
        "up": data['prices'].get('Up', 0),
        "down": data['prices'].get('Down', 0),
        "btc": data.get("current_price", 0),
        "strike": data.get("price_to_beat", 0)
    }

@app.get("/trades")
def get_trades():
    """
    Get trade history from CSV.
    """
    trades = []
    try:
        import csv
        import os
        
        file_path = "trades.csv"
        if not os.path.exists(file_path):
             return {"trades": []}
             
        with open(file_path, 'r', newline='') as f:
            reader = csv.DictReader(f)
            
            # Convert numeric fields
            numeric_fields = ['entry_price', 'exit_price', 'shares', 'amount_usd', 'pnl_gross', 'gas_fees', 'pnl_net']
            
            for row in reader:
                for field in numeric_fields:
                    val = row.get(field)
                    if val and val.strip():
                        try:
                            row[field] = float(val)
                        except:
                            row[field] = None
                    else:
                        row[field] = None
                trades.append(row)
                
            # Sort by timestamp desc
            trades.reverse()
            
        return {"trades": trades}
    except Exception as e:
        return {"trades": [], "error": str(e)}

@app.get("/balance")
def get_balance():
    """
    Get wallet balances including Polymarket trading balance.
    """
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    
    private_key = os.getenv("PRIVATE_KEY", "")
    clob_api_key = os.getenv("CLOB_API_KEY", "")
    clob_secret = os.getenv("CLOB_SECRET", "")
    clob_passphrase = os.getenv("CLOB_PASSPHRASE", "")
    polymarket_address = os.getenv("POLYMARKET_ADDRESS", "")
    signature_type = int(os.getenv("SIGNATURE_TYPE", "1"))  # 1 for Magic Link, 0 for regular wallets
    
    # Check if private key is configured
    if not private_key or private_key == "YOUR_PRIVATE_KEY_HERE":
        return {
            "connected": False,
            "error": "Private key not configured",
            "wallet_address": None,
            "usdc_balance": 0,
            "matic_balance": 0,
            "polymarket_balance": 0
        }
    
    try:
        from eth_account import Account
        
        # Derive wallet address from private key (for display)
        if not private_key.startswith("0x"):
            private_key = "0x" + private_key
            
        account = Account.from_key(private_key)
        wallet_address = account.address
        
        # Try to get Polymarket balance using CLOB client
        polymarket_balance = 0.0
        try:
            from py_clob_client.client import ClobClient
            from py_clob_client.clob_types import BalanceAllowanceParams, AssetType
            
            # Create client with configuration from .env
            client_kwargs = {
                "host": "https://clob.polymarket.com",
                "key": private_key,
                "chain_id": 137,
                "signature_type": signature_type
            }
            
            # Add funder if Polymarket address is configured
            if polymarket_address:
                client_kwargs["funder"] = polymarket_address
                wallet_address = polymarket_address  # Use Polymarket address for display
            
            client = ClobClient(**client_kwargs)
            
            # Derive API credentials from private key
            creds = client.derive_api_key()
            client.set_api_creds(creds)
            
            # Get balance with proper params
            params = BalanceAllowanceParams(asset_type=AssetType.COLLATERAL)
            balance_info = client.get_balance_allowance(params)
            
            if balance_info:
                # Balance is in USDC with 6 decimals
                raw_balance = float(balance_info.get('balance', 0))
                polymarket_balance = raw_balance / 1_000_000
                
        except Exception as e:
            print(f"Could not fetch Polymarket balance: {e}")
        
        # Calculate PnLetrics from trades.csv instead of on-chain balances
        total_pnl = 0.0
        total_wins = 0
        total_losses = 0
        win_rate = 0.0
        
        try:
            import pandas as pd
            if os.path.exists("trades.csv"):
                df = pd.read_csv("trades.csv")
                if not df.empty:
                    # Filter for closed trades (have pnl_net)
                    closed_trades = df[df['pnl_net'].notna()]
                    
                    if not closed_trades.empty:
                        total_pnl = float(closed_trades['pnl_net'].sum())
                        
                        # Count wins/losses
                        wins = closed_trades[closed_trades['pnl_net'] > 0]
                        losses = closed_trades[closed_trades['pnl_net'] <= 0]
                        
                        total_wins = len(wins)
                        total_losses = len(losses)
                        
                        total_closed = total_wins + total_losses
                        if total_closed > 0:
                            win_rate = (total_wins / total_closed) * 100
                            
        except Exception as e:
            print(f"Could not calculate metrics: {e}")
        
        return {
            "connected": True,
            "wallet_address": wallet_address,
            "polymarket_balance": round(polymarket_balance, 2),
            "total_pnl": round(total_pnl, 2),
            "wins": total_wins,
            "losses": total_losses,
            "win_rate": round(win_rate, 1),
            "network": "Polygon Mainnet"
        }
        
    except Exception as e:
        return {
            "connected": False,
            "error": str(e),
            "wallet_address": None,
            "usdc_balance": 0,
            "matic_balance": 0,
            "polymarket_balance": 0
        }

@app.get("/config")
def get_config():
    try:
        load_dotenv()
        return {
            "status": "ok",
            "config": {
                "entry_price": float(os.getenv("ENTRY_PRICE", "0.95")),
                "stop_loss": float(os.getenv("STOP_LOSS_PRICE", "0.80")),
                "max_time_mins": int(os.getenv("MAX_TIME_TO_EXPIRY_MINS", "20")),
                "position_size": float(os.getenv("POSITION_SIZE_USD", "10.0")),
                "live_mode": os.getenv("LIVE_MODE", "false").lower() == "true"
            }
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
