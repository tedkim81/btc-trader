"""
paper_trader.py — 페이퍼 트레이딩 엔진

실제 주문 없이 가상 잔고로 시뮬레이션
모든 거래는 CSV 로그로 기록됨
"""

import csv
import os
import shutil
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional

import config
from risk_manager import RiskManager
from strategy import Signal, TradeSignal
from logger import get_logger

log = get_logger("paper_trader")

os.makedirs("logs", exist_ok=True)
os.makedirs("logs/archive", exist_ok=True)


@dataclass
class Position:
    """보유 포지션 정보"""
    entry_price:  float
    volume:       float    # BTC 수량
    entry_time:   datetime
    entry_reason: str


@dataclass
class TradeRecord:
    """거래 기록"""
    timestamp:   str
    action:      str       # BUY / SELL / STOP_LOSS / TAKE_PROFIT
    price:       float
    volume:      float
    krw_amount:  float
    fee:         float
    pnl:         float     # 이번 거래 손익 (매도 시)
    pnl_pct:     float
    reason:      str
    balance_krw: float
    balance_btc: float
    total_value: float
    session_id:  str = ""  # 세션 구분용


class PaperTrader:
    def __init__(self, strategy_name: str = "default", log_trades: bool = True):
        self.strategy_name = strategy_name
        self.krw_balance: float = config.PAPER_INITIAL_BALANCE
        self.btc_volume:  float = 0.0
        self.position:    Optional[Position] = None
        self.risk_manager = RiskManager()
        self.trade_history: list[TradeRecord] = []
        self.session_id: str = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._log_trades = log_trades

        trade_file = config.TRADE_LOG_FILE
        if strategy_name != "default":
            base, ext = os.path.splitext(trade_file)
            trade_file = f"{base}_{strategy_name}{ext}"
        self._trade_log_file = trade_file

        if log_trades:
            self._archive_previous_trades()
            self._init_csv()

        log.info(f"페이퍼 트레이더[{strategy_name}] 시작 — 초기 잔고: {self.krw_balance:,.0f} KRW")

    def _archive_previous_trades(self):
        """이전 세션의 trades CSV를 타임스탬프 붙여 아카이브"""
        if os.path.exists(self._trade_log_file):
            with open(self._trade_log_file, "r", encoding="utf-8") as f:
                lines = f.readlines()
            if len(lines) <= 1:
                os.remove(self._trade_log_file)
                return

            try:
                first_trade_ts = lines[1].split(",")[0].replace(" ", "_").replace(":", "")[:15]
            except Exception:
                first_trade_ts = "unknown"

            archive_name = f"logs/archive/trades_{self.strategy_name}_{first_trade_ts}.csv"
            shutil.move(self._trade_log_file, archive_name)
            log.info(f"[{self.strategy_name}] 이전 거래 아카이브: {archive_name}")

    def _init_csv(self):
        with open(self._trade_log_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "timestamp", "action", "price", "volume", "krw_amount",
                "fee", "pnl", "pnl_pct", "reason",
                "balance_krw", "balance_btc", "total_value", "session_id"
            ])

    def _append_csv(self, record: TradeRecord):
        if not self._log_trades:
            return
        with open(self._trade_log_file, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                record.timestamp, record.action,
                f"{record.price:.0f}", f"{record.volume:.8f}",
                f"{record.krw_amount:.0f}", f"{record.fee:.0f}",
                f"{record.pnl:.0f}", f"{record.pnl_pct:.2f}",
                record.reason,
                f"{record.balance_krw:.0f}", f"{record.balance_btc:.8f}",
                f"{record.total_value:.0f}", record.session_id
            ])

    # ─────────────────────────────────────────
    # 잔고 / 포지션 조회
    # ─────────────────────────────────────────

    def total_value(self, current_price: float) -> float:
        return self.krw_balance + self.btc_volume * current_price

    def position_ratio(self, current_price: float) -> float:
        total = self.total_value(current_price)
        return (self.btc_volume * current_price / total) if total > 0 else 0.0

    def unrealized_pnl(self, current_price: float) -> tuple[float, float]:
        """미실현 손익 (KRW, %)"""
        if not self.position:
            return 0.0, 0.0
        cost  = self.position.entry_price * self.btc_volume
        value = current_price * self.btc_volume
        pnl   = value - cost
        pct   = pnl / cost * 100 if cost > 0 else 0.0
        return pnl, pct

    # ─────────────────────────────────────────
    # 매수
    # ─────────────────────────────────────────

    def buy(self, signal: TradeSignal) -> Optional[TradeRecord]:
        price = signal.price
        total = self.total_value(price)
        btc_val = self.btc_volume * price

        check = self.risk_manager.check_buy(
            total_balance=total,
            krw_balance=self.krw_balance,
            btc_value=btc_val
        )

        if not check.allowed:
            log.warning(f"[매수 거부] {check.reason}")
            return None

        krw_amount = check.order_krw
        fee        = krw_amount * config.PAPER_FEE_RATE
        net_krw    = krw_amount - fee
        volume     = net_krw / price

        self.krw_balance -= krw_amount
        self.btc_volume  += volume

        # 평균 단가 계산 (기존 포지션이 있을 경우)
        if self.position:
            total_cost  = self.position.entry_price * (self.btc_volume - volume) + price * volume
            avg_price   = total_cost / self.btc_volume
            self.position.entry_price = avg_price
        else:
            self.position = Position(
                entry_price=price,
                volume=volume,
                entry_time=datetime.now(),
                entry_reason=signal.reason
            )

        self.risk_manager.record_trade()

        record = TradeRecord(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            action="BUY",
            price=price,
            volume=volume,
            krw_amount=krw_amount,
            fee=fee,
            pnl=0.0,
            pnl_pct=0.0,
            reason=signal.reason,
            balance_krw=self.krw_balance,
            balance_btc=self.btc_volume,
            total_value=self.total_value(price),
            session_id=self.session_id,
        )
        self.trade_history.append(record)
        self._append_csv(record)

        log.info(
            f"[매수 ✅] {krw_amount:,.0f}원 → {volume:.8f} BTC @ {price:,.0f}원 "
            f"(수수료 {fee:,.0f}원) | {signal.reason}"
        )
        return record

    # ─────────────────────────────────────────
    # 매도
    # ─────────────────────────────────────────

    def sell(self, signal: TradeSignal, reason: str = None) -> Optional[TradeRecord]:
        price  = signal.price
        reason = reason or signal.reason

        check = self.risk_manager.check_sell(
            btc_volume=self.btc_volume,
            btc_price=price
        )

        if not check.allowed:
            log.warning(f"[매도 거부] {check.reason}")
            return None

        # 1회 최대 매도 비율만큼만 매도
        sell_volume = self.btc_volume * config.MAX_POSITION_RATIO
        krw_amount  = sell_volume * price
        fee         = krw_amount * config.PAPER_FEE_RATE
        net_krw     = krw_amount - fee

        pnl, pnl_pct = 0.0, 0.0
        if self.position:
            cost    = self.position.entry_price * sell_volume
            pnl     = net_krw - cost
            pnl_pct = pnl / cost * 100 if cost > 0 else 0.0

        self.btc_volume  -= sell_volume
        self.krw_balance += net_krw

        if self.btc_volume < 1e-8:
            self.btc_volume = 0.0
            self.position   = None
            self.risk_manager.reset_trailing()

        self.risk_manager.record_trade()

        record = TradeRecord(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            action="SELL",
            price=price,
            volume=sell_volume,
            krw_amount=krw_amount,
            fee=fee,
            pnl=pnl,
            pnl_pct=pnl_pct,
            reason=reason,
            balance_krw=self.krw_balance,
            balance_btc=self.btc_volume,
            total_value=self.total_value(price),
            session_id=self.session_id,
        )
        self.trade_history.append(record)
        self._append_csv(record)

        pnl_emoji = "🟢" if pnl >= 0 else "🔴"
        log.info(
            f"[매도 {pnl_emoji}] {sell_volume:.8f} BTC @ {price:,.0f}원 "
            f"→ {net_krw:,.0f}원 (손익 {pnl:+,.0f}원 / {pnl_pct:+.2f}%) | {reason}"
        )
        return record

    # ─────────────────────────────────────────
    # 손절 / 익절 자동 체크
    # ─────────────────────────────────────────

    def check_stop_take(self, current_price: float, signal: TradeSignal) -> Optional[TradeRecord]:
        """포지션 보유 중일 때 손절/익절 조건 체크"""
        if not self.position:
            return None

        should_exit, reason = self.risk_manager.check_stop_take(
            entry_price=self.position.entry_price,
            current_price=current_price
        )

        if should_exit:
            return self.sell(signal, reason=reason)
        return None

    # ─────────────────────────────────────────
    # 상태 출력
    # ─────────────────────────────────────────

    def status(self, current_price: float) -> dict:
        total = self.total_value(current_price)
        init  = config.PAPER_INITIAL_BALANCE
        pnl   = total - init
        pct   = pnl / init * 100

        unrealized, unrealized_pct = self.unrealized_pnl(current_price)

        return {
            "krw_balance":     self.krw_balance,
            "btc_volume":      self.btc_volume,
            "btc_value":       self.btc_volume * current_price,
            "total_value":     total,
            "total_pnl":       pnl,
            "total_pnl_pct":   pct,
            "unrealized_pnl":  unrealized,
            "unrealized_pct":  unrealized_pct,
            "position_ratio":  self.position_ratio(current_price) * 100,
            "entry_price":     self.position.entry_price if self.position else None,
            "trade_count":     len(self.trade_history),
            "trades_this_hour": self.risk_manager.trades_this_hour(),
        }
