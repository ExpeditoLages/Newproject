import ccxt
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import datetime
import time

def fetch_data(symbol='BTC/USDT', timeframe='15m', start_date='2023-01-01T00:00:00Z', end_date='2023-12-31T23:59:59Z'):
    """
    Baixa dados OHLCV da Binance.
    Nota: Tenta usar o símbolo de futuros 'BTC/USDT:USDT' ou spot 'BTC/USDT'.
    """
    exchange = ccxt.binance({'enableRateLimit': True})

    # Se o sandbox estiver bloqueando a Binance, você pode precisar usar uma VPN ou rodar localmente.

    since = exchange.parse8601(start_date)
    end_time = exchange.parse8601(end_date)

    all_ohlcv = []

    print(f"Iniciando download de dados para {symbol} ({start_date} a {end_date})...")

    while since < end_time:
        try:
            # Baixa em lotes de 1000 candles
            ohlcv = exchange.fetch_ohlcv(symbol, timeframe, since, limit=1000)
            if not ohlcv:
                break

            all_ohlcv.extend(ohlcv)

            # Atualiza o timestamp para o próximo lote
            since = ohlcv[-1][0] + 1

            print(f"Baixados {len(all_ohlcv)} candles até agora...")

        except Exception as e:
            print(f"Erro ao baixar dados: {e}")
            print("Pode ser um erro de limite de requisições ou bloqueio regional. Tentando continuar...")
            break

    df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')

    # Filtra os dados estritamente para o período solicitado (remover eventuais dados extras do último lote)
    end_dt = pd.to_datetime(end_date).tz_localize(None)
    df = df[df['timestamp'] <= end_dt]

    return df

def calculate_rsi(series, period=14):
    """Calcula o RSI (Relative Strength Index)."""
    delta = series.diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)

    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

def calculate_atr(df, period=14):
    """Calcula o ATR (Average True Range)."""
    high_low = df['high'] - df['low']
    high_close = np.abs(df['high'] - df['close'].shift())
    low_close = np.abs(df['low'] - df['close'].shift())

    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    true_range = ranges.max(axis=1)

    atr = true_range.ewm(alpha=1/period, adjust=False).mean()
    return atr

def prepare_data(df):
    """Calcula os indicadores necessários para a estratégia e trata os NaNs."""
    if df.empty:
        return df

    print("Calculando indicadores...")
    # Calcula as Médias Móveis Exponenciais
    df['EMA_21'] = df['close'].ewm(span=21, adjust=False).mean()
    df['EMA_50'] = df['close'].ewm(span=50, adjust=False).mean()

    # Calcula o RSI
    df['RSI_14'] = calculate_rsi(df['close'], period=14)

    # Calcula o ATR
    df['ATR_14'] = calculate_atr(df, period=14)

    # Tratamento para NaN (remove os primeiros registros que não têm histórico suficiente)
    df.dropna(inplace=True)
    df.reset_index(drop=True, inplace=True)

    return df

def run_backtest(df, initial_capital=1000.0, risk_per_trade=0.10, fee_rate=0.0004):
    """
    Executa o backtest da estratégia iterando linha a linha (ou vetorizado se possível,
    mas um loop linha a linha simula melhor SL/TP intraday complexos).
    """
    print("Iniciando backtest...")

    capital = initial_capital
    trade_size_usdt = capital * risk_per_trade  # 10% do capital (ex: 100 USDT)

    in_position = False
    position_side = None # 'LONG' ou 'SHORT'
    entry_price = 0.0
    entry_time = None
    stop_loss = 0.0
    take_profit = 0.0
    qty = 0.0 # Quantidade de BTC

    trade_log = []
    equity_curve = []

    for i in range(1, len(df)):
        current = df.iloc[i]
        prev = df.iloc[i-1]

        # Registra o equity (aproximado usando preço de fechamento se estiver em posição)
        current_equity = capital
        if in_position:
            if position_side == 'LONG':
                unrealized_pnl = (current['close'] - entry_price) * qty
            else:
                unrealized_pnl = (entry_price - current['close']) * qty
            current_equity += unrealized_pnl
        equity_curve.append({'timestamp': current['timestamp'], 'equity': current_equity})

        # ----- LÓGICA DE SAÍDA (SL / TP) -----
        if in_position:
            # Verifica se atingiu SL ou TP no candle atual.
            # Uma abordagem conservadora é assumir que o pior cenário atinge primeiro se ambos tocarem,
            # mas simplificaremos assumindo a verificação de High/Low.

            exit_price = None
            exit_reason = None

            if position_side == 'LONG':
                if current['low'] <= stop_loss:
                    exit_price = stop_loss
                    exit_reason = 'SL'
                elif current['high'] >= take_profit:
                    exit_price = take_profit
                    exit_reason = 'TP'

            elif position_side == 'SHORT':
                if current['high'] >= stop_loss:
                    exit_price = stop_loss
                    exit_reason = 'SL'
                elif current['low'] <= take_profit:
                    exit_price = take_profit
                    exit_reason = 'TP'

            if exit_price is not None:
                # Executa a saída
                exit_value = exit_price * qty
                fee = exit_value * fee_rate

                if position_side == 'LONG':
                    pnl = (exit_price - entry_price) * qty - fee
                else:
                    pnl = (entry_price - exit_price) * qty - fee

                capital += pnl
                pnl_percent = (pnl / (entry_price * qty)) * 100

                trade_log.append({
                    'entry_time': entry_time,
                    'exit_time': current['timestamp'],
                    'side': position_side,
                    'entry_price': entry_price,
                    'exit_price': exit_price,
                    'reason': exit_reason,
                    'pnl_usdt': pnl,
                    'pnl_percent': pnl_percent
                })

                # Reseta o estado
                in_position = False
                position_side = None

            continue # Se já estava em posição e não saiu (ou acabou de sair), não entra em nova no mesmo momento.

        # ----- LÓGICA DE ENTRADA -----
        # Verifica cruzamento: EMA 21 cruza EMA 50
        cross_up = (prev['EMA_21'] <= prev['EMA_50']) and (current['EMA_21'] > current['EMA_50'])
        cross_down = (prev['EMA_21'] >= prev['EMA_50']) and (current['EMA_21'] < current['EMA_50'])

        # Regras de Compra (Long): EMA 21 cruza acima EMA 50 E RSI > 50
        if cross_up and current['RSI_14'] > 50:
            position_side = 'LONG'
            entry_price = current['close']
            entry_time = current['timestamp']

            # Stop Loss e Take Profit da Entrada
            atr = current['ATR_14']
            stop_loss = entry_price - (2 * atr)
            take_profit = entry_price + (3 * atr)

            # Executa a entrada
            # Recalcula trade size caso o capital tenha mudado, ou mantém fixo (10% do capital atual)
            trade_size_usdt = capital * risk_per_trade
            qty = trade_size_usdt / entry_price

            # Desconta taxa de entrada do capital (aqui descontamos do capital direto)
            fee = trade_size_usdt * fee_rate
            capital -= fee

            in_position = True

        # Regras de Venda (Short): EMA 21 cruza abaixo EMA 50 E RSI < 50
        elif cross_down and current['RSI_14'] < 50:
            position_side = 'SHORT'
            entry_price = current['close']
            entry_time = current['timestamp']

            # Stop Loss e Take Profit da Entrada
            atr = current['ATR_14']
            stop_loss = entry_price + (2 * atr)
            take_profit = entry_price - (3 * atr)

            # Executa a entrada
            trade_size_usdt = capital * risk_per_trade
            qty = trade_size_usdt / entry_price

            # Desconta taxa de entrada
            fee = trade_size_usdt * fee_rate
            capital -= fee

            in_position = True

    # Fecha posição aberta no final do backtest, se houver
    if in_position:
        exit_price = df.iloc[-1]['close']
        exit_value = exit_price * qty
        fee = exit_value * fee_rate

        if position_side == 'LONG':
            pnl = (exit_price - entry_price) * qty - fee
        else:
            pnl = (entry_price - exit_price) * qty - fee

        capital += pnl
        pnl_percent = (pnl / (entry_price * qty)) * 100

        trade_log.append({
            'entry_time': entry_time,
            'exit_time': df.iloc[-1]['timestamp'],
            'side': position_side,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'reason': 'END',
            'pnl_usdt': pnl,
            'pnl_percent': pnl_percent
        })

    return trade_log, equity_curve, capital

def print_metrics(trade_log, equity_curve, initial_capital, final_capital):
    """Calcula e imprime as métricas de performance."""
    total_trades = len(trade_log)

    if total_trades == 0:
        print("Nenhum trade realizado no período.")
        return

    winning_trades = [t for t in trade_log if t['pnl_usdt'] > 0]
    losing_trades = [t for t in trade_log if t['pnl_usdt'] <= 0]

    win_rate = (len(winning_trades) / total_trades) * 100

    gross_profit = sum([t['pnl_usdt'] for t in winning_trades])
    gross_loss = abs(sum([t['pnl_usdt'] for t in losing_trades]))

    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else float('inf')

    total_pnl = final_capital - initial_capital

    # Cálculo de Max Drawdown (baseado na curva de equity)
    equity_df = pd.DataFrame(equity_curve)
    equity_df['peak'] = equity_df['equity'].cummax()
    equity_df['drawdown'] = (equity_df['equity'] - equity_df['peak']) / equity_df['peak']
    max_drawdown = equity_df['drawdown'].min() * 100

    print("\n" + "="*40)
    print("MÉTRICAS DO BACKTEST")
    print("="*40)
    print(f"Total de Trades: {total_trades}")
    print(f"Taxa de Acerto: {win_rate:.2f}%")
    print(f"Lucro/Prejuízo Total: {total_pnl:.2f} USDT")
    print(f"Capital Final: {final_capital:.2f} USDT")
    print(f"Maior Drawdown: {max_drawdown:.2f}%")
    print(f"Fator de Lucro: {profit_factor:.2f}")
    print("="*40)

    return equity_df

def plot_equity_curve(equity_df):
    """Plota a curva de equity ao longo do tempo."""
    plt.figure(figsize=(12, 6))
    plt.plot(equity_df['timestamp'], equity_df['equity'], label='Curva de Equity (USDT)', color='blue')
    plt.title('Curva de Equity - Backtest da Estratégia')
    plt.xlabel('Data')
    plt.ylabel('Capital (USDT)')
    plt.grid(True)
    plt.legend()
    plt.tight_layout()
    plt.savefig('equity_curve.png')
    print("\nGráfico da curva de equity salvo como 'equity_curve.png'.")
    # plt.show() # Descomente para exibir interativamente

def main():
    # Parâmetros
    symbol = 'BTC/USDT' # ou 'BTC/USDT:USDT' para futuros
    timeframe = '15m'
    start_date = '2023-01-01T00:00:00Z'
    end_date = '2023-12-31T23:59:59Z'
    initial_capital = 1000.0

    # 1. Obter dados
    df = fetch_data(symbol, timeframe, start_date, end_date)
    if df.empty:
        print("Nenhum dado retornado. Verifique a conexão com a exchange ou o par.")
        return

    # 2. Preparar dados (Indicadores e tratamento de NaNs)
    df = prepare_data(df)

    # 3. Executar o backtest
    trade_log, equity_curve, final_capital = run_backtest(df, initial_capital)

    # 4. Métricas e Gráficos
    equity_df = print_metrics(trade_log, equity_curve, initial_capital, final_capital)
    if equity_df is not None:
        plot_equity_curve(equity_df)

    # Opcional: Imprimir os últimos trades para verificação
    print("\nÚltimos 5 Trades:")
    for t in trade_log[-5:]:
        print(f"{t['entry_time']} -> {t['exit_time']} | {t['side']} | PnL: {t['pnl_usdt']:.2f} USDT ({t['pnl_percent']:.2f}%) | Motivo: {t['reason']}")

if __name__ == '__main__':
    main()
