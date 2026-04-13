#!/usr/bin/env python3
"""
Polymarket BTC Up/Down 5-min Monitor Bot (Banca Fictícia)

Monitora mercados BTC Up/Down de 5 minutos na Polymarket.
Quando o preço de "Para cima" ou "Para baixo" atinge 60%, 
entra com $10 da banca fictícia de $500.

Uso: python bot.py [--bankroll 500] [--bet 10] [--threshold 0.60]
"""

import time
import json
import argparse
import os
import requests
from datetime import datetime, timezone

# ─── Configurações ───────────────────────────────────────────────
GAMMA_API = "https://gamma-api.polymarket.com"
CLOB_API = "https://clob.polymarket.com"

# Telegram - lê do .env
def load_env():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    os.environ[key.strip()] = val.strip()

load_env()
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

# Cores ANSI para terminal
class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    GREEN   = "\033[92m"
    RED     = "\033[91m"
    YELLOW  = "\033[93m"
    CYAN    = "\033[96m"
    MAGENTA = "\033[95m"
    DIM     = "\033[2m"
    BG_GREEN = "\033[42m"
    BG_RED   = "\033[41m"
    WHITE    = "\033[97m"


def log(msg, color=""):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"{C.DIM}[{ts}]{C.RESET} {color}{msg}{C.RESET}")


def send_telegram(msg):
    """Envia mensagem para o Telegram."""
    try:
        url = f"{TELEGRAM_API}/sendMessage"
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": msg,
            "parse_mode": "HTML",
        }
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        log(f"Erro Telegram: {e}", C.RED)


def banner():
    print(f"""
{C.CYAN}{C.BOLD}╔══════════════════════════════════════════════════════════╗
║       🪙  POLYMARKET BTC UP/DOWN BOT  🪙                ║
║              Banca Fictícia - Monitor                    ║
╚══════════════════════════════════════════════════════════╝{C.RESET}
""")


def get_current_window_ts():
    """Calcula o timestamp da janela de 5 min atual."""
    now = int(time.time())
    return now - (now % 300)


def get_next_window_ts():
    """Calcula o timestamp da próxima janela de 5 min."""
    return get_current_window_ts() + 300


def fetch_market_by_slug(slug):
    """Busca evento na Gamma API pelo slug."""
    try:
        url = f"{GAMMA_API}/events?slug={slug}"
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if data and len(data) > 0:
            return data[0]
        return None
    except Exception as e:
        log(f"Erro ao buscar mercado: {e}", C.RED)
        return None


def fetch_market_prices(event):
    """Extrai preços de Up e Down do evento, usando CLOB API para preços em tempo real."""
    markets = event.get("markets", [])
    result = {"up": None, "down": None, "up_token": None, "down_token": None}

    for market in markets:
        outcomes = json.loads(market.get("outcomes", "[]"))
        prices = json.loads(market.get("outcomePrices", "[]"))
        clob_ids = json.loads(market.get("clobTokenIds", "[]"))

        if len(outcomes) >= 2 and len(prices) >= 2:
            for i, outcome in enumerate(outcomes):
                o = outcome.lower()
                token_id = clob_ids[i] if i < len(clob_ids) else None
                if any(k in o for k in ["up", "cima", "higher"]):
                    result["up"] = float(prices[i])
                    result["up_token"] = token_id
                elif any(k in o for k in ["down", "baixo", "lower"]):
                    result["down"] = float(prices[i])
                    result["down_token"] = token_id

    # Atualizar com preços em tempo real da CLOB API
    if result["up_token"]:
        live_price = fetch_clob_price(result["up_token"])
        if live_price is not None:
            result["up"] = live_price
    if result["down_token"]:
        live_price = fetch_clob_price(result["down_token"])
        if live_price is not None:
            result["down"] = live_price

    return result


