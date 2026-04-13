# 🪙 Bot Polymarket BTC Up/Down — Banca Fictícia

Bot automatizado que monitora os mercados **Bitcoin Up or Down (5 minutos)** da [Polymarket](https://polymarket.com) em tempo real. Quando a probabilidade de "Para Cima" ou "Para Baixo" atinge **60%**, o bot entra com **$10** de uma banca fictícia de **$500**. Todas as notificações são enviadas via **Telegram**.

> ⚠️ **100% fictício** — nenhuma operação real é executada na Polymarket. O bot simula trades para fins de estudo e análise.

---

## 📋 Como Funciona

### O Mercado
A cada 5 minutos, a Polymarket abre um mercado binário perguntando:
> "O Bitcoin vai estar mais alto ou mais baixo que o preço de abertura quando essa janela de 5 minutos fechar?"

Cada mercado tem dois outcomes: **Up** (subiu) e **Down** (desceu), com preços que representam a probabilidade de cada resultado (ex: Up 65% / Down 35%).

### A Estratégia
1. O bot monitora os preços em tempo real via **CLOB API** (order book ao vivo)
2. Quando um dos lados atinge o **threshold** (60% por padrão), o bot "entra"
3. Compra shares fictícias ao preço atual
4. Se ganhar, cada share paga **$1.00** — lucro = $1.00 - preço pago
5. Se perder, perde o valor apostado

### Exemplo Prático
```
Preço de "Down" = 75% ($0.75 por share)
Aposta: $10.00
Shares compradas: $10 / $0.75 = 13.33 shares

Se DOWN ganhar: 13.33 × $1.00 = $13.33 → Lucro: +$3.33
Se DOWN perder: Perde os $10.00 → P&L: -$10.00
```

---

## 🏗️ Arquitetura

```
polymarket_bot/
├── bot.py              # Bot principal — monitoramento, trades, Telegram
├── .env                # Credenciais do Telegram (NÃO commitar!)
├── .gitignore          # Ignora .env e __pycache__
├── requirements.txt    # Dependências Python
└── README.md           # Este arquivo
```

### Fluxo do Bot

```
┌─────────────────────────────────────────────────────┐
│                    LOOP PRINCIPAL                     │
│                   (a cada 5 seg)                      │
├─────────────────────────────────────────────────────┤
│                                                       │
│  1. Calcular janela atual (timestamp % 300)           │
│  2. Buscar mercado na Gamma API (slug determinístico) │
│  3. Buscar preços ao vivo na CLOB API (midpoint)      │
│  4. Se preço >= 60% → ENTRAR (aposta fictícia)        │
│  5. Enviar notificação no Telegram                    │
│  6. Resolver trades pendentes (janelas fechadas)      │
│  7. Mostrar status no terminal                        │
│                                                       │
└─────────────────────────────────────────────────────┘
```

---

## 🔧 Detalhes Técnicos

### APIs Utilizadas

| API | Base URL | Uso |
|-----|----------|-----|
| **Gamma API** | `gamma-api.polymarket.com` | Descoberta de mercados (slug, outcomes, token IDs) |
| **CLOB API** | `clob.polymarket.com` | Preços em tempo real (midpoint do order book) |
| **Telegram API** | `api.telegram.org` | Envio de notificações |

### Descoberta de Mercados
Os mercados BTC Up/Down seguem um padrão de slug determinístico:
```python
window_ts = now - (now % 300)          # Timestamp da janela atual (divisível por 300)
slug = f"btc-updown-5m-{window_ts}"    # Slug previsível
```
Não precisa buscar ou escanear — o bot calcula o slug baseado no relógio.

### Preços em Tempo Real
A **Gamma API** retorna preços cached (lentos). Para preços ao vivo, o bot usa a **CLOB API**:
```
GET /midpoint?token_id={token_id}   → Média entre melhor bid e ask
GET /price?token_id={token_id}&side=BUY  → Fallback: preço de compra
```
Os `token_id` são extraídos do campo `clobTokenIds` da Gamma API.

### Resolução de Trades
Após a janela de 5 min fechar, o bot tenta resolver as trades pendentes:
1. **Método 1** — Gamma API marca `closed=True` e preço do outcome > 65%
2. **Método 2** — CLOB API retorna preço ao vivo > 65% para um outcome
3. **Método 3** — Fallback após 3 min: assume WIN baseado no preço de entrada

### Banca Fictícia (`FictionalBank`)
- Banca inicial configurável (default: $500)
- Valor por entrada configurável (default: $10)
- Controle de shares: `shares = aposta / preço`
- Payout: `shares × $1.00` se ganhar
- Tracking: wins, losses, win rate, P&L
- Proteção: não aposta se banca < valor da entrada
- Limite: 1 entrada por janela de 5 min

### Notificações Telegram
O bot envia mensagens para um grupo/chat do Telegram em 4 momentos:
- 🤖 **Início** — Bot iniciado com configurações
- 🎯 **Entrada** — Direção, preço, shares, banca
- ✅/❌ **Resultado** — WIN/LOSS, P&L, banca atualizada, win rate
- 💀 **Banca zerada** — Resumo final

---

## 🚀 Instalação

### 1. Clonar o repositório
```bash
git clone https://github.com/BrunoTipster/bot-polymarket-crypto.git
cd bot-polymarket-crypto
```

### 2. Instalar dependências
```bash
pip install -r requirements.txt
```

### 3. Configurar Telegram
Crie o arquivo `.env` na raiz do projeto:
```env
TELEGRAM_BOT_TOKEN=seu_token_do_botfather
TELEGRAM_CHAT_ID=seu_chat_id_ou_grupo
```

**Como obter:**
1. Fale com `@BotFather` no Telegram → `/newbot` → copie o token
2. Adicione o bot no grupo desejado
3. Acesse `https://api.telegram.org/bot<TOKEN>/getUpdates`
4. Envie uma mensagem no grupo e procure o `"chat": {"id": -100...}`

### 4. Rodar o bot
```bash
python bot.py
```

---

## ⚙️ Opções de Linha de Comando

| Flag | Default | Descrição |
|------|---------|-----------|
| `--bankroll` | 500 | Banca inicial em dólares |
| `--bet` | 10 | Valor por entrada em dólares |
| `--threshold` | 0.60 | Probabilidade mínima para entrar (0.60 = 60%) |
| `--interval` | 5 | Intervalo de polling em segundos |

### Exemplos
```bash
# Padrão
python bot.py

# Banca maior, entrada maior
python bot.py --bankroll 1000 --bet 25

# Threshold mais agressivo
python bot.py --threshold 0.55

# Threshold conservador
python bot.py --threshold 0.70 --interval 3
```

---

## 📊 Output do Terminal

```
╔══════════════════════════════════════════════════════════╗
║       🪙  POLYMARKET BTC UP/DOWN BOT  🪙                ║
║              Banca Fictícia - Monitor                    ║
╚══════════════════════════════════════════════════════════╝

──────────────────────────────────────────────────────────
  Janela: 19:35:00 UTC → 19:40:00 UTC  │ Restam: 29s
──────────────────────────────────────────────────────────
  📈 Para Cima  [██████░░░░░░░░░░░░░░░░░░░░░░░░]  21.5%
  📉 Para Baixo [███████████████████████░░░░░░░]  77.5% ◄── SINAL!
──────────────────────────────────────────────────────────
  💰 Banca: $490.00 │ Trades: 1 │ W:1 / L:0 │ WR: 100% │ P&L: $+2.90
──────────────────────────────────────────────────────────
```

---

## 📝 Licença

MIT — use como quiser.
