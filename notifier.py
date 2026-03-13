"""
notifier.py — OpenClaw 채팅 알림

HEARTBEAT.md에 정의된 방식으로 알림 전달:
  봇이 logs/latest_signal.json 에 메시지를 쓰면
  heartbeat가 읽어서 테드에게 전달 후 삭제.
"""

import json
import os
from datetime import datetime

from logger import get_logger

log = get_logger("notifier")

SIGNAL_FILE = "logs/latest_signal.json"

# 알림 보낼 주기 (매 N 사이클마다 요약 전송)
SUMMARY_EVERY_N_CYCLES = 6  # 30분마다 (5분 * 6)


def _send(message: str):
    """latest_signal.json 에 메시지 기록 → heartbeat가 포워딩"""
    try:
        os.makedirs("logs", exist_ok=True)
        with open(SIGNAL_FILE, "w", encoding="utf-8") as f:
            json.dump({"message": message, "ts": datetime.now().isoformat()}, f)
        log.info(f"[알림 기록] {message[:60]}...")
    except Exception as e:
        log.warning(f"알림 파일 기록 오류: {e}")


def notify_signal(signal, status: dict):
    """매수/매도 시그널 발생 시 즉시 알림"""
    from strategy import Signal

    if signal.signal == Signal.HOLD:
        return  # 관망은 알림 안 보냄

    icon = "🟢" if signal.signal == Signal.BUY else "🔴"
    action = "매수" if signal.signal == Signal.BUY else "매도"

    msg = (
        f"{icon} **BTC {action} 시그널**\n"
        f"가격: {signal.price:,.0f}원\n"
        f"RSI: {signal.rsi:.1f} | 신뢰도: {signal.confidence*100:.0f}%\n"
        f"근거: {signal.reason}"
    )
    log.info(f"시그널 알림: {action} @ {signal.price:,.0f}원")
    _send(msg)


def notify_trade(record, action: str):
    """실제 거래 체결 시 알림"""
    icon = "🟢" if action == "BUY" else "🔴"
    pnl_str = ""
    if action == "SELL" and record.pnl != 0:
        p_icon  = "📈" if record.pnl >= 0 else "📉"
        pnl_str = f"\n손익: {record.pnl:+,.0f}원 ({record.pnl_pct:+.2f}%) {p_icon}"

    msg = (
        f"{icon} **[페이퍼] BTC {action} 체결**\n"
        f"{record.volume:.6f} BTC @ {record.price:,.0f}원\n"
        f"금액: {record.krw_amount:,.0f}원{pnl_str}\n"
        f"잔고: {record.balance_krw:,.0f}원 KRW"
    )
    _send(msg)


def notify_summary(cycle: int, status: dict, signal):
    """주기적 요약 알림 (30분마다)"""
    pnl      = status["total_pnl"]
    pnl_pct  = status["total_pnl_pct"]
    p_icon   = "📈" if pnl >= 0 else "📉"

    from strategy import Signal
    sig_map = {Signal.BUY: "🟢 매수", Signal.SELL: "🔴 매도", Signal.HOLD: "⚪ 관망"}
    sig_str = sig_map.get(signal.signal, "❓")

    rsi_str_val = f"{signal.rsi:.1f}" if signal.rsi else "N/A"
    msg = (
        f"📊 **BTC 봇 현황** (사이클 #{cycle})\n"
        f"현재가: {signal.price:,.0f}원\n"
        f"RSI: {rsi_str_val}\n"
        f"시그널: {sig_str}\n"
        f"총 평가금: {status['total_value']:,.0f}원\n"
        f"손익: {pnl:+,.0f}원 ({pnl_pct:+.2f}%) {p_icon}\n"
        f"거래: {status['trade_count']}회 | 포지션: {status['position_ratio']:.1f}%"
    )
    _send(msg)
