import os
import psycopg2
from psycopg2 import sql
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

def get_connection():
    return psycopg2.connect(DATABASE_URL)

def init_db():
    """
    Initializes the trades table and creates the first few partitions.
    """
    conn = get_connection()
    cur = conn.cursor()
    
    # 1. Create trades table with RANGE partitioning
    create_table_query = """
    CREATE TABLE IF NOT EXISTS trades (
        id          BIGSERIAL,
        symbol      VARCHAR(20)     NOT NULL,
        price       NUMERIC(18, 8)  NOT NULL,
        quantity    NUMERIC(18, 8)  NOT NULL,
        timestamp   TIMESTAMPTZ     NOT NULL,
        is_buyer_maker BOOLEAN
    ) PARTITION BY RANGE (timestamp);
    """
    cur.execute(create_table_query)
    
    # 2. Create partitions for current and next month
    create_monthly_partition(cur, datetime.now())
    create_monthly_partition(cur, datetime.now() + timedelta(days=32))
    
    # 3. Create news_sentiment table
    create_sentiment_table = """
    CREATE TABLE IF NOT EXISTS news_sentiment (
        id SERIAL PRIMARY KEY,
        ticker VARCHAR(10),
        headline TEXT NOT NULL,
        sentiment VARCHAR(20),
        confidence NUMERIC(5, 4),
        timestamp TIMESTAMPTZ DEFAULT NOW()
    );
    """
    cur.execute(create_sentiment_table)
    
    # 4. Create predictions table
    create_predictions_table = """
    CREATE TABLE IF NOT EXISTS predictions (
        id SERIAL PRIMARY KEY,
        symbol VARCHAR(20),
        prediction_type VARCHAR(20),
        prediction_value INT,
        actual_value INT,
        confidence NUMERIC(5, 4),
        feature_snapshot JSONB,
        timestamp TIMESTAMPTZ DEFAULT NOW()
    );
    """
    cur.execute(create_predictions_table)
    
    # 5. Create Materialized View for 1-min OHLCV
    # We use array_agg with ORDER BY to simulate FIRST() and LAST()
    create_mv_query = """
    CREATE MATERIALIZED VIEW IF NOT EXISTS ohlcv_1min AS
    SELECT
        date_trunc('minute', timestamp) AS bucket,
        symbol,
        (array_agg(price ORDER BY timestamp ASC))[1] AS open,
        MAX(price) AS high,
        MIN(price) AS low,
        (array_agg(price ORDER BY timestamp DESC))[1] AS close,
        SUM(quantity) AS volume
    FROM trades
    GROUP BY 1, 2
    WITH DATA;
    
    CREATE UNIQUE INDEX IF NOT EXISTS idx_ohlcv_1min_bucket_symbol ON ohlcv_1min (bucket, symbol);
    """
    cur.execute(create_mv_query)
    
    conn.commit()
    cur.close()
    conn.close()
    print("Database initialized successfully.")

def create_monthly_partition(cur, target_date):
    """
    Creates a partition for the month of the target_date if it doesn't exist.
    """
    # Start of current month
    start_date = target_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    # Start of next month
    if start_date.month == 12:
        end_date = start_date.replace(year=start_date.year + 1, month=1)
    else:
        end_date = start_date.replace(month=start_date.month + 1)
        
    partition_name = f"trades_{start_date.strftime('%Y_%m')}"
    
    query = sql.SQL("""
    CREATE TABLE IF NOT EXISTS {table_name} PARTITION OF trades
    FOR VALUES FROM ({start}) TO ({end});
    """).format(
        table_name=sql.Identifier(partition_name),
        start=sql.Literal(start_date.strftime('%Y-%m-%d')),
        end=sql.Literal(end_date.strftime('%Y-%m-%d'))
    )
    
    try:
        cur.execute(query)
        print(f"Partition {partition_name} verified/created.")
    except Exception as e:
        print(f"Error creating partition {partition_name}: {e}")

def refresh_ohlcv_concurrently():
    """
    Refreshes the materialized view concurrently to avoid locking.
    Note: Requires a unique index on the view.
    """
    conn = get_connection()
    conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()
    try:
        cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY ohlcv_1min;")
        print("OHLCV Materialized View refreshed concurrently.")
    except Exception as e:
        print(f"Error refreshing MV: {e}")
    cur.close()
    conn.close()

if __name__ == "__main__":
    init_db()
