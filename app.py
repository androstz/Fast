from flask import Flask, render_template, request, jsonify
import pandas as pd
import ccxt
import plotly
import plotly.graph_objects as go
import json
import threading
from datetime import datetime

app = Flask(__name__)

def calculate_ema(data, period):
    """Calculate EMA using pandas"""
    return data.ewm(span=period, adjust=False).mean()

def scan_markets(exchange_name, ema_fast, ema_slow, timeframe, max_symbols):
    """Scan markets and return results"""
    try:
        # Initialize exchange
        if exchange_name == "binance":
            exchange = ccxt.binance({
                'enableRateLimit': True,
                'options': {'defaultType': 'future'}
            })
        else:
            exchange = ccxt.bybit({'enableRateLimit': True})
        
        # Get markets
        markets = exchange.load_markets()
        symbols = [s for s in markets.keys() if 'USDT' in s and '/USDT' in s][:max_symbols]
        
        results = []
        
        for symbol in symbols:
            try:
                # Fetch OHLCV data
                ohlcv = exchange.fetch_ohlcv(symbol, timeframe, limit=100)
                if len(ohlcv) > ema_slow:
                    df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
                    
                    # Calculate EMAs
                    df['ema_fast'] = calculate_ema(df['close'], ema_fast)
                    df['ema_slow'] = calculate_ema(df['close'], ema_slow)
                    
                    latest = df.iloc[-1]
                    prev = df.iloc[-2]
                    
                    # Determine signal
                    signal = "Neutral"
                    if latest['ema_fast'] > latest['ema_slow'] and prev['ema_fast'] <= prev['ema_slow']:
                        signal = "BULLISH_CROSS"
                    elif latest['ema_fast'] < latest['ema_slow'] and prev['ema_fast'] >= prev['ema_slow']:
                        signal = "BEARISH_CROSS"
                    elif latest['ema_fast'] > latest['ema_slow']:
                        signal = "BULLISH_TREND"
                    elif latest['ema_fast'] < latest['ema_slow']:
                        signal = "BEARISH_TREND"
                    
                    results.append({
                        'symbol': symbol,
                        'price': round(latest['close'], 6),
                        'ema_fast': round(latest['ema_fast'], 6),
                        'ema_slow': round(latest['ema_slow'], 6),
                        'signal': signal,
                        'trend': 'Bullish' if latest['ema_fast'] > latest['ema_slow'] else 'Bearish'
                    })
                
            except Exception as e:
                continue
        
        return results
    except Exception as e:
        return []

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/scan', methods=['POST'])
def scan():
    data = request.json
    exchange_name = data.get('exchange', 'binance')
    ema_fast = data.get('ema_fast', 9)
    ema_slow = data.get('ema_slow', 26)
    timeframe = data.get('timeframe', '1h')
    max_symbols = data.get('max_symbols', 100)
    
    results = scan_markets(exchange_name, ema_fast, ema_slow, timeframe, max_symbols)
    
    return jsonify({
        'success': True,
        'results': results,
        'timestamp': datetime.now().isoformat()
    })

@app.route('/chart/<symbol>')
def get_chart(symbol):
    """Generate chart data for a symbol"""
    try:
        exchange = ccxt.binance({'enableRateLimit': True})
        ohlcv = exchange.fetch_ohlcv(symbol, '1h', limit=50)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        
        # Create chart
        fig = go.Figure(data=[go.Candlestick(
            x=df['timestamp'],
            open=df['open'],
            high=df['high'],
            low=df['low'],
            close=df['close']
        )])
        
        fig.update_layout(
            title=f"{symbol} Price Chart",
            xaxis_title="Time",
            yaxis_title="Price",
            height=400
        )
        
        return jsonify({
            'success': True,
            'chart': json.loads(fig.to_json())
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)