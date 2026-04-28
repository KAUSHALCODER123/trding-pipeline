import requests
from moneycontrol import moneycontrol_api as mc

# NewsAPI Configuration
NEWS_API_KEY = "c1fc8e5659c44e4e9f4ca7f1877cb77c"

from finbert import process_and_save_news

def fetch_global_news(query="bitcoin"):
    """
    Fetches global headlines using NewsAPI and processes sentiment.
    """
    print(f"\n[GLOBAL NEWS] Top Headlines for: {query.upper()}")
    url = f"https://newsapi.org/v2/everything?q={query}&apiKey={NEWS_API_KEY}"
    
    try:
        response = requests.get(url, timeout=10)
        data = response.json()
        
        if data.get("status") == "error":
            print(f"   API Error: {data.get('message')}")
            return

        articles = data.get('articles', [])[:5]
        if articles:
            print(f"   Analyzing sentiment for {len(articles)} articles...")
            process_and_save_news(articles)
        else:
            print("   No articles found.")
            
    except Exception as e:
        print(f"   Error fetching NewsAPI: {e}")

def fetch_indian_context():
    """
    Fetches Indian business news from Moneycontrol and processes sentiment.
    """
    print("\n[INDIAN CONTEXT] Business & Markets (Moneycontrol)")
    
    rss_url = "https://www.moneycontrol.com/rss/business.xml"
    
    try:
        response = requests.get(rss_url, timeout=10)
        from bs4 import BeautifulSoup
        
        soup = BeautifulSoup(response.content, "xml")
        items = soup.find_all("item")
        
        if not items:
            print("   No news items found in RSS feed.")
            return

        news_list = []
        for item in items[:5]:
            title = item.find("title").text if item.find("title") else "No Title"
            news_list.append({"title": title})
            
        print(f"   Analyzing sentiment for {len(news_list)} articles...")
        process_and_save_news(news_list)
                
    except Exception as e:
        print(f"   Error fetching Moneycontrol RSS: {e}")

if __name__ == "__main__":
    # Example execution
    fetch_global_news("bitcoin")
    fetch_indian_context()
