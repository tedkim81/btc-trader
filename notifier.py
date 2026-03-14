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


def notify_sentiment(sentiment):
    """센티먼트 업데이트 알림"""
    if sentiment is None:
        return
    try:
        fg_icon = {
            range(0,  21): "😱",
            range(21, 41): "😨",
            range(41, 61): "😐",
            range(61, 81): "😏",
            range(81, 101): "🤑",
        }
        icon = "😐"
        for r, i in fg_icon.items():
            if sentiment.fg_value in r:
                icon = i
                break

        score_bar = "●" * abs(int(sentiment.total_score)) if sentiment.total_score != 0 else "○"
        score_dir = "매수우호 ▲" if sentiment.total_score > 0 else ("매도우호 ▼" if sentiment.total_score < 0 else "중립")

        qqq_str = f"나스닥 {sentiment.qqq_ret:+.1f}%" if sentiment.qqq_ret is not None else ""
        dxy_str = f"DXY {sentiment.dxy_ret:+.1f}%" if sentiment.dxy_ret is not None else ""
        macro_line = " | ".join(filter(None, [qqq_str, dxy_str]))

        msg = (
            f"🌡️ **시장 센티먼트 업데이트**\n"
            f"{icon} 공포탐욕: {sentiment.fg_value} ({sentiment.fg_label})\n"
        )
        if macro_line:
            msg += f"📈 매크로: {macro_line}\n"
        msg += (
            f"📊 통합점수: {sentiment.total_score:+.1f} → {score_dir}"
        )
        _send(msg)
        log.info(f"센티먼트 알림 발송: FG={sentiment.fg_value}, 점수={sentiment.total_score:+.1f}")
    except Exception as e:
        log.warning(f"센티먼트 알림 오류: {e}")


def notify_strategy_comparison(all_statuses: dict, active_name: str, cycle: int):
    """전략 비교 알림"""
    ranked = sorted(all_statuses.items(), key=lambda x: x[1]["total_pnl_pct"], reverse=True)
    lines = [f"🏆 **전략 비교** (사이클 #{cycle})"]
    for i, (name, st) in enumerate(ranked):
        medal = ["🥇", "🥈", "🥉"][i] if i < 3 else f"{i+1}."
        marker = " ← 활성" if name == active_name else ""
        p_icon = "📈" if st["total_pnl"] >= 0 else "📉"
        lines.append(
            f"{medal} {name}: {st['total_pnl_pct']:+.2f}% "
            f"({st['total_pnl']:+,.0f}원) "
            f"거래 {st['trade_count']}회 {p_icon}{marker}"
        )
    _send("\n".join(lines))


def notify_summary(cycle: int, status: dict, signal, sentiment=None):
    """주기적 요약 알림 (30분마다)"""
    pnl      = status["total_pnl"]
    pnl_pct  = status["total_pnl_pct"]
    p_icon   = "📈" if pnl >= 0 else "📉"

    from strategy import Signal
    sig_map = {Signal.BUY: "🟢 매수", Signal.SELL: "🔴 매도", Signal.HOLD: "⚪ 관망"}
    sig_str = sig_map.get(signal.signal, "❓")

    rsi_str_val = f"{signal.rsi:.1f}" if signal.rsi else "N/A"

    # 센티먼트 정보 추가
    sentiment_line = ""
    if sentiment is not None:
        fg_icon_map = ["😱","😨","😐","😏","🤑"]
        fi = min(sentiment.fg_value // 20, 4)
        sentiment_line = (
            f"\n{fg_icon_map[fi]} 공포탐욕: {sentiment.fg_value} | "
            f"센티먼트: {sentiment.total_score:+.1f}"
        )

    msg = (
        f"📊 **BTC 봇 현황** (사이클 #{cycle})\n"
        f"현재가: {signal.price:,.0f}원\n"
        f"RSI: {rsi_str_val}\n"
        f"시그널: {sig_str}\n"
        f"총 평가금: {status['total_value']:,.0f}원\n"
        f"손익: {pnl:+,.0f}원 ({pnl_pct:+.2f}%) {p_icon}\n"
        f"거래: {status['trade_count']}회 | 포지션: {status['position_ratio']:.1f}%"
        f"{sentiment_line}"
    )
    _send(msg)
