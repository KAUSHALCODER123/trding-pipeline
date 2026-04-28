import os
import pandas as pd
import numpy as np
import xgboost as xgb
from ta.momentum import RSIIndicator
from ta.trend import MACD
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
from database import get_connection
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

# --- Feature Engineering ---
def engineer_features(df, sentiment_df=None):
    """
    Computes technical indicators and merges sentiment data.
    """
    # Technical Indicators
    df['rsi'] = RSIIndicator(close=df['close']).rsi()
    macd = MACD(close=df['close'])
    df['macd'] = macd.macd()
    df['macd_signal'] = macd.macd_signal()
    
    if sentiment_df is not None:
        df = pd.merge(df, sentiment_df, on='bucket', how='left').fillna(0)
    else:
        df['sentiment_score'] = 0.0
        df['news_count'] = 0
        
    # Target: Predict price direction 15 mins ahead (Binary: 1=Up, 0=Down)
    df['target'] = (df['close'].shift(-15) > df['close']).astype(int)
    
    # Drop rows with NaNs (indicators and shift)
    return df.dropna()

# --- XGBoost Baseline ---
def train_xgboost(X, y):
    # Time-series split (No leakage)
    split = int(len(X) * 0.8)
    X_train, X_test = X.iloc[:split], X.iloc[split:]
    y_train, y_test = y.iloc[:split], y.iloc[split:]
    
    model = xgb.XGBClassifier(
        n_estimators=100, 
        max_depth=4, 
        learning_rate=0.1,
        random_state=42
    )
    model.fit(X_train, y_train)
    
    preds = model.predict(X_test)
    acc = accuracy_score(y_test, preds)
    print(f"XGBoost Baseline Directional Accuracy: {acc:.4f}")
    return model

# --- PyTorch LSTM ---
class TradingLSTM(nn.Module):
    def __init__(self, input_dim, hidden_dim=64, num_layers=2, output_dim=1):
        super(TradingLSTM, self).__init__()
        self.lstm = nn.LSTM(input_dim, hidden_dim, num_layers, batch_first=True, dropout=0.2)
        self.fc = nn.Linear(hidden_dim, output_dim)
        self.sigmoid = nn.Sigmoid()

    def forward(self, x):
        out, _ = self.lstm(x)
        out = self.fc(out[:, -1, :])
        return self.sigmoid(out)

def train_lstm(X, y, sequence_length=10):
    """
    Trains an LSTM on sequence data.
    """
    # Prepare sequences
    sequences = []
    targets = []
    for i in range(len(X) - sequence_length):
        sequences.append(X.iloc[i : i + sequence_length].values)
        targets.append(y.iloc[i + sequence_length - 1])
    
    X_seq = np.array(sequences)
    y_seq = np.array(targets)
    
    # Split
    split = int(len(X_seq) * 0.8)
    X_train, X_test = X_seq[:split], X_seq[split:]
    y_train, y_test = y_seq[:split], y_seq[split:]
    
    # Convert to Tensors
    train_ds = TensorDataset(torch.FloatTensor(X_train), torch.FloatTensor(y_train))
    train_loader = DataLoader(train_ds, batch_size=32, shuffle=False)
    
    model = TradingLSTM(input_dim=X.shape[1])
    criterion = nn.BCELoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    
    model.train()
    for epoch in range(10): # Small epochs for demo
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad()
            outputs = model(batch_x).squeeze()
            loss = criterion(outputs, batch_y)
            loss.backward()
            optimizer.step()
            
    # Evaluate
    model.eval()
    with torch.no_grad():
        test_outputs = model(torch.FloatTensor(X_test)).squeeze()
        preds = (test_outputs > 0.5).int().numpy()
        acc = accuracy_score(y_test, preds)
        print(f"LSTM Directional Accuracy: {acc:.4f}")
        
    return model

# --- Mock Training for Demo ---
if __name__ == "__main__":
    # Generate some synthetic data to demonstrate the pipeline
    dates = pd.date_range(start='2025-01-01', periods=200, freq='5min')
    df = pd.DataFrame({
        'bucket': dates,
        'open': np.random.normal(50000, 100, 200),
        'high': np.random.normal(50100, 100, 200),
        'low': np.random.normal(49900, 100, 200),
        'close': np.random.normal(50000, 100, 200),
        'volume': np.random.normal(100, 20, 200)
    })
    
    print("Engineering features...")
    processed_df = engineer_features(df)
    
    features = ['open', 'high', 'low', 'close', 'volume', 'rsi', 'macd', 'sentiment_score', 'news_count']
    X = processed_df[features]
    y = processed_df['target']
    
    print("Training XGBoost Baseline...")
    xgb_model = train_xgboost(X, y)
    
    print("Training LSTM Model...")
    # This will work once torch is finished installing
    try:
        lstm_model = train_lstm(X, y)
    except Exception as e:
        print(f"LSTM training skipped: {e}")
