import os
from huggingface_hub import InferenceClient
from database import get_connection
from dotenv import load_dotenv

load_dotenv()

# Configuration
HF_TOKEN = os.getenv("HF_TOKEN")
# Note: If no token is provided, the InferenceClient might still work for 
# public models but with strict rate limits.
client = InferenceClient(api_key=HF_TOKEN) if HF_TOKEN else None

def get_ticker_from_text(text):
    """
    Mapping headlines to a wider range of tickers.
    """
    text = text.lower()
    mappings = {
        'bitcoin': 'BTC', 'btc': 'BTC',
        'ethereum': 'ETH', 'eth': 'ETH',
        'solana': 'SOL', 'sol': 'SOL',
        'ripple': 'XRP', 'xrp': 'XRP',
        'cardano': 'ADA', 'ada': 'ADA',
        'polkadot': 'DOT', 'dot': 'DOT',
        'polygon': 'MATIC', 'matic': 'MATIC'
    }
    for key, ticker in mappings.items():
        if key in text:
            return ticker
    return 'MARKET'

def analyze_sentiment(headline):
    """
    Uses FinBERT via Hugging Face Inference API to get sentiment.
    """
    if not client:
        # Fallback if no client (mocking neutral for demo if token is missing)
        return "neutral", 0.5
    
    try:
        # The model returns a list of dicts: [{'label': 'positive', 'score': 0.9}, ...]
        results = client.text_classification(headline, model="ProsusAI/finbert")
        if results:
            best = max(results, key=lambda x: x['score'])
            return best['label'], best['score']
    except Exception as e:
        print(f"Sentiment Analysis Error for '{headline[:30]}...': {e}")
        
    return "neutral", 0.0

def process_and_save_news(news_list):
    """
    Analyzes a list of news items and saves them to the database.
    """
    for item in news_list:
        headline = item.get('title')
        if not headline:
            continue
            
        ticker = get_ticker_from_text(headline)
        sentiment, confidence = analyze_sentiment(headline)
        
        print(f"   [{ticker}] {sentiment} ({confidence:.2f}): {headline[:60]}...")
        
        # Save to DB
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO news_sentiment (ticker, headline, sentiment, confidence) VALUES (%s, %s, %s, %s)",
                (ticker, headline, sentiment, confidence)
            )
            conn.commit()
        except Exception as e:
            print(f"   DB Insert Error: {e}")
        finally:
            cur.close()
            conn.close()

if __name__ == "__main__":
    # Test
    test_news = [
        {"title": "Bitcoin price surges as institutional adoption grows"},
        {"title": "Ethereum network faces congestion issues"},
        {"title": "Global markets trade sideways amid inflation fears"}
    ]
    print("Running Sentiment Analysis Test...")
    process_and_save_news(test_news)