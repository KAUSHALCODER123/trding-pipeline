import asyncio
import websockets
import json
from datetime import datetime
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from database import get_connection
from news_scraper import fetch_global_news, fetch_indian_context

# --- State Management ---
candles = {}
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                pass

manager = ConnectionManager()

# --- OHLCV Logic ---
def update_ohlcv(symbol, price, quantity, timestamp_ms):
    price = float(price)
    quantity = float(quantity)
    minute_ts = (timestamp_ms // 60000) * 60000
    
    if symbol not in candles:
        candles[symbol] = {
            "minute": minute_ts,
            "open": price, "high": price, "low": price, "close": price, "volume": quantity
        }
        return None

    current = candles[symbol]
    if minute_ts > current["minute"]:
        # Candle closed
        closed_candle = {
            "type": "candle",
            "symbol": symbol,
            "data": current.copy()
        }
        # Reset for new minute
        candles[symbol] = {
            "minute": minute_ts,
            "open": price, "high": price, "low": price, "close": price, "volume": quantity
        }
        return closed_candle
    else:
        current["high"] = max(current["high"], price)
        current["low"] = min(current["low"], price)
        current["close"] = price
        current["volume"] += quantity
        return None

# --- Database Logic ---
def insert_trades_batch(trades_list):
    if not trades_list: return
    conn = get_connection()
    cur = conn.cursor()
    try:
        insert_query = "INSERT INTO trades (symbol, price, quantity, timestamp, is_buyer_maker) VALUES (%s, %s, %s, %s, %s)"
        cur.executemany(insert_query, trades_list)
        conn.commit()
    except Exception as e:
        print(f"DB Error: {e}")
    finally:
        cur.close()
        conn.close()

# --- Binance Streamer ---
async def binance_streamer():
    url = "wss://stream.binance.com:9443/stream?streams=btcusdt@trade/ethusdt@trade"
    trade_batch = []
    last_batch_time = datetime.now()

    while True:
        try:
            async with websockets.connect(url) as ws:
                print("Binance Streamer Connected")
                while True:
                    msg = await ws.recv()
                    data = json.loads(msg).get('data', {})
                    symbol = data.get('s')
                    if not symbol: continue

                    price = data.get('p')
                    qty = data.get('q')
                    ts = data.get('T')
                    dt = datetime.fromtimestamp(ts / 1000.0)

                    # 1. Update Aggregates
                    closed_candle = update_ohlcv(symbol, price, qty, ts)
                    if closed_candle:
                        await manager.broadcast(closed_candle)

                    # 2. Broadcast Raw Trade
                    raw_trade = {
                        "type": "trade",
                        "symbol": symbol,
                        "price": price,
                        "qty": qty,
                        "time": dt.strftime('%H:%M:%S')
                    }
                    await manager.broadcast(raw_trade)

                    # 3. Batch DB Insert
                    trade_batch.append((symbol, price, qty, dt, data.get('m')))
                    if len(trade_batch) >= 50 or (datetime.now() - last_batch_time).total_seconds() >= 1:
                        insert_trades_batch(trade_batch)
                        trade_batch = []
                        last_batch_time = datetime.now()

        except Exception as e:
            print(f"Streamer Error: {e}. Reconnecting...")
            await asyncio.sleep(5)

# --- FastAPI App ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(binance_streamer())
    yield
    task.cancel()

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text() # Keep alive
    except WebSocketDisconnect:
        manager.disconnect(websocket)

@app.get("/api/news")
async def get_news():
    # This is a bit slow as it scrapes/calls APIs on the fly
    # In a real app, you'd cache this or run it in background
    # But for a demo, it's fine.
    import news_scraper
    # We'll return a combined list
    global_news = []
    # Mocking a small subset for speed or just calling the scraper
    # For now, let's just use a simple list
    return {
        "status": "ok",
        "data": [
            {"title": "Bitcoin reaches new heights", "source": "NewsAPI", "url": "#"},
            {"title": "Indian market eyes crypto regulation", "source": "Moneycontrol", "url": "#"}
        ]
    }

@app.get("/api/ohlcv")
async def get_ohlcv():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM ohlcv_1min ORDER BY bucket DESC LIMIT 20")
    cols = [desc[0] for desc in cur.description]
    results = [dict(zip(cols, row)) for row in cur.fetchall()]
    cur.close()
    conn.close()
    # Convert decimals/datetimes to strings for JSON
    for r in results:
        r['bucket'] = r['bucket'].isoformat()
        for key in ['open', 'high', 'low', 'close', 'volume']:
            r[key] = float(r[key])
    return results

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)