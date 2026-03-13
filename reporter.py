"""
reporter.py — 리포트 생성

모든 출력을 logger로 → logs/trader.log에 기록됨
일일 리포트는 reports/ 폴더에 저장
"""

import os
from datetime import datetime
from tabulate import tabulate

import config
from logger import get_logger

log = get_logger("reporter")

os.makedirs(config.REPORT_DIR, exist_ok=True)


def format_signal_summary(indicators: dict, signal) -> str:
    from strategy import Signal

    sig_icon = {
        Signal.BUY:  "🟢 매수",
        Signal.SELL: "🔴 매도",
        Signal.HOLD: "⚪ 관망",
    }.get(signal.signal, "❓")

    lines = [
        f"━━━ BTC/KRW 분석 [{datetime.now().strftime('%H:%M:%S')}] ━━━",
        f"현재가   {signal.price:>15,.0f} 원",
        f"RSI(14)  {signal.rsi:>15.2f}" if signal.rsi else "RSI(14)       계산 중",
        f"MA20     {signal.ma_short:>15,.0f} 원" if signal.ma_short else "MA20          계산 중",
        f"MA60     {signal.ma_long:>15,.0f} 원"  if signal.ma_long  else "MA60          계산 중",
        f"MACD히스 {signal.macd_hist:>15,.0f}"   if signal.macd_hist else "MACD히스      계산 중",
        f"시그널   {sig_icon} (신뢰도 {signal.confidence*100:.0f}%)",
        f"근거     {signal.reason}",
    ]
    return "\n".join(lines)


def format_portfolio_status(status: dict) -> str:
    pnl       = status["total_pnl"]
    pnl_pct   = status["total_pnl_pct"]
    pnl_icon  = "🟢" if pnl >= 0 else "🔴"
    upnl_icon = "🟢" if status["unrealized_pnl"] >= 0 else "🔴"

    lines = [
        f"━━━ 포트폴리오 현황 ━━━",
        f"KRW 잔고   {status['krw_balance']:>13,.0f} 원",
        f"BTC 보유   {status['btc_volume']:>13.8f} BTC",
        f"BTC 평가   {status['btc_value']:>13,.0f} 원",
        f"총 평가금  {status['total_value']:>13,.0f} 원",
        f"총 손익    {pnl:>+12,.0f} 원 ({pnl_pct:+.2f}%) {pnl_icon}",
        f"미실현     {status['unrealized_pnl']:>+12,.0f} 원 ({status['unrealized_pct']:+.2f}%) {upnl_icon}",
        f"포지션     {status['position_ratio']:>12.1f} %",
        f"거래수     {status['trade_count']:>13} 회",
        f"이번시간   {status['trades_this_hour']:>11} / {config.MAX_TRADES_PER_HOUR} 회",
    ]
    if status["entry_price"]:
        lines.append(f"진입가     {status['entry_price']:>13,.0f} 원")
    return "\n".join(lines)


def log_signal_summary(indicators: dict, signal):
    """시그널 요약을 logger로 기록"""
    log.info("\n" + format_signal_summary(indicators, signal))


def log_portfolio_status(status: dict):
    """포트폴리오 현황을 logger로 기록"""
    log.info("\n" + format_portfolio_status(status))


def save_daily_report(status: dict, trades: list):
    """일일 리포트를 파일로 저장"""
    today    = datetime.now().strftime("%Y-%m-%d")
    filepath = os.path.join(config.REPORT_DIR, f"report_{today}.txt")

    lines = [
        f"📊 BTC 자동매매 일일 리포트 — {today}",
        "=" * 50,
        f"초기 자본    {config.PAPER_INITIAL_BALANCE:>12,.0f} 원",
        f"최종 평가금  {status['total_value']:>12,.0f} 원",
        f"총 손익      {status['total_pnl']:>+11,.0f} 원 ({status['total_pnl_pct']:+.2f}%)",
        f"총 거래 횟수 {status['trade_count']:>12} 회",
        "",
        "거래 내역:",
        "-" * 50,
    ]

    for t in trades:
        icon    = "🟢" if t.action == "BUY" else "🔴"
        pnl_str = f" | 손익 {t.pnl:+,.0f}원 ({t.pnl_pct:+.2f}%)" if t.action == "SELL" else ""
        lines.append(
            f"{icon} [{t.timestamp}] {t.action:4s} "
            f"{t.volume:.6f} BTC @ {t.price:,.0f}원{pnl_str}"
        )
        lines.append(f"   사유: {t.reason}")

    content = "\n".join(lines)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    log.info(f"일일 리포트 저장: {filepath}")
    return filepath, content
