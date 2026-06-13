# Polylive

> A live/paper trading bot for Polymarket's Bitcoin 1-hour "Up or Down" market, with a Python trading engine and a Next.js dashboard.

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.9+-blue.svg)
![Next.js](https://img.shields.io/badge/next.js-16-black.svg)

## Overview

Polylive monitors Polymarket's hourly Bitcoin "Up or Down" market and trades it
with a late-stage expiry-convergence strategy: it waits until a contract is near
expiry, buys the favored side once its price is high enough, and holds for
settlement (or exits on a stop-loss). The backend is a multi-process Python
engine; the frontend is a Next.js dashboard that visualizes live market data,
configuration, and trade history.

The bot supports both **paper trading** (simulated fills, no funds at risk) and
**live trading** (real orders placed on Polymarket's CLOB on the Polygon
network), selected with a single environment flag.

## Features

- **Live + paper trading modes** — toggle with `LIVE_MODE`; paper mode simulates
  fills locally, live mode posts orders through Polymarket's CLOB.
- **Expiry-convergence strategy** — buys the favored side at a configurable entry
  price when the market is within a configurable window of expiry, exits on a
  stop-loss price, and otherwise holds to settlement.
- **Multi-process "reactor" architecture** — separate data, strategy, and
  execution processes communicate over queues so blocking I/O never stalls the
  strategy logic.
- **Live market data** — pulls the current hourly BTC market from Polymarket's
  Gamma and CLOB APIs and the spot price from Binance.
- **Kill switch** — dropping a `kill_switch.txt` file halts trading immediately.
- **CSV trade logging** — entries and exits (with gross/net PnL) are written to
  `trades.csv`.
- **Real-time dashboard** — a Next.js UI showing market prices, strike, config,
  balance/PnL summary, and trade history.

## Tech stack

- **Backend:** Python, FastAPI, Uvicorn, `multiprocessing`, Loguru, Requests/httpx,
  pandas, web3 / eth-account, `py-clob-client` (live order placement).
- **Frontend:** TypeScript, Next.js 16, React 19, Tailwind CSS v4, shadcn/ui
  components, lucide-react.
- **External data:** Polymarket Gamma API + CLOB, Binance price API.

## Architecture

The backend runs as three cooperating processes orchestrated by
`main_reactor.py`, communicating through `multiprocessing` queues:

- **Data engine** (`engine_data.py`) — polls Polymarket/Binance, normalizes each
  snapshot into a `MarketUpdate`, and pushes it onto the market queue.
- **Strategy engine** (`engine_strategy.py`) — pure decision logic; consumes
  market updates, runs the entry/stop-loss/expiry state machine, emits
  `OrderRequest`s, and also serves the dashboard's HTTP API on port 8000.
- **Execution engine** (`engine_execution.py`) — isolates blocking I/O; places
  real CLOB orders in live mode or simulates fills in paper mode, reporting
  results back over the feedback queue.

Supporting modules: `fetch_current_polymarket.py` (market discovery + price
fetching), `shared_types.py` (inter-process data structures), `trade_logger.py`
(CSV logging). `api.py` is a lighter standalone FastAPI service exposing the same
read endpoints directly from the live fetcher (useful without the full reactor).

The frontend (`frontend/`) is a standalone Next.js app that polls the backend's
HTTP endpoints (`/market`, `/trades`, `/balance`, `/config`) at
`http://localhost:8000`.

## Getting started

### Prerequisites

- Python 3.9+
- Node.js 18+
- npm (or another Node package manager)

### Installation

Backend:

```bash
cd backend
pip install -r requirements.txt
```

Frontend:

```bash
cd frontend
npm install
```

### Configuration

Copy `backend/env.example` to `backend/.env` and set the values. The bot reads
these variables:

| Variable | Purpose |
| --- | --- |
| `LIVE_MODE` | `true` for live trading, `false` for paper trading (default `false`). |
| `ENTRY_PRICE` | Target buy price for the favored side (default `0.95`). |
| `STOP_LOSS_PRICE` | Price at which a position is exited (default `0.80`). |
| `MAX_TIME_TO_EXPIRY_MINS` | Only enter within this many minutes of expiry (default `20`). |
| `POSITION_SIZE_USD` | Position size in USD (default `10.0`). |
| `PRIVATE_KEY` | Wallet private key — required for live trading only. |
| `POLYMARKET_ADDRESS` | Polymarket proxy wallet address (for display/funder). |
| `SIGNATURE_TYPE` | CLOB signature type (`1` for Magic Link, `0` for regular wallets). |
| `CLOB_API_KEY` / `CLOB_SECRET` / `CLOB_PASSPHRASE` | Optional CLOB credentials; auto-derived from the private key if omitted. |

Never commit a real `.env` or any secret values.

### Running

Start the backend trading engine (the full multi-process reactor, which also
serves the dashboard API on port 8000):

```bash
cd backend
python main_reactor.py
```

Alternatively, run the lighter standalone read-only API:

```bash
cd backend
python api.py
```

Start the frontend dashboard (expects the API at `http://localhost:8000`):

```bash
cd frontend
npm run dev
```

The dashboard is then available at `http://localhost:3000`.

On Windows, `run_bot.bat` and `run_dashboard.bat` wrap these commands.

## Usage

Backend HTTP endpoints (served on port 8000):

| Endpoint | Description |
| --- | --- |
| `GET /market` | Current hourly BTC market: slug, strike, BTC price, Up/Down prices, expiry. |
| `GET /trades` | Trade history parsed from `trades.csv`. |
| `GET /balance` | PnL/win-rate summary (and wallet balance via `api.py`). |
| `GET /config` | Active strategy configuration. |
| `GET /health` (reactor) / `GET /` (`api.py`) | Health check. |

To stop trading immediately while the engine is running, create a
`kill_switch.txt` file in the backend working directory.

## Project structure

```
backend/
  main_reactor.py            # Orchestrates the 3-process reactor
  engine_data.py             # Data engine: fetch + normalize market updates
  engine_strategy.py         # Strategy engine: decision logic + dashboard API
  engine_execution.py        # Execution engine: live CLOB orders / paper fills
  fetch_current_polymarket.py# Market discovery + price fetching
  shared_types.py            # Inter-process data structures
  trade_logger.py            # CSV trade logging
  api.py                     # Standalone read-only FastAPI service
  requirements.txt
  env.example
frontend/                    # Next.js dashboard
thesis.md                    # Strategy rationale
```

## Status

Functional MVP. Paper trading runs end to end with live market data and simulated
fills. Live trading is implemented via `py-clob-client` but requires a funded
Polygon wallet and valid credentials — use at your own risk and test in paper
mode first. Some modules (`strategy_bot.py`, `trading_bot.py`, and the `debug_*`
scripts) are earlier/standalone iterations kept for reference; the reactor in
`main_reactor.py` is the primary entry point. Several `MarketUpdate` fields
(recent trades, support/resistance walls) are scaffolded for future use and not
yet populated.

## License

MIT — see [LICENSE](LICENSE).
