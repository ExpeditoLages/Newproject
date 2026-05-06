# Backtest de Estratégia - BTC/USDT (15m)

Este script realiza um backtest de uma estratégia de day trade para o par de futuros de criptomoedas (BTC/USDT) utilizando a exchange Binance (via biblioteca ccxt).

## Estratégia Implementada
- **Timeframe:** 15 minutos.
- **Compra (Long):** EMA 21 cruza acima da EMA 50 E RSI 14 > 50.
- **Venda (Short):** EMA 21 cruza abaixo da EMA 50 E RSI 14 < 50.
- **Stop Loss:** 2 * ATR 14 do preço de entrada.
- **Take Profit:** 3 * ATR 14 do preço de entrada.
- **Gerenciamento de Risco:** Capital inicial de 1000 USDT. Cada operação utiliza 10% do capital (ajustável). Taxas consideradas: 0.04% por entrada e 0.04% por saída. Apenas uma operação por vez.

## Requisitos e Instalação

As dependências necessárias são:
- `ccxt` (para download dos dados)
- `pandas` e `numpy` (para manipulação e cálculo de indicadores)
- `matplotlib` (para plotar o gráfico da curva de equity)

Você pode instalá-las rodando o comando abaixo:
```bash
pip install ccxt pandas numpy matplotlib
```

## Como Executar

Após instalar as dependências, execute o script no seu terminal:
```bash
python backtest.py
```

O script fará o download dos dados históricos de 2023 inteiramente (pode demorar alguns minutos dependendo do limite de requisições da exchange), calculará os indicadores (EMA, RSI, ATR, já tratando os NaNs iniciais) e executará o backtest linha a linha.

Ao final, ele irá:
1. Imprimir um resumo contendo:
   - Número total de trades
   - Taxa de acerto (%)
   - Lucro/Prejuízo total (USDT)
   - Maior drawdown percentual (%)
   - Fator de lucro
2. Salvar um gráfico da curva de equity como `equity_curve.png` no diretório atual.

*Nota:* Caso a Binance bloqueie seu acesso devido a restrições regionais, o script pode falhar no download dos dados. Nesse caso, você precisará utilizar uma VPN ou substituir a exchange `ccxt.binance()` no script por outra suportada na sua região que disponibilize os dados históricos completos.
