import React, { useState, useEffect, useRef } from 'react';
import { TrendingUp, Newspaper, Activity, Clock, DollarSign, Zap } from 'lucide-react';
import { 
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Defs, LinearGradient, Stop
} from 'recharts';

function App() {
  const [trades, setTrades] = useState([]);
  const [news, setNews] = useState([]);
  const [tickers, setTickers] = useState({
    BTCUSDT: { price: '0.00', color: '', lastUpdate: 0 },
    ETHUSDT: { price: '0.00', color: '', lastUpdate: 0 }
  });
  const [chartData, setChartData] = useState([]);
  const ws = useRef(null);

  useEffect(() => {
    // Fetch News
    fetch('http://localhost:8000/api/news')
      .then(res => res.json())
      .then(res => setNews(res.data || []));

    // Fetch Initial OHLCV for Chart
    fetch('http://localhost:8000/api/ohlcv')
      .then(res => res.json())
      .then(data => {
        const formatted = data.map(d => ({
          time: new Date(d.bucket).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          price: d.close,
          symbol: d.symbol
        })).reverse();
        setChartData(formatted);
      });

    // Setup WebSocket
    ws.current = new WebSocket('ws://localhost:8000/ws');
    
    ws.current.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      
      if (msg.type === 'trade') {
        // Update Ticker
        setTickers(prev => {
          const oldPrice = parseFloat(prev[msg.symbol]?.price || 0);
          const newPrice = parseFloat(msg.price);
          const colorClass = newPrice >= oldPrice ? 'price-up' : 'price-down';
          const flashClass = newPrice >= oldPrice ? 'price-flash-up' : 'price-flash-down';
          
          return {
            ...prev,
            [msg.symbol]: {
              price: newPrice.toFixed(2),
              color: colorClass,
              flash: flashClass,
              lastUpdate: Date.now()
            }
          };
        });

        // Update Trade Feed (limit to 50)
        setTrades(prev => [msg, ...prev].slice(0, 50));
      }

      if (msg.type === 'candle') {
        // Update Chart
        const newPoint = {
          time: new Date(msg.data.minute).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          price: msg.data.close,
          symbol: msg.symbol
        };
        setChartData(prev => [...prev, newPoint].slice(-40));
      }
    };

    return () => {
      if (ws.current) ws.current.close();
    };
  }, []);

  return (
    <div className="dashboard">
      <header className="glass-panel">
        <div className="logo">
          <Zap size={28} />
          ANTIGRAVITY TERMINAL
        </div>
        <div className="ticker-group">
          {Object.entries(tickers).map(([symbol, data]) => (
            <div key={symbol} className={`ticker ${data.flash}`} style={{ key: data.lastUpdate }}>
              <span className="ticker-label">{symbol}</span>
              <span className={`ticker-value ${data.color}`}>
                ${data.price}
              </span>
            </div>
          ))}
        </div>
        <div className="live-indicator">
          <Activity size={16} /> LIVE CONNECTION
        </div>
      </header>

      <aside className="news-sidebar glass-panel">
        <div className="section-header">
          <Newspaper size={18} style={{ marginRight: '10px', color: 'var(--primary)' }} />
          Market Intel
        </div>
        {news.map((item, i) => (
          <div key={i} className="news-item">
            <div className="news-title">{item.title}</div>
            <div className="news-meta">
              <span>{item.source}</span>
              <span>{item.time || 'Just Now'}</span>
            </div>
          </div>
        ))}
      </aside>

      <main className="main-chart">
        <div className="glass-panel card" style={{ flex: 1 }}>
          <div style={{ marginBottom: '24px', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '10px' }}>
            <TrendingUp size={20} color="var(--primary)" />
            <span style={{ fontSize: '1.1rem', letterSpacing: '0.02em' }}>BTC/USDT REAL-TIME PERFORMANCE</span>
          </div>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData.filter(d => d.symbol === 'BTCUSDT')}>
              <defs>
                <linearGradient id="colorPrice" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="var(--primary)" stopOpacity={0.3}/>
                  <stop offset="95%" stopColor="var(--primary)" stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
              <XAxis 
                dataKey="time" 
                stroke="var(--text-muted)" 
                fontSize={12} 
                tickLine={false} 
                axisLine={false}
                tick={{ fill: 'var(--text-muted)' }}
              />
              <YAxis 
                domain={['auto', 'auto']} 
                stroke="var(--text-muted)" 
                fontSize={12} 
                tickLine={false} 
                axisLine={false}
                tickFormatter={(val) => `$${val.toLocaleString()}`}
                tick={{ fill: 'var(--text-muted)' }}
              />
              <Tooltip 
                contentStyle={{ 
                  backgroundColor: 'rgba(20, 22, 30, 0.9)', 
                  border: '1px solid var(--glass-border)', 
                  borderRadius: '12px',
                  backdropFilter: 'blur(8px)',
                  boxShadow: '0 8px 32px rgba(0,0,0,0.5)'
                }}
                itemStyle={{ color: 'var(--primary)', fontWeight: 600 }}
              />
              <Area 
                type="monotone" 
                dataKey="price" 
                stroke="var(--primary)" 
                strokeWidth={3} 
                fillOpacity={1} 
                fill="url(#colorPrice)" 
                animationDuration={1000}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </main>

      <section className="trade-feed glass-panel">
        <table className="trade-table">
          <thead>
            <tr>
              <th><Clock size={14} /> Time</th>
              <th>Symbol</th>
              <th><DollarSign size={14} /> Price</th>
              <th>Quantity</th>
            </tr>
          </thead>
          <tbody>
            {trades.map((trade, i) => (
              <tr key={`${trade.time}-${i}`} className={i === 0 ? 'new-row' : ''}>
                <td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>{trade.time}</td>
                <td style={{ fontWeight: 600, color: 'var(--text-main)' }}>{trade.symbol}</td>
                <td className={trade.price > 0 ? 'price-up' : 'price-down'}>
                  ${parseFloat(trade.price).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                </td>
                <td style={{ fontVariantNumeric: 'tabular-nums', color: 'var(--primary)' }}>
                  {parseFloat(trade.qty).toFixed(4)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

export default App;
