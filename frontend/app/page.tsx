"use client"

import { useEffect, useState } from "react"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import {
  TrendingUp,
  TrendingDown,
  Clock,
  DollarSign,
  Activity,
  Target,
  AlertTriangle,
  CheckCircle,
  XCircle,
  Wallet
} from "lucide-react"

interface MarketData {
  status: string
  timestamp: string
  market: {
    slug: string
    strike_price: number
    current_btc_price: number
    up_price: number
    down_price: number
    target_time_utc: string
  }
  error?: string
}

interface TradeRecord {
  timestamp: string
  market_id: string
  token_type: string
  action: string
  entry_price: number
  exit_price: number
  shares: number
  amount_usd: number
  sl_triggered: string
  pnl_net: number
  mode: string
}

interface WalletData {
  connected: boolean
  wallet_address: string | null
  polymarket_balance: number
  total_pnl: number
  wins: number
  losses: number
  win_rate: number
  network?: string
  error?: string
}

// ... existing code ...



export default function Dashboard() {
  const [data, setData] = useState<MarketData | null>(null)
  const [trades, setTrades] = useState<TradeRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [lastUpdated, setLastUpdated] = useState<string>("--:--:--")
  const [botStatus, setBotStatus] = useState<'running' | 'stopped' | 'error'>('stopped')
  const [timeToExpiry, setTimeToExpiry] = useState<string>("--:--")
  const [mounted, setMounted] = useState(false)
  const [wallet, setWallet] = useState<WalletData | null>(null)

  // Strategy config state
  const [config, setConfig] = useState({
    entryPrice: 0.95,
    stopLoss: 0.80,
    maxTimeMins: 20,
    positionSize: 10.0
  })

  // Store expiry time for local countdown calculation
  const [expiryTime, setExpiryTime] = useState<Date | null>(null)

  // Only run effects on client
  useEffect(() => {
    setMounted(true)
  }, [])

  const fetchData = async () => {
    try {
      // Parallel fetch for market data, trades, balance AND config
      const [marketRes, tradesRes, balanceRes, configRes] = await Promise.all([
        fetch("http://localhost:8000/market"),
        fetch("http://localhost:8000/trades"),
        fetch("http://localhost:8000/balance"),
        fetch("http://localhost:8000/config")
      ])

      const marketJson = await marketRes.json()
      const tradesJson = await tradesRes.json()
      const balanceJson = await balanceRes.json()
      const configJson = await configRes.json()

      if (marketJson.status === "ok") {
        setData(marketJson)
        setBotStatus('running')

        // Store expiry time for local countdown
        if (marketJson.market?.target_time_utc) {
          setExpiryTime(new Date(marketJson.market.target_time_utc))
        }
      } else {
        setBotStatus('error')
      }

      // Update trades if valid
      if (tradesJson.trades) {
        setTrades(tradesJson.trades)
      }

      // Update wallet balance
      setWallet(balanceJson)

      // Update config from backend
      if (configJson.status === "ok" && configJson.config) {
        setConfig({
          entryPrice: configJson.config.entry_price,
          stopLoss: configJson.config.stop_loss,
          maxTimeMins: configJson.config.max_time_mins,
          positionSize: configJson.config.position_size
        })
      }



      const now = new Date()
      setLastUpdated(`${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}:${now.getSeconds().toString().padStart(2, '0')}`)
      setLoading(false)
    } catch (err) {
      console.error("Failed to fetch data", err)
      setBotStatus('error')
      setLoading(false)
    }
  }

  // Update countdown locally every second (smooth)
  useEffect(() => {
    if (!mounted || !expiryTime) return

    const updateCountdown = () => {
      const now = new Date()
      const diff = expiryTime.getTime() - now.getTime()
      const mins = Math.floor(diff / 60000)
      const secs = Math.floor((diff % 60000) / 1000)
      setTimeToExpiry(mins >= 0 ? `${mins}m ${secs}s` : "EXPIRED")
    }

    updateCountdown() // Initial update
    const countdownInterval = setInterval(updateCountdown, 1000)
    return () => clearInterval(countdownInterval)
  }, [mounted, expiryTime])

  // Fetch API data every 2 seconds (for prices)
  useEffect(() => {
    if (!mounted) return
    fetchData()
    const interval = setInterval(fetchData, 2000) // Fetch every 2 seconds
    return () => clearInterval(interval)
  }, [mounted])

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen bg-slate-900">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-cyan-500 mx-auto mb-4"></div>
          <div className="text-slate-300">Connecting to backend...</div>
        </div>
      </div>
    )
  }

  const upPrice = data?.market?.up_price || 0
  const downPrice = data?.market?.down_price || 0
  const btcPrice = data?.market?.current_btc_price || 0
  const strikePrice = data?.market?.strike_price || 0

  // Determine entry signal
  const currentFavorite = upPrice >= downPrice ? 'UP' : 'DOWN'
  const favoritePrice = Math.max(upPrice, downPrice)
  const isEntryPriceGood = favoritePrice <= config.entryPrice + 0.01
  const isTimeGood = timeToExpiry !== "EXPIRED" && parseInt(timeToExpiry) <= config.maxTimeMins

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 p-6">
      {/* Header */}
      <div className="flex justify-between items-center mb-8">
        <div className="flex items-center gap-4">
          <h1 className="text-3xl font-bold bg-gradient-to-r from-cyan-400 to-blue-500 bg-clip-text text-transparent">
            Polymarket Strategy Bot
          </h1>
          <Badge
            variant="outline"
            className={`${botStatus === 'running'
              ? 'bg-green-500/20 text-green-400 border-green-500/50'
              : botStatus === 'error'
                ? 'bg-red-500/20 text-red-400 border-red-500/50'
                : 'bg-slate-500/20 text-slate-400 border-slate-500/50'
              }`}
          >
            <span className={`w-2 h-2 rounded-full mr-2 ${botStatus === 'running' ? 'bg-green-400 animate-pulse' :
              botStatus === 'error' ? 'bg-red-400' : 'bg-slate-400'
              }`}></span>
            {botStatus === 'running' ? 'Connected' : botStatus === 'error' ? 'Error' : 'Offline'}
          </Badge>
        </div>
        <div className="text-sm text-slate-400">
          Last updated: {lastUpdated}
        </div>
      </div>

      {/* Strategy Config Bar */}
      <Card className="bg-slate-800/50 border-slate-700 mb-6">
        <CardContent className="py-4">
          <div className="flex flex-wrap gap-6 justify-center items-center">
            <div className="flex items-center gap-2">
              <Target className="w-4 h-4 text-cyan-400" />
              <span className="text-slate-400">Entry:</span>
              <span className="text-white font-mono">${config.entryPrice}</span>
            </div>
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-red-400" />
              <span className="text-slate-400">Stop-Loss:</span>
              <span className="text-red-400 font-mono">${config.stopLoss}</span>
            </div>
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-yellow-400" />
              <span className="text-slate-400">Max Time:</span>
              <span className="text-white font-mono">{config.maxTimeMins}min</span>
            </div>
            <div className="flex items-center gap-2">
              <DollarSign className="w-4 h-4 text-green-400" />
              <span className="text-slate-400">Size:</span>
              <span className="text-white font-mono">${config.positionSize}</span>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Wallet Balance Card */}
      <Card className={`border mb-6 ${wallet?.connected
        ? 'bg-green-900/20 border-green-500/50'
        : 'bg-red-900/20 border-red-500/50'
        }`}>
        <CardHeader className="pb-2">
          <CardTitle className="text-slate-200 flex items-center gap-2">
            <Wallet className="w-5 h-5 text-purple-400" />
            Wallet Status
            <Badge
              variant="outline"
              className={wallet?.connected
                ? 'bg-green-500/20 text-green-400 border-green-500/50 ml-2'
                : 'bg-red-500/20 text-red-400 border-red-500/50 ml-2'
              }
            >
              {wallet?.connected ? '🟢 Connected' : '🔴 Not Connected'}
            </Badge>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {wallet?.connected ? (
            <div className="grid grid-cols-1 md:grid-cols-4 gap-6 items-center">
              <div>
                <div className="text-slate-400 text-sm mb-1">Address</div>
                <div className="text-white font-mono text-xs bg-slate-900/50 py-1 px-2 rounded w-fit">
                  {wallet.wallet_address?.slice(0, 6)}...{wallet.wallet_address?.slice(-4)}
                </div>
              </div>
              <div>
                <div className="text-slate-400 text-sm mb-1">Polymarket Balance</div>
                <div className="text-2xl font-bold text-cyan-400 font-mono">
                  ${wallet.polymarket_balance?.toFixed(2) || '0.00'}
                </div>
              </div>

              {/* PnL Display */}
              <div>
                <div className="text-slate-400 text-sm mb-1">Total P/L</div>
                <div className={`text-2xl font-bold font-mono ${wallet.total_pnl > 0 ? 'text-green-400' :
                  wallet.total_pnl < 0 ? 'text-red-400' : 'text-slate-200'
                  }`}>
                  {wallet.total_pnl >= 0 ? '+' : ''}${wallet.total_pnl?.toFixed(2)}
                </div>
              </div>

              {/* Win Rate Meter */}
              <div className="bg-slate-900/50 p-3 rounded-lg border border-slate-700/50">
                <div className="flex justify-between text-xs mb-2">
                  <span className="text-slate-400">Win Rate: <span className="text-white font-bold">{wallet.win_rate}%</span></span>
                  <span className="text-slate-400 flex gap-2">
                    <span className="text-green-400">{wallet.wins}W</span>
                    <span className="text-slate-600">/</span>
                    <span className="text-red-400">{wallet.losses}L</span>
                  </span>
                </div>
                {/* Visual Bar */}
                <div className="h-2 w-full bg-slate-700 rounded-full overflow-hidden flex">
                  <div
                    className="h-full bg-green-500 transition-all duration-500"
                    style={{ width: `${wallet.win_rate}%` }}
                  />
                  <div
                    className="h-full bg-red-500 transition-all duration-500"
                    style={{ width: `${100 - wallet.win_rate}%` }}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="text-center py-2 text-red-400">
              {wallet?.error || 'Configure PRIVATE_KEY in backend/.env to connect wallet'}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        {/* Bitcoin Price Card */}
        <Card className="bg-slate-800/50 border-slate-700">
          <CardHeader className="pb-2">
            <CardTitle className="text-slate-200 flex items-center gap-2">
              <Activity className="w-5 h-5 text-orange-400" />
              Bitcoin Price
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-4xl font-bold text-white font-mono mb-2">
              ${btcPrice.toLocaleString(undefined, { maximumFractionDigits: 0 })}
            </div>
            <div className="flex items-center gap-2 text-sm">
              <span className="text-slate-400">Strike:</span>
              <span className="text-cyan-400 font-mono">
                ${strikePrice.toLocaleString(undefined, { maximumFractionDigits: 0 })}
              </span>
              {btcPrice > strikePrice ? (
                <Badge className="bg-green-500/20 text-green-400 border-green-500/50">
                  <TrendingUp className="w-3 h-3 mr-1" />
                  Above
                </Badge>
              ) : (
                <Badge className="bg-red-500/20 text-red-400 border-red-500/50">
                  <TrendingDown className="w-3 h-3 mr-1" />
                  Below
                </Badge>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Time to Expiry Card */}
        <Card className="bg-slate-800/50 border-slate-700">
          <CardHeader className="pb-2">
            <CardTitle className="text-slate-200 flex items-center gap-2">
              <Clock className="w-5 h-5 text-yellow-400" />
              Time to Expiry
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className={`text-4xl font-bold font-mono mb-2 ${isTimeGood ? 'text-green-400' : 'text-slate-400'
              }`}>
              {timeToExpiry}
            </div>
            <div className="flex items-center gap-2 text-sm">
              {isTimeGood ? (
                <Badge className="bg-green-500/20 text-green-400 border-green-500/50">
                  <CheckCircle className="w-3 h-3 mr-1" />
                  Entry Window Open
                </Badge>
              ) : (
                <Badge className="bg-slate-500/20 text-slate-400 border-slate-500/50">
                  Waiting for ≤{config.maxTimeMins}min
                </Badge>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Entry Signal Card */}
        <Card className={`border ${isEntryPriceGood && isTimeGood
          ? 'bg-green-900/30 border-green-500/50'
          : 'bg-slate-800/50 border-slate-700'
          }`}>
          <CardHeader className="pb-2">
            <CardTitle className="text-slate-200 flex items-center gap-2">
              <Target className="w-5 h-5 text-cyan-400" />
              Entry Signal
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isEntryPriceGood && isTimeGood ? (
              <div>
                <div className="text-2xl font-bold text-green-400 mb-2">
                  🎯 BUY {currentFavorite}
                </div>
                <div className="text-sm text-green-300">
                  Price: ${favoritePrice.toFixed(3)} ≤ ${config.entryPrice}
                </div>
              </div>
            ) : (
              <div>
                <div className="text-2xl font-bold text-slate-400 mb-2">
                  WAITING
                </div>
                <div className="text-sm text-slate-500">
                  {!isTimeGood && "Time > 20min"}
                  {!isTimeGood && !isEntryPriceGood && " | "}
                  {!isEntryPriceGood && `Price ${favoritePrice.toFixed(3)} > ${config.entryPrice}`}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Token Prices */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        {/* UP Token */}
        <Card className={`bg-slate-800/50 border-slate-700 ${upPrice >= downPrice ? 'ring-2 ring-green-500/50' : ''}`}>
          <CardHeader className="pb-2">
            <div className="flex justify-between items-center">
              <CardTitle className="text-slate-200 flex items-center gap-2">
                <TrendingUp className="w-5 h-5 text-green-400" />
                UP Token
              </CardTitle>
              {upPrice >= downPrice && (
                <Badge className="bg-green-500/20 text-green-400">FAVORITE</Badge>
              )}
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-4xl font-bold text-green-400 font-mono mb-4">
              ${upPrice.toFixed(3)}
            </div>
            <Progress
              value={upPrice * 100}
              className="h-3 bg-slate-700"
            />
            <div className="flex justify-between mt-2 text-sm text-slate-400">
              <span>0%</span>
              <span>{(upPrice * 100).toFixed(1)}%</span>
              <span>100%</span>
            </div>
          </CardContent>
        </Card>

        {/* DOWN Token */}
        <Card className={`bg-slate-800/50 border-slate-700 ${downPrice > upPrice ? 'ring-2 ring-red-500/50' : ''}`}>
          <CardHeader className="pb-2">
            <div className="flex justify-between items-center">
              <CardTitle className="text-slate-200 flex items-center gap-2">
                <TrendingDown className="w-5 h-5 text-red-400" />
                DOWN Token
              </CardTitle>
              {downPrice > upPrice && (
                <Badge className="bg-red-500/20 text-red-400">FAVORITE</Badge>
              )}
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-4xl font-bold text-red-400 font-mono mb-4">
              ${downPrice.toFixed(3)}
            </div>
            <Progress
              value={downPrice * 100}
              className="h-3 bg-slate-700"
            />
            <div className="flex justify-between mt-2 text-sm text-slate-400">
              <span>0%</span>
              <span>{(downPrice * 100).toFixed(1)}%</span>
              <span>100%</span>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Split View: History & Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

        {/* Left Col: Settled Trade History (2/3 width) */}
        <div className="lg:col-span-2">
          <Card className="bg-slate-800/50 border-slate-700 h-full">
            <CardHeader>
              <CardTitle className="text-slate-200 flex items-center gap-2">
                <DollarSign className="w-5 h-5 text-green-400" />
                Settled History
              </CardTitle>
              <CardDescription className="text-slate-400">
                Completed trades with PnL
              </CardDescription>
            </CardHeader>
            <CardContent>
              {trades.filter(t => t.action === 'EXIT' || t.action === 'expiry_settlement').length === 0 ? (
                <div className="text-center py-8 text-slate-500">
                  No settled trades yet.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow className="border-slate-700 hover:bg-slate-800/50">
                        <TableHead className="text-slate-400">Time</TableHead>
                        <TableHead className="text-slate-400">Market</TableHead>
                        <TableHead className="text-slate-400">Entry</TableHead>
                        <TableHead className="text-slate-400">Exit</TableHead>
                        <TableHead className="text-right text-slate-400">PnL</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {trades
                        .filter(t => t.action === 'EXIT' || t.action === 'expiry_settlement')
                        .slice(0, 10) // Show last 10 settled
                        .map((trade, i) => (
                          <TableRow key={i} className="border-slate-700 hover:bg-slate-800/50">
                            <TableCell className="font-mono text-slate-300">
                              {new Date(trade.timestamp).toLocaleTimeString()}
                            </TableCell>
                            <TableCell className="text-slate-300">
                              {trade.market_id.slice(0, 20)}...
                              <Badge variant="outline" className={`ml-2 ${trade.token_type === 'Up' ? 'text-green-400 border-green-500/30' : 'text-red-400 border-red-500/30'
                                }`}>
                                {trade.token_type}
                              </Badge>
                            </TableCell>
                            <TableCell className="font-mono text-slate-300">${trade.entry_price.toFixed(3)}</TableCell>
                            <TableCell className="font-mono text-slate-300">${trade.exit_price.toFixed(3)}</TableCell>
                            <TableCell className={`text-right font-mono font-bold ${trade.pnl_net > 0 ? 'text-green-400' : 'text-red-400'
                              }`}>
                              {trade.pnl_net > 0 ? '+' : ''}${trade.pnl_net.toFixed(2)}
                            </TableCell>
                          </TableRow>
                        ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right Col: Activity Log (1/3 width) */}
        <div>
          <Card className="bg-slate-800/50 border-slate-700 h-[500px] flex flex-col">
            <CardHeader className="pb-2">
              <CardTitle className="text-slate-200 flex items-center gap-2">
                <Activity className="w-5 h-5 text-blue-400" />
                Activity Log
              </CardTitle>
              <CardDescription className="text-slate-400">
                Real-time bot actions
              </CardDescription>
            </CardHeader>
            <CardContent className="flex-1 overflow-y-auto pr-2 space-y-3 custom-scrollbar">
              {trades.length === 0 ? (
                <div className="text-center py-8 text-slate-500 text-sm">
                  Waiting for activity...
                </div>
              ) : (
                trades.map((trade, i) => (
                  <div key={i} className="bg-slate-900/50 p-3 rounded-lg border border-slate-700/50 text-sm">
                    <div className="flex justify-between items-start mb-1">
                      <span className="text-slate-500 text-xs font-mono">
                        {new Date(trade.timestamp).toLocaleTimeString()}
                      </span>
                      <Badge className={`text-[10px] px-1 py-0 ${trade.action === 'ENTRY' ? 'bg-blue-500/20 text-blue-400' :
                          trade.pnl_net > 0 ? 'bg-green-500/20 text-green-400' :
                            'bg-red-500/20 text-red-400'
                        }`}>
                        {trade.action}
                      </Badge>
                    </div>
                    <div className="text-slate-200 font-medium text-xs mb-1">
                      {trade.market_id.split('-').slice(0, 3).join(' ')}...
                    </div>

                    {trade.action === 'ENTRY' ? (
                      <div className="text-blue-300 text-xs">
                        Bought <span className="font-bold">{trade.token_type}</span> @ ${trade.entry_price.toFixed(3)}
                      </div>
                    ) : (
                      <div className={`${trade.pnl_net > 0 ? 'text-green-300' : 'text-red-300'} text-xs`}>
                        {trade.sl_triggered === 'YES' ? 'Stop Loss' : 'Sold'} @ ${trade.exit_price.toFixed(3)}
                        <span className="font-bold ml-1">
                          ({trade.pnl_net > 0 ? '+' : ''}${trade.pnl_net.toFixed(2)})
                        </span>
                      </div>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>

      </div>

      {/* Footer */}
      <div className="text-center mt-8 text-slate-500 text-sm">
        Late-Stage Expiry Convergence Strategy | Paper Trading Mode
      </div>
    </div>
  )
}
