"""
risk_manager.py — 리스크 관리 모듈

- 시간당 최대 거래 횟수 제한
- 1회 거래 금액 상한 (총 자본의 X%)
- 최대 포지션 비율 제한
- 스탑로스 / 익절 계산
"""

from datetime import datetime, timedelta
from collections import deque
from dataclasses import dataclass
from typing import Optional

import config
from logger import get_logger

log = get_logger("risk_manager")


@dataclass
class RiskCheckResult:
    allowed:  bool
    reason:   str
    order_krw: Optional[float] = None  # 실제 주문 가능 금액 (KRW)


class RiskManager:
    def __init__(self):
        # 최근 1시간 거래 타임스탬프 추적
        self._trade_times: deque = deque()
        # 트레일링 스탑용 고점 추적
        self._peak_price: Optional[float] = None

    # ─────────────────────────────────────────
    # 내부 유틸
    # ─────────────────────────────────────────
    def _cleanup_old_trades(self):
        """1시간 이전 거래 기록 제거"""
        cutoff = datetime.now() - timedelta(hours=1)
        while self._trade_times and self._trade_times[0] < cutoff:
            self._trade_times.popleft()

    # ─────────────────────────────────────────
    # 매수 리스크 체크
    # ─────────────────────────────────────────
    def check_buy(
        self,
        total_balance: float,   # 총 평가금 (현금 + 보유 BTC 평가)
        krw_balance:   float,   # 보유 KRW
        btc_value:     float,   # 보유 BTC 평가액 (KRW)
    ) -> RiskCheckResult:

        self._cleanup_old_trades()

        # 1. 시간당 거래 횟수 제한
        if len(self._trade_times) >= config.MAX_TRADES_PER_HOUR:
            return RiskCheckResult(
                allowed=False,
                reason=f"시간당 최대 거래 횟수 초과 ({config.MAX_TRADES_PER_HOUR}회/시간)"
            )

        # 2. 최대 포지션 비율 체크
        if total_balance > 0:
            current_position_ratio = btc_value / total_balance
            if current_position_ratio >= config.MAX_TOTAL_POSITION:
                return RiskCheckResult(
                    allowed=False,
                    reason=f"최대 포지션 비율 초과 (현재 {current_position_ratio*100:.1f}% >= 한도 {config.MAX_TOTAL_POSITION*100:.0f}%)"
                )

        # 3. 주문 가능 금액 계산
        max_order = total_balance * config.MAX_POSITION_RATIO
        available  = min(max_order, krw_balance)

        if available < 5000:  # 업비트 최소 주문 금액
            return RiskCheckResult(
                allowed=False,
                reason=f"주문 가능 금액 부족 (최소 5,000원, 현재 {available:,.0f}원)"
            )

        return RiskCheckResult(
            allowed=True,
            reason="리스크 체크 통과",
            order_krw=round(available, -2)  # 100원 단위 반올림
        )

    # ─────────────────────────────────────────
    # 매도 리스크 체크
    # ─────────────────────────────────────────
    def check_sell(
        self,
        btc_volume: float,      # 보유 BTC 수량
        btc_price:  float,      # 현재 BTC 가격
    ) -> RiskCheckResult:

        self._cleanup_old_trades()

        # 1. 시간당 거래 횟수 제한
        if len(self._trade_times) >= config.MAX_TRADES_PER_HOUR:
            return RiskCheckResult(
                allowed=False,
                reason=f"시간당 최대 거래 횟수 초과 ({config.MAX_TRADES_PER_HOUR}회/시간)"
            )

        # 2. 보유 BTC 확인
        if btc_volume <= 0:
            return RiskCheckResult(
                allowed=False,
                reason="보유 BTC 없음"
            )

        # 3. 1회 최대 매도 수량 (총 보유의 MAX_POSITION_RATIO)
        sell_volume = btc_volume * config.MAX_POSITION_RATIO
        sell_value  = sell_volume * btc_price

        if sell_value < 5000:
            return RiskCheckResult(
                allowed=False,
                reason=f"매도 금액 부족 (최소 5,000원, 현재 {sell_value:,.0f}원)"
            )

        return RiskCheckResult(
            allowed=True,
            reason="리스크 체크 통과",
            order_krw=sell_value
        )

    # ─────────────────────────────────────────
    # 손절/익절 체크 (트레일링 스탑 포함)
    # ─────────────────────────────────────────
    def check_stop_take(
        self,
        entry_price:   float,
        current_price: float,
    ) -> tuple[bool, str]:
        """
        Returns: (should_exit, reason)

        체크 순서:
          1. 손절 (고정 -3%)
          2. 익절 (고정 +2.5%)
          3. 트레일링 스탑 (고점 대비 -2%, 수익 구간에서만 발동)
        """
        pnl_ratio = (current_price - entry_price) / entry_price

        # 1. 손절 (고정)
        if pnl_ratio <= config.STOP_LOSS_RATIO:
            self._peak_price = None
            return True, f"손절 {pnl_ratio*100:.2f}% (기준: {config.STOP_LOSS_RATIO*100:.0f}%)"

        # 2. 익절 (고정)
        if pnl_ratio >= config.TAKE_PROFIT_RATIO:
            self._peak_price = None
            return True, f"익절 +{pnl_ratio*100:.2f}% (기준: +{config.TAKE_PROFIT_RATIO*100:.0f}%)"

        # 3. 트레일링 스탑
        #    활성화 조건: 고점이 진입가 대비 trailing_ratio 이상 올라간 적 있을 때
        #    발동 조건:   현재가가 고점 대비 trailing_ratio 이상 하락
        trailing_ratio = getattr(config, "TRAILING_STOP_RATIO", 0.02)

        # 고점 갱신 (수익 구간이면 항상 갱신)
        if pnl_ratio > 0:
            if self._peak_price is None or current_price > self._peak_price:
                self._peak_price = current_price
                log.debug(f"트레일링 고점 갱신: {self._peak_price:,.0f}원")

        # 트레일링 스탑 발동 체크
        # 고점이 진입가 대비 trailing_ratio 이상 올라간 적 있어야 활성화
        if self._peak_price and self._peak_price >= entry_price * (1 + trailing_ratio):
            drop_from_peak = (current_price - self._peak_price) / self._peak_price
            if drop_from_peak <= -trailing_ratio:
                peak_snapshot = self._peak_price
                self._peak_price = None
                return True, (
                    f"트레일링 스탑 발동 "
                    f"(고점 {peak_snapshot:,.0f}원 대비 {drop_from_peak*100:.2f}%, "
                    f"기준: -{trailing_ratio*100:.0f}%)"
                )

        peak_str = f" | 트레일링 고점: {self._peak_price:,.0f}원" if self._peak_price else ""
        return False, f"보유 중 ({pnl_ratio*100:+.2f}%){peak_str}"

    def reset_trailing(self):
        """포지션 청산 후 트레일링 스탑 상태 초기화"""
        self._peak_price = None

    # ─────────────────────────────────────────
    # 거래 기록 (호출 후 반드시 실행)
    # ─────────────────────────────────────────
    def record_trade(self):
        """실제 거래 완료 후 호출 — 횟수 카운터 업데이트"""
        self._trade_times.append(datetime.now())
        log.info(f"거래 기록됨. 지난 1시간 거래 횟수: {len(self._trade_times)}/{config.MAX_TRADES_PER_HOUR}")

    def trades_this_hour(self) -> int:
        self._cleanup_old_trades()
        return len(self._trade_times)
