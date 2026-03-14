"""
strategy.py — 매매 전략 및 시그널 생성

전략 목록:
  1. RSIMACDStrategy   — RSI + MACD + 센티먼트 (기본 전략)
  2. RSIOnlyStrategy   — RSI 단독 (표준 30/70)
  3. MACDCrossStrategy — MACD 라인 크로스오버
  4. BollingerStrategy — 볼린저밴드 바운스
  5. GoldenCrossStrategy — MA 골든/데드크로스
  6. TripleStrategy    — RSI + MACD + BB 복합 점수

모든 전략은 BaseStrategy를 상속하며 STRATEGIES 레지스트리에 등록.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, TYPE_CHECKING
import pandas as pd

import config
from logger import get_logger

if TYPE_CHECKING:
    from sentiment import SentimentData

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
    sentiment_score: Optional[float] = None
    fg_value:        Optional[int]   = None
    fg_label:        Optional[str]   = None


# ─────────────────────────────────────────
# 베이스 전략 클래스
# ─────────────────────────────────────────

class BaseStrategy:
    name = "base"

    def analyze(self, df: pd.DataFrame, sentiment=None) -> TradeSignal:
        raise NotImplementedError

    def _extract(self, df: pd.DataFrame) -> dict:
        """공통 지표값 추출 헬퍼. 데이터 부족 시 None 반환."""
        if len(df) < config.MACD_SLOW + config.MACD_SIGNAL + 5:
            return None
        cur  = df.iloc[-1]
        prev = df.iloc[-2]
        def _v(col):
            return float(cur[col]) if col in cur and not pd.isna(cur[col]) else None
        def _pv(col):
            return float(prev[col]) if col in prev and not pd.isna(prev[col]) else None
        return {
            "price": float(cur["close"]),
            "rsi": _v("rsi"),
            "ma_short": _v("ma_short"),
            "ma_long": _v("ma_long"),
            "ema_short": _v("ema_short"),
            "macd": _v("macd"),
            "macd_signal": _v("macd_signal"),
            "macd_hist": _v("macd_hist"),
            "prev_macd": _pv("macd"),
            "prev_macd_signal": _pv("macd_signal"),
            "prev_hist": _pv("macd_hist"),
            "bb_upper": _v("bb_upper"),
            "bb_mid": _v("bb_mid"),
            "bb_lower": _v("bb_lower"),
            "prev_ma_short": _pv("ma_short"),
            "prev_ma_long": _pv("ma_long"),
        }

    def _hold(self, df, reason="데이터 부족", sentiment=None):
        s_score, fg_v, fg_l = self._parse_sentiment(sentiment)
        return TradeSignal(
            signal=Signal.HOLD, reason=reason,
            price=float(df["close"].iloc[-1]),
            rsi=None, ma_short=None, ma_long=None, macd_hist=None,
            confidence=0.0,
            sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
        )

    @staticmethod
    def _parse_sentiment(sentiment):
        if sentiment is None:
            return None, None, None
        return (
            getattr(sentiment, "total_score", None),
            getattr(sentiment, "fg_value", None),
            getattr(sentiment, "fg_label", None),
        )


# ─────────────────────────────────────────
# 전략 1: RSI + MACD + 센티먼트 (기본)
# ─────────────────────────────────────────

class RSIMACDStrategy(BaseStrategy):
    """RSI 과매도/과매수 + MACD 히스토그램 + 센티먼트 필터"""
    name = "RSI+MACD"

    def analyze(self, df: pd.DataFrame, sentiment=None) -> TradeSignal:
        s_score, fg_v, fg_l = self._parse_sentiment(sentiment)
        rsi_buy  = config.RSI_OVERSOLD
        rsi_sell = config.RSI_OVERBOUGHT

        if sentiment is not None and config.SENTIMENT_ENABLED:
            boost = sentiment.buy_boost()
            rsi_buy  = max(rsi_buy - 10, min(rsi_buy + 10, rsi_buy + boost))
            rsi_sell = max(rsi_sell - 10, min(rsi_sell + 10, rsi_sell + boost * 0.5))

        vals = self._extract(df)
        if vals is None:
            return self._hold(df, sentiment=sentiment)

        p = vals["price"]
        rsi_val, ma_s, ma_l = vals["rsi"], vals["ma_short"], vals["ma_long"]
        mh, ph = vals["macd_hist"], vals["prev_hist"]

        if rsi_val is None or mh is None:
            return self._hold(df, "지표 계산 불충분", sentiment)

        buy_c, sell_c = [], []
        if rsi_val <= rsi_buy:
            buy_c.append(f"RSI={rsi_val:.1f}")
        if ph is not None and ph < 0 and mh >= 0:
            buy_c.append("MACD반전↑")
        if ma_s and p > ma_s:
            buy_c.append(f"가격>MA{config.MA_SHORT}")

        if rsi_val >= rsi_sell:
            sell_c.append(f"RSI={rsi_val:.1f}")
        if ph is not None and ph > 0 and mh <= 0:
            sell_c.append("MACD반전↓")
        if ma_s and p < ma_s and rsi_val > 50:
            sell_c.append(f"가격<MA{config.MA_SHORT}")

        s_adj = (s_score * 0.05) if s_score else 0.0
        macro_block = (
            sentiment is not None and config.SENTIMENT_ENABLED
            and sentiment.is_macro_negative()
            and fg_v is not None and fg_v >= 80
        )

        if rsi_val <= rsi_buy and buy_c:
            if macro_block:
                return TradeSignal(
                    signal=Signal.HOLD, reason="센티먼트 차단 | " + " | ".join(buy_c),
                    price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                    confidence=0.0, sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
                )
            conf = max(0.1, min(len(buy_c) / 3.0 + s_adj, 1.0))
            return TradeSignal(
                signal=Signal.BUY, reason=" | ".join(buy_c),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=round(conf, 2),
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        if rsi_val >= rsi_sell or len(sell_c) >= 2:
            conf = max(0.1, min(len(sell_c) / 3.0 - s_adj, 1.0))
            return TradeSignal(
                signal=Signal.SELL, reason=" | ".join(sell_c),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=round(conf, 2),
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        return TradeSignal(
            signal=Signal.HOLD, reason="조건 미충족",
            price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
            confidence=0.0, sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
        )


# ─────────────────────────────────────────
# 전략 2: RSI 단독 (표준 30/70)
# ─────────────────────────────────────────

class RSIOnlyStrategy(BaseStrategy):
    """RSI 과매도(≤30) 매수, 과매수(≥70) 매도. 가장 단순한 역추세 전략."""
    name = "RSI단독"
    RSI_BUY  = 30
    RSI_SELL = 70

    def analyze(self, df: pd.DataFrame, sentiment=None) -> TradeSignal:
        s_score, fg_v, fg_l = self._parse_sentiment(sentiment)
        vals = self._extract(df)
        if vals is None:
            return self._hold(df, sentiment=sentiment)

        p, rsi_val = vals["price"], vals["rsi"]
        ma_s, ma_l, mh = vals["ma_short"], vals["ma_long"], vals["macd_hist"]
        if rsi_val is None:
            return self._hold(df, "RSI 계산 불충분", sentiment)

        if rsi_val <= self.RSI_BUY:
            return TradeSignal(
                signal=Signal.BUY, reason=f"RSI={rsi_val:.1f}≤{self.RSI_BUY}",
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=round(min((self.RSI_BUY - rsi_val) / 15 + 0.3, 1.0), 2),
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )
        if rsi_val >= self.RSI_SELL:
            return TradeSignal(
                signal=Signal.SELL, reason=f"RSI={rsi_val:.1f}≥{self.RSI_SELL}",
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=round(min((rsi_val - self.RSI_SELL) / 15 + 0.3, 1.0), 2),
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        return TradeSignal(
            signal=Signal.HOLD, reason="조건 미충족",
            price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
            confidence=0.0, sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
        )


# ─────────────────────────────────────────
# 전략 3: MACD 크로스오버
# ─────────────────────────────────────────

class MACDCrossStrategy(BaseStrategy):
    """MACD 라인이 시그널 라인을 교차할 때 매매. 추세 추종 전략."""
    name = "MACD크로스"

    def analyze(self, df: pd.DataFrame, sentiment=None) -> TradeSignal:
        s_score, fg_v, fg_l = self._parse_sentiment(sentiment)
        vals = self._extract(df)
        if vals is None:
            return self._hold(df, sentiment=sentiment)

        p = vals["price"]
        rsi_val, ma_s, ma_l = vals["rsi"], vals["ma_short"], vals["ma_long"]
        macd_cur, sig_cur = vals["macd"], vals["macd_signal"]
        macd_prev, sig_prev = vals["prev_macd"], vals["prev_macd_signal"]
        mh = vals["macd_hist"]

        if None in (macd_cur, sig_cur, macd_prev, sig_prev):
            return self._hold(df, "MACD 계산 불충분", sentiment)

        golden = macd_prev < sig_prev and macd_cur >= sig_cur
        death  = macd_prev > sig_prev and macd_cur <= sig_cur

        if golden:
            below_zero = macd_cur < 0
            conf = 0.7 if below_zero else 0.5
            return TradeSignal(
                signal=Signal.BUY,
                reason=f"MACD골든크로스" + (" (0선하)" if below_zero else ""),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=conf,
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )
        if death:
            above_zero = macd_cur > 0
            conf = 0.7 if above_zero else 0.5
            return TradeSignal(
                signal=Signal.SELL,
                reason=f"MACD데드크로스" + (" (0선상)" if above_zero else ""),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=conf,
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        return TradeSignal(
            signal=Signal.HOLD, reason="조건 미충족",
            price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
            confidence=0.0, sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
        )


# ─────────────────────────────────────────
# 전략 4: 볼린저밴드 바운스
# ─────────────────────────────────────────

class BollingerStrategy(BaseStrategy):
    """볼린저밴드 하단 터치 시 매수, 상단 터치 시 매도. RSI 보조 확인."""
    name = "볼린저밴드"

    def analyze(self, df: pd.DataFrame, sentiment=None) -> TradeSignal:
        s_score, fg_v, fg_l = self._parse_sentiment(sentiment)
        vals = self._extract(df)
        if vals is None:
            return self._hold(df, sentiment=sentiment)

        p = vals["price"]
        rsi_val, ma_s, ma_l = vals["rsi"], vals["ma_short"], vals["ma_long"]
        mh = vals["macd_hist"]
        bb_upper, bb_lower = vals["bb_upper"], vals["bb_lower"]

        if None in (bb_upper, bb_lower):
            return self._hold(df, "볼린저밴드 계산 불충분", sentiment)

        reasons = []
        if p <= bb_lower:
            reasons.append(f"가격≤BB하단({bb_lower:,.0f})")
            conf = 0.5
            if rsi_val is not None and rsi_val < 35:
                reasons.append(f"RSI={rsi_val:.1f}")
                conf = 0.7
            return TradeSignal(
                signal=Signal.BUY, reason=" | ".join(reasons),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=conf,
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        if p >= bb_upper:
            reasons.append(f"가격≥BB상단({bb_upper:,.0f})")
            conf = 0.5
            if rsi_val is not None and rsi_val > 65:
                reasons.append(f"RSI={rsi_val:.1f}")
                conf = 0.7
            return TradeSignal(
                signal=Signal.SELL, reason=" | ".join(reasons),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=conf,
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        return TradeSignal(
            signal=Signal.HOLD, reason="조건 미충족",
            price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
            confidence=0.0, sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
        )


# ─────────────────────────────────────────
# 전략 5: 골든크로스 / 데드크로스 (MA)
# ─────────────────────────────────────────

class GoldenCrossStrategy(BaseStrategy):
    """단기 MA가 장기 MA를 교차할 때 매매. 중장기 추세 추종."""
    name = "골든크로스"

    def analyze(self, df: pd.DataFrame, sentiment=None) -> TradeSignal:
        s_score, fg_v, fg_l = self._parse_sentiment(sentiment)
        vals = self._extract(df)
        if vals is None:
            return self._hold(df, sentiment=sentiment)

        p = vals["price"]
        rsi_val, mh = vals["rsi"], vals["macd_hist"]
        ma_s, ma_l = vals["ma_short"], vals["ma_long"]
        prev_ma_s, prev_ma_l = vals["prev_ma_short"], vals["prev_ma_long"]

        if None in (ma_s, ma_l, prev_ma_s, prev_ma_l):
            return self._hold(df, "MA 계산 불충분", sentiment)

        golden = prev_ma_s < prev_ma_l and ma_s >= ma_l
        death  = prev_ma_s > prev_ma_l and ma_s <= ma_l

        if golden:
            above_price = p > ma_s
            conf = 0.7 if above_price else 0.5
            return TradeSignal(
                signal=Signal.BUY,
                reason=f"골든크로스(MA{config.MA_SHORT}>{config.MA_LONG})" +
                       (" | 가격>MA" if above_price else ""),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=conf,
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )
        if death:
            below_price = p < ma_s
            conf = 0.7 if below_price else 0.5
            return TradeSignal(
                signal=Signal.SELL,
                reason=f"데드크로스(MA{config.MA_SHORT}<{config.MA_LONG})" +
                       (" | 가격<MA" if below_price else ""),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=conf,
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        return TradeSignal(
            signal=Signal.HOLD, reason="조건 미충족",
            price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
            confidence=0.0, sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
        )


# ─────────────────────────────────────────
# 전략 6: 트리플 확인 (RSI + MACD + BB)
# ─────────────────────────────────────────

class TripleStrategy(BaseStrategy):
    """RSI + MACD + 볼린저밴드 점수 합산. 3점 이상이면 진입."""
    name = "트리플확인"

    def analyze(self, df: pd.DataFrame, sentiment=None) -> TradeSignal:
        s_score, fg_v, fg_l = self._parse_sentiment(sentiment)
        vals = self._extract(df)
        if vals is None:
            return self._hold(df, sentiment=sentiment)

        p = vals["price"]
        rsi_val, ma_s, ma_l = vals["rsi"], vals["ma_short"], vals["ma_long"]
        mh, ph = vals["macd_hist"], vals["prev_hist"]
        macd_v, macd_sig = vals["macd"], vals["macd_signal"]
        bb_upper, bb_mid, bb_lower = vals["bb_upper"], vals["bb_mid"], vals["bb_lower"]

        if None in (rsi_val, macd_v, macd_sig, bb_upper, bb_lower):
            return self._hold(df, "지표 계산 불충분", sentiment)

        buy_score, sell_score = 0, 0
        buy_reasons, sell_reasons = [], []

        # RSI
        if rsi_val < 30:
            buy_score += 2; buy_reasons.append(f"RSI={rsi_val:.0f}(<30)")
        elif rsi_val < 40:
            buy_score += 1; buy_reasons.append(f"RSI={rsi_val:.0f}(<40)")
        if rsi_val > 70:
            sell_score += 2; sell_reasons.append(f"RSI={rsi_val:.0f}(>70)")
        elif rsi_val > 60:
            sell_score += 1; sell_reasons.append(f"RSI={rsi_val:.0f}(>60)")

        # MACD
        if macd_v > macd_sig:
            buy_score += 2; buy_reasons.append("MACD>Signal")
        if macd_v < macd_sig:
            sell_score += 2; sell_reasons.append("MACD<Signal")
        if ph is not None and mh is not None:
            if mh > ph:
                buy_score += 1; buy_reasons.append("히스토그램↑")
            elif mh < ph:
                sell_score += 1; sell_reasons.append("히스토그램↓")

        # 볼린저밴드
        if p < bb_lower:
            buy_score += 2; buy_reasons.append("가격<BB하단")
        elif bb_mid and p < bb_mid:
            buy_score += 1; buy_reasons.append("가격<BB중간")
        if p > bb_upper:
            sell_score += 2; sell_reasons.append("가격>BB상단")
        elif bb_mid and p > bb_mid:
            sell_score += 1; sell_reasons.append("가격>BB중간")

        if buy_score >= 3 and buy_score > sell_score:
            conf = min(buy_score / 7.0, 1.0)
            return TradeSignal(
                signal=Signal.BUY,
                reason=f"[{buy_score}점] " + " | ".join(buy_reasons),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=round(conf, 2),
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )
        if sell_score >= 3 and sell_score > buy_score:
            conf = min(sell_score / 7.0, 1.0)
            return TradeSignal(
                signal=Signal.SELL,
                reason=f"[{sell_score}점] " + " | ".join(sell_reasons),
                price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
                confidence=round(conf, 2),
                sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
            )

        return TradeSignal(
            signal=Signal.HOLD,
            reason=f"매수{buy_score}점/매도{sell_score}점 (3점 미만)",
            price=p, rsi=rsi_val, ma_short=ma_s, ma_long=ma_l, macd_hist=mh,
            confidence=0.0, sentiment_score=s_score, fg_value=fg_v, fg_label=fg_l,
        )


# ─────────────────────────────────────────
# 전략 레지스트리
# ─────────────────────────────────────────

STRATEGIES = {
    "rsi_macd":      RSIMACDStrategy,
    "rsi_only":      RSIOnlyStrategy,
    "macd_cross":    MACDCrossStrategy,
    "bollinger":     BollingerStrategy,
    "golden_cross":  GoldenCrossStrategy,
    "triple":        TripleStrategy,
}

ALL_STRATEGY_NAMES = list(STRATEGIES.keys())

def get_strategy(name: str = "rsi_macd") -> BaseStrategy:
    cls = STRATEGIES.get(name)
    if not cls:
        raise ValueError(f"알 수 없는 전략: {name}. 사용 가능: {list(STRATEGIES.keys())}")
    return cls()

def get_all_strategies() -> dict[str, BaseStrategy]:
    """모든 전략 인스턴스를 dict로 반환"""
    return {name: cls() for name, cls in STRATEGIES.items()}
