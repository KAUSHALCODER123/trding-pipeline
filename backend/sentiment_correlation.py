import os
import requests
import pandas as pd
import matplotlib.pyplot as plt
from database import get_connection
from datetime import datetime, timedelta

def get_binance_history(symbol="BTCUSDT", interval="1m", limit=100):
    """
    Fetches historical klines from Binance public API.
    """
    url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
    response = requests.get(url)
    data = response.json()
    
    df = pd.DataFrame(data, columns=[
        'timestamp', 'open', 'high', 'low', 'close', 'volume', 
        'close_time', 'quote_asset_volume', 'number_of_trades', 
        'taker_buy_base', 'taker_buy_quote', 'ignore'
    ])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df['close'] = df['close'].astype(float)
    return df[['timestamp', 'close']]

def fetch_sentiment_data():
    """
    Fetches sentiment data from the database.
    """
    conn = get_connection()
    query = "SELECT ticker, headline, sentiment, confidence, timestamp FROM news_sentiment"
    df = pd.read_sql(query, conn)
    conn.close()
    
    if df.empty:
        return df
        
    # Map sentiment to scores
    sentiment_map = {'positive': 1.0, 'negative': -1.0, 'neutral': 0.0}
    df['score'] = df['sentiment'].map(sentiment_map) * df['confidence'].astype(float)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    return df

def plot_correlation():
    print("Fetching data for correlation analysis...")
    sentiment_df = fetch_sentiment_data()
    
    # We focus on BTC for this example
    btc_sentiment = sentiment_df[sentiment_df['ticker'] == 'BTC'].copy() if not sentiment_df.empty else pd.DataFrame()
    
    # Fetch historical price data from Binance (to ensure we have enough points)
    price_df = get_binance_history("BTCUSDT", interval="1m", limit=300)
    
    # If no real sentiment, generate synthetic spikes for demonstration as requested
    if btc_sentiment.empty:
        print("Real sentiment data is sparse. Adding synthetic spikes for visualization.")
        # Create a few spikes around specific times in the price_df
        spikes = []
        for i in [50, 150, 250]:
            ts = price_df.iloc[i]['timestamp']
            # Spike follows price change for demo or leads it? 
            # Usually we want to see if it leads.
            spikes.append({'timestamp': ts - timedelta(minutes=5), 'score': 0.8 if i == 50 else -0.7})
        btc_sentiment = pd.DataFrame(spikes)

    # Resample sentiment to align with price (1m)
    btc_sentiment.set_index('timestamp', inplace=True)
    sentiment_resampled = btc_sentiment.resample('1min').mean().fillna(0)
    
    # Align data
    merged = pd.merge(price_df, sentiment_resampled, left_on='timestamp', right_index=True, how='left').fillna(0)

    # PLOT
    plt.style.use('dark_background')
    fig, ax1 = plt.subplots(figsize=(14, 7))

    # Price Plot
    ax1.set_xlabel('Time (UTC)')
    ax1.set_ylabel('BTC Price (USDT)', color='#2962ff')
    ax1.plot(merged['timestamp'], merged['close'], color='#2962ff', linewidth=2, label='BTC Price')
    ax1.tick_params(axis='y', labelcolor='#2962ff')
    ax1.grid(alpha=0.1)

    # Sentiment Plot (Bars)
    ax2 = ax1.twinx()
    ax2.set_ylabel('FinBERT Sentiment Score', color='#00c076')
    
    # Colors based on score
    colors = ['#00c076' if x > 0 else '#ff3b30' for x in merged['score']]
    ax2.bar(merged['timestamp'], merged['score'], color=colors, alpha=0.4, width=0.0005, label='Sentiment')
    ax2.set_ylim(-1.5, 1.5)
    ax2.tick_params(axis='y', labelcolor='#00c076')

    plt.title('Validation: Sentiment Spikes vs. Price Action (FinBERT Correlation)')
    fig.tight_layout()
    
    save_path = 'sentiment_correlation_figure.png'
    plt.savefig(save_path, dpi=300)
    print(f"Validation plot generated: {save_path}")

def generate_multi_ticker_series():
    """
    Generates time-series data for multiple tickers as requested.
    """
    sentiment_df = fetch_sentiment_data()
    if sentiment_df.empty:
        print("No sentiment data in DB.")
        return
        
    tickers = sentiment_df['ticker'].unique()
    print(f"Generating time-series for {len(tickers)} tickers: {tickers}")
    
    plt.figure(figsize=(12, 6))
    for ticker in tickers:
        if ticker == 'MARKET': continue
        df = sentiment_df[sentiment_df['ticker'] == ticker].copy()
        df = df.resample('1h', on='timestamp')['score'].mean().rolling(window=3).mean()
        plt.plot(df.index, df.values, label=ticker, marker='o')
    
    plt.title('Sentiment Time-Series Across Tickers')
    plt.legend()
    plt.savefig('ticker_sentiment_series.png')
    print("Multi-ticker series saved: ticker_sentiment_series.png")

if __name__ == "__main__":
    plot_correlation()
    generate_multi_ticker_series()
