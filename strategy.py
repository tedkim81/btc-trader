"""
strategy.py — 매매 전략 및 시그널 생성

Phase 1 전략: RSI + 이동평균 + MACD 조합
추후 전략 추가를 위해 Strategy 베이스 클래스로 설계
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional
import pandas as pd

import config
from logger import get_logger

log = get_logger("strategy")


class Signal(Enum):
    BUY  = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class TradeSignal:
    signal:    Signal
    reason:    str
    price:     float
    rsi:       Optional[float]
    ma_short:  Optional[float]
    ma_long:   Optional[float]
    macd_hist: Optional[float]
    confidence: float  # 0.0 ~ 1.0 (신호 강도)


# ─────────────────────────────────────────
# 베이스 전략 클래스
# ─────────────────────────────────────────

class BaseStrategy:
    def analyze(self, df: pd.DataFrame) -> TradeSignal:
        raise NotImplementedError


# ─────────────────────────────────────────
# Phase 1 기본 전략
# ─────────────────────────────────────────

class RSIMACDStrategy(BaseStrategy):
    """
    매수 조건 (RSI 단독 또는 복합):
      1. RSI < RSI_OVERSOLD (45) — 과매도 구간 (단독 매수 가능)
      2. MACD 히스토그램이 음수 → 양수로 전환 (모멘텀 반전, 신뢰도 가산)
      3. 현재가 > MA_SHORT (추세 확인, 신뢰도 가산)

    매도 조건 (하나라도 충족 시):
      1. RSI > RSI_OVERBOUGHT (65) — 과매수 구간
      2. MACD 히스토그램이 양수 → 음수로 전환
      3. 현재가 < MA_SHORT AND RSI > 50
    """

    name = "RSI+MACD"

    def analyze(self, df: pd.DataFrame) -> TradeSignal:
        if len(df) < config.MACD_SLOW + config.MACD_SIGNAL + 5:
            return TradeSignal(
                signal=Signal.HOLD,
                reason="데이터 부족",
                price=float(df["close"].iloc[-1]),
                rsi=None, ma_short=None, ma_long=None, macd_hist=None,
                confidence=0.0
            )

        cur   = df.iloc[-1]   # 현재 캔들
        prev  = df.iloc[-2]   # 직전 캔들

        price     = float(cur["close"])
        rsi_val   = float(cur["rsi"])      if not pd.isna(cur["rsi"])      else None
        ma_short  = float(cur["ma_short"]) if not pd.isna(cur["ma_short"]) else None
        ma_long   = float(cur["ma_long"])  if not pd.isna(cur["ma_long"])  else None
        macd_hist = float(cur["macd_hist"]) if not pd.isna(cur["macd_hist"]) else None
        prev_hist = float(prev["macd_hist"]) if not pd.isna(prev["macd_hist"]) else None

        if rsi_val is None or macd_hist is None:
            return TradeSignal(
                signal=Signal.HOLD, reason="지표 계산 불충분",
                price=price, rsi=rsi_val, ma_short=ma_short,
                ma_long=ma_long, macd_hist=macd_hist, confidence=0.0
            )

        # ── 매수 조건 평가 ──────────────────────
        buy_conditions = []

        # 조건 1: RSI 과매도
        if rsi_val <= config.RSI_OVERSOLD:
            buy_conditions.append(f"RSI={rsi_val:.1f} (과매도)")

        # 조건 2: MACD 히스토그램 전환 (음→양)
        if prev_hist is not None and prev_hist < 0 and macd_hist >= 0:
            buy_conditions.append(f"MACD 히스토그램 반전(↑)")

        # 조건 3: 가격 > MA_SHORT (단기 상승 추세)
        if ma_short and price > ma_short:
            buy_conditions.append(f"가격>MA{config.MA_SHORT}")

        # ── 매도 조건 평가 ──────────────────────
        sell_conditions = []

        # 조건 1: RSI 과매수
        if rsi_val >= config.RSI_OVERBOUGHT:
            sell_conditions.append(f"RSI={rsi_val:.1f} (과매수)")

        # 조건 2: MACD 히스토그램 전환 (양→음)
        if prev_hist is not None and prev_hist > 0 and macd_hist <= 0:
            sell_conditions.append(f"MACD 히스토그램 반전(↓)")

        # 조건 3: 가격 < MA_SHORT AND RSI > 50
        if ma_short and price < ma_short and rsi_val > 50:
            sell_conditions.append(f"가격<MA{config.MA_SHORT} & RSI>{50}")

        # ── 시그널 결정 ──────────────────────────
        # 매수: RSI 과매도 단독으로도 매수 가능 (조건 많을수록 신뢰도 상승)
        if rsi_val <= config.RSI_OVERSOLD and len(buy_conditions) >= 1:
            confidence = min(len(buy_conditions) / 3.0, 1.0)
            return TradeSignal(
                signal=Signal.BUY,
                reason=" | ".join(buy_conditions),
                price=price, rsi=rsi_val, ma_short=ma_short,
                ma_long=ma_long, macd_hist=macd_hist,
                confidence=round(confidence, 2)
            )

        # 매도: 조건 1(RSI 과매수) 또는 (조건 2 + 3 동시)
        if rsi_val >= config.RSI_OVERBOUGHT or len(sell_conditions) >= 2:
            confidence = min(len(sell_conditions) / 3.0, 1.0)
            return TradeSignal(
                signal=Signal.SELL,
                reason=" | ".join(sell_conditions),
                price=price, rsi=rsi_val, ma_short=ma_short,
                ma_long=ma_long, macd_hist=macd_hist,
                confidence=round(confidence, 2)
            )

        return TradeSignal(
            signal=Signal.HOLD,
            reason="조건 미충족",
            price=price, rsi=rsi_val, ma_short=ma_short,
            ma_long=ma_long, macd_hist=macd_hist,
            confidence=0.0
        )


# ─────────────────────────────────────────
# 전략 레지스트리 (향후 전략 추가용)
# ─────────────────────────────────────────

STRATEGIES = {
    "rsi_macd": RSIMACDStrategy,
}

def get_strategy(name: str = "rsi_macd") -> BaseStrategy:
    cls = STRATEGIES.get(name)
    if not cls:
        raise ValueError(f"알 수 없는 전략: {name}. 사용 가능: {list(STRATEGIES.keys())}")
    return cls()