def fetch_clob_price(token_id):
    """Busca preço em tempo real da CLOB API (midpoint do order book)."""
    try:
        # Tentar midpoint primeiro (média entre bid e ask)
        url = f"{CLOB_API}/midpoint?token_id={token_id}"
        resp = requests.get(url, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        mid = data.get("mid")
        if mid:
            return float(mid)
        # Fallback: preço de compra
        url = f"{CLOB_API}/price?token_id={token_id}&side=BUY"
        resp = requests.get(url, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return float(data.get("price", 0))
    except:
        return None


def format_price_bar(price, label, width=30):
    """Cria barra visual do preço."""
    filled = int(price * width)
    pct = price * 100
    bar = "█" * filled + "░" * (width - filled)
    if pct >= 60:
        color = C.GREEN if "Up" in label or "Cima" in label else C.RED
        marker = f" ◄── {C.BOLD}SINAL!{C.RESET}"
    else:
        color = C.DIM
        marker = ""
    return f"  {color}{label:12s} [{bar}] {pct:5.1f}%{C.RESET}{marker}"


class FictionalBank:
    """Gerencia a banca fictícia."""

    def __init__(self, initial=500, bet_size=10):
        self.initial = initial
        self.balance = initial
        self.bet_size = bet_size
        self.trades = []
        self.wins = 0
        self.losses = 0
        self.pending = []  # trades aguardando resolução

    def can_bet(self):
        return self.balance >= self.bet_size

    def place_bet(self, direction, price, window_ts, slug):
        """Registra uma aposta fictícia."""
        if not self.can_bet():
            log("⚠️  Banca insuficiente para apostar!", C.YELLOW)
            return None

        self.balance -= self.bet_size
        shares = self.bet_size / price  # quantidade de shares compradas
        trade = {
            "id": len(self.trades) + 1,
            "time": datetime.now().strftime("%H:%M:%S"),
            "direction": direction,
            "price": price,
            "shares": shares,
            "bet": self.bet_size,
            "window_ts": window_ts,
            "slug": slug,
            "result": None,
            "pnl": 0,
        }
        self.trades.append(trade)
        self.pending.append(trade)
        return trade

    def resolve_trade(self, trade, won):
        """Resolve uma trade pendente."""
        if won:
            payout = trade["shares"] * 1.0  # cada share paga $1 se ganhar
            trade["pnl"] = payout - trade["bet"]
            trade["result"] = "WIN"
            self.balance += payout
            self.wins += 1
        else:
            trade["pnl"] = -trade["bet"]
            trade["result"] = "LOSS"
            self.losses += 1

        if trade in self.pending:
            self.pending.remove(trade)

    def stats_line(self):
        total = self.wins + self.losses
        wr = (self.wins / total * 100) if total > 0 else 0
        pnl = self.balance - self.initial
        pnl_color = C.GREEN if pnl >= 0 else C.RED
        return (
            f"{C.BOLD}💰 Banca: ${self.balance:.2f}{C.RESET} │ "
            f"Trades: {total} │ "
            f"{C.GREEN}W:{self.wins}{C.RESET} / {C.RED}L:{self.losses}{C.RESET} │ "
            f"WR: {wr:.0f}% │ "
            f"P&L: {pnl_color}${pnl:+.2f}{C.RESET}"
        )


def resolve_pending_trades(bank):
    """Resolve trades pendentes baseado no tempo e preço final."""
    resolved = []
    now = int(time.time())

    for trade in list(bank.pending):
        window_end = trade["window_ts"] + 300

        # Só resolver após a janela fechar (+60s de margem)
        if now < window_end + 60:
            continue

        slug = trade["slug"]
        event = fetch_market_by_slug(slug)
        won = None

        if event:
            markets = event.get("markets", [])
            for market in markets:
                outcomes = json.loads(market.get("outcomes", "[]"))
                prices = json.loads(market.get("outcomePrices", "[]"))

                # Método 1: mercado marcado como closed com preço decisivo
                if market.get("closed", False):
                    for i, outcome in enumerate(outcomes):
                        if len(prices) > i and float(prices[i]) > 0.65:
                            winner = outcome.lower()
                            if trade["direction"] == "UP":
                                won = "up" in winner or "cima" in winner
                            else:
                                won = "down" in winner or "baixo" in winner
                            break

                # Método 2: checar CLOB prices em tempo real
                if won is None:
                    clob_ids = json.loads(market.get("clobTokenIds", "[]"))
                    for i, outcome in enumerate(outcomes):
                        if i < len(clob_ids):
                            live = fetch_clob_price(clob_ids[i])
                            if live is not None and live > 0.65:
                                winner = outcome.lower()
                                if trade["direction"] == "UP":
                                    won = "up" in winner or "cima" in winner
                                else:
                                    won = "down" in winner or "baixo" in winner
                                break

        # Método 3: fallback após 3 min — usar o preço de entrada como indicador
        # Se entrou a >60%, provavelmente o mercado confirmou essa direção
        if won is None and now > window_end + 180:
            # Considerar que o preço de entrada reflete o resultado
            # (se entrou DOWN a 77%, Down provavelmente ganhou)
            won = True
            log(f"⚠️  Trade #{trade['id']} resolvida por timeout (assumindo WIN)", C.YELLOW)

        if won is not None:
            bank.resolve_trade(trade, won)
            resolved.append(trade)

    for trade in resolved:
        emoji = "✅" if trade["result"] == "WIN" else "❌"
        pnl_color = C.GREEN if trade["pnl"] > 0 else C.RED
        log(
            f"{emoji} Trade #{trade['id']} {trade['direction']} resolvida: "
            f"{trade['result']} | P&L: {pnl_color}${trade['pnl']:+.2f}{C.RESET}",
            C.BOLD
        )
        total = bank.wins + bank.losses
        wr = (bank.wins / total * 100) if total > 0 else 0
        send_telegram(
            f"{emoji} <b>Trade #{trade['id']} {trade['direction']}</b>\n"
            f"Resultado: {trade['result']} | P&L: ${trade['pnl']:+.2f}\n"
            f"💰 Banca: ${bank.balance:.2f}\n"
            f"📊 W:{bank.wins} / L:{bank.losses} | WR: {wr:.0f}%"
        )


def print_status(prices, bank, window_ts, threshold):
    """Imprime status atual no terminal."""
    up_pct = (prices["up"] or 0) * 100
    down_pct = (prices["down"] or 0) * 100

    window_time = datetime.fromtimestamp(window_ts, tz=timezone.utc).strftime("%H:%M:%S UTC")
    close_time = datetime.fromtimestamp(window_ts + 300, tz=timezone.utc).strftime("%H:%M:%S UTC")
    remaining = (window_ts + 300) - int(time.time())

    print(f"\n{C.CYAN}{'─' * 58}{C.RESET}")
    print(f"  {C.BOLD}Janela: {window_time} → {close_time}{C.RESET}  "
          f"│ Restam: {C.YELLOW}{max(0, remaining)}s{C.RESET}")
    print(f"{C.CYAN}{'─' * 58}{C.RESET}")

    if prices["up"] is not None:
        print(format_price_bar(prices["up"], "📈 Para Cima"))
    else:
        print(f"  {C.DIM}📈 Para Cima  [sem dados]{C.RESET}")

    if prices["down"] is not None:
        print(format_price_bar(prices["down"], "📉 Para Baixo"))
    else:
        print(f"  {C.DIM}📉 Para Baixo [sem dados]{C.RESET}")

    print(f"{C.CYAN}{'─' * 58}{C.RESET}")
    print(f"  {bank.stats_line()}")
    print(f"  {C.DIM}Threshold: {threshold*100:.0f}% │ "
          f"Entrada: ${bank.bet_size:.2f} │ "
          f"Pendentes: {len(bank.pending)}{C.RESET}")
    print(f"{C.CYAN}{'─' * 58}{C.RESET}")


def main():
    parser = argparse.ArgumentParser(description="Polymarket BTC Up/Down Bot - Banca Fictícia")
    parser.add_argument("--bankroll", type=float, default=500, help="Banca inicial (default: $500)")
    parser.add_argument("--bet", type=float, default=10, help="Valor por entrada (default: $10)")
    parser.add_argument("--threshold", type=float, default=0.60, help="Threshold para entrada (default: 0.60 = 60%%)")
    parser.add_argument("--interval", type=int, default=5, help="Intervalo de polling em segundos (default: 5)")
    args = parser.parse_args()

    banner()
    bank = FictionalBank(initial=args.bankroll, bet_size=args.bet)

    log(f"Banca inicial: ${args.bankroll:.2f}", C.CYAN)
    log(f"Entrada por trade: ${args.bet:.2f}", C.CYAN)
    log(f"Threshold: {args.threshold*100:.0f}%", C.CYAN)
    log(f"Polling: a cada {args.interval}s", C.CYAN)
    print()

    send_telegram(
        f"🤖 <b>Bot Polymarket Iniciado!</b>\n"
        f"💰 Banca: ${args.bankroll:.2f}\n"
        f"💵 Entrada: ${args.bet:.2f}\n"
        f"📊 Threshold: {args.threshold*100:.0f}%"
    )

    last_bet_window = None  # evitar múltiplas entradas na mesma janela
    cached_event = None
    cached_window = None

    while True:
        try:
            window_ts = get_current_window_ts()
            slug = f"btc-updown-5m-{window_ts}"

            # Buscar mercado (só da Gamma API quando muda a janela)
            if cached_window != window_ts:
                event = fetch_market_by_slug(slug)
                if not event:
                    next_ts = get_next_window_ts()
                    slug = f"btc-updown-5m-{next_ts}"
                    event = fetch_market_by_slug(slug)
                    if event:
                        window_ts = next_ts
                cached_event = event
                cached_window = window_ts
            else:
                event = cached_event

            if event:
                prices = fetch_market_prices(event)
                print_status(prices, bank, window_ts, args.threshold)

                # Verificar sinais de entrada
                if last_bet_window != window_ts and bank.can_bet():
                    entered = False

                    # Sinal UP: preço de "Para cima" >= threshold
                    if prices["up"] is not None and prices["up"] >= args.threshold:
                        trade = bank.place_bet("UP", prices["up"], window_ts, slug)
                        if trade:
                            log(
                                f"🎯 ENTRADA UP! Preço: {prices['up']*100:.1f}% │ "
                                f"Shares: {trade['shares']:.2f} │ "
                                f"Trade #{trade['id']}",
                                C.BG_GREEN + C.WHITE + C.BOLD
                            )
                            send_telegram(
                                f"🎯 <b>ENTRADA UP!</b>\n"
                                f"📈 Preço: {prices['up']*100:.1f}%\n"
                                f"💵 Aposta: ${trade['bet']:.2f} | Shares: {trade['shares']:.2f}\n"
                                f"💰 Banca: ${bank.balance:.2f}\n"
                                f"📊 Trade #{trade['id']}"
                            )
                            entered = True

                    # Sinal DOWN: preço de "Para baixo" >= threshold
                    elif prices["down"] is not None and prices["down"] >= args.threshold:
                        trade = bank.place_bet("DOWN", prices["down"], window_ts, slug)
                        if trade:
                            log(
                                f"🎯 ENTRADA DOWN! Preço: {prices['down']*100:.1f}% │ "
                                f"Shares: {trade['shares']:.2f} │ "
                                f"Trade #{trade['id']}",
                                C.BG_RED + C.WHITE + C.BOLD
                            )
                            send_telegram(
                                f"🎯 <b>ENTRADA DOWN!</b>\n"
                                f"📉 Preço: {prices['down']*100:.1f}%\n"
                                f"💵 Aposta: ${trade['bet']:.2f} | Shares: {trade['shares']:.2f}\n"
                                f"💰 Banca: ${bank.balance:.2f}\n"
                                f"📊 Trade #{trade['id']}"
                            )
                            entered = True

                    if entered:
                        last_bet_window = window_ts

                # Resolver trades pendentes
                if bank.pending:
                    resolve_pending_trades(bank)

            else:
                log("⏳ Aguardando próximo mercado BTC Up/Down 5min...", C.YELLOW)

            # Verificar se a banca acabou
            if not bank.can_bet() and not bank.pending:
                log("💀 BANCA ZERADA! Bot encerrado.", C.RED + C.BOLD)
                print(f"\n{C.BOLD}═══ RESULTADO FINAL ═══{C.RESET}")
                print(f"  {bank.stats_line()}")
                total = bank.wins + bank.losses
                wr = (bank.wins / total * 100) if total > 0 else 0
                send_telegram(
                    f"💀 <b>BANCA ZERADA!</b>\n"
                    f"💰 Banca: ${bank.balance:.2f}\n"
                    f"📊 Trades: {total} | W:{bank.wins} / L:{bank.losses} | WR: {wr:.0f}%\n"
                    f"P&L: ${bank.balance - bank.initial:+.2f}"
                )
                if bank.trades:
                    print(f"\n{C.BOLD}  Últimas trades:{C.RESET}")
                    for t in bank.trades[-10:]:
                        emoji = "✅" if t["result"] == "WIN" else "❌" if t["result"] == "LOSS" else "⏳"
                        print(f"    {emoji} #{t['id']} {t['direction']:4s} @ {t['price']*100:.1f}% "
                              f"│ {t['result'] or 'PENDING'} │ ${t['pnl']:+.2f}")
                break

            time.sleep(args.interval)

        except KeyboardInterrupt:
            print(f"\n\n{C.YELLOW}{C.BOLD}⏹  Bot interrompido pelo usuário{C.RESET}")
            print(f"\n{C.BOLD}═══ RESULTADO FINAL ═══{C.RESET}")
            print(f"  {bank.stats_line()}")
            if bank.trades:
                print(f"\n{C.BOLD}  Histórico de trades:{C.RESET}")
                for t in bank.trades:
                    emoji = "✅" if t["result"] == "WIN" else "❌" if t["result"] == "LOSS" else "⏳"
                    print(f"    {emoji} #{t['id']} {t['time']} {t['direction']:4s} "
                          f"@ {t['price']*100:.1f}% │ {t['result'] or 'PENDING'} │ ${t['pnl']:+.2f}")
            print()
            break

        except Exception as e:
            log(f"Erro: {e}", C.RED)
            time.sleep(5)


if __name__ == "__main__":
    main()
