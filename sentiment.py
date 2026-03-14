"""
sentiment.py — 외부 시장 심리 지표 수집 및 점수화

수집 지표:
  1. 공포탐욕지수 (Fear & Greed Index) — alternative.me API (무료)
  2. 매크로 지표 — 나스닥(QQQ), 달러지수(DXY) 상관관계 via yfinance (무료)

점수 체계:
  fg_score   : -2 ~ +2  (극도공포=+2, 극도탐욕=-2)
  macro_score: -2 ~ +2  (나스닥↑ DXY↓ = 호재)
  total_score: -4 ~ +4  (양수=매수우호, 음수=매도우호)
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
import time

import requests

from logger import get_logger

log = get_logger("sentiment")

# 캐시 만료 시간 (초) — API 과호출 방지
_FG_CACHE_TTL   = 3600   # 1시간 (FG는 하루에 한 번 업데이트)
_MACRO_CACHE_TTL = 1800  # 30분

_fg_cache:    Optional[dict] = None
_macro_cache: Optional[dict] = None


@dataclass
class SentimentData:
    fg_value:    int    # 0~100 (원시값)
    fg_label:    str    # "Extreme Fear" / "Fear" / "Neutral" / "Greed" / "Extreme Greed"
    fg_score:    int    # -2 ~ +2
    macro_score: float  # -2 ~ +2
    total_score: float  # -4 ~ +4
    qqq_ret:     Optional[float]  # 나스닥 전일 수익률 (%)
    dxy_ret:     Optional[float]  # 달러지수 전일 변화율 (%)
    fetched_at:  datetime

    def summary(self) -> str:
        """요약 문자열 (알림용)"""
        fg_icon = self._fg_icon()
        macro_str = ""
        if self.qqq_ret is not None:
            qqq_sign = "▲" if self.qqq_ret >= 0 else "▼"
            macro_str = f" | 나스닥 {qqq_sign}{abs(self.qqq_ret):.1f}%"
        if self.dxy_ret is not None:
            dxy_sign = "▲" if self.dxy_ret >= 0 else "▼"
            macro_str += f" | DXY {dxy_sign}{abs(self.dxy_ret):.1f}%"
        return (
            f"{fg_icon} 공포탐욕 {self.fg_value} ({self.fg_label})"
            f"{macro_str}"
            f" | 센티먼트 점수: {self.total_score:+.1f}"
        )

    def _fg_icon(self) -> str:
        if self.fg_value <= 20:  return "😱"
        if self.fg_value <= 40:  return "😨"
        if self.fg_value <= 60:  return "😐"
        if self.fg_value <= 80:  return "😏"
        return "🤑"

    def buy_boost(self) -> float:
        """RSI 매수 임계값 조정량 반환 (양수 = 임계값 낮춤 → 더 공격적 매수)"""
        # 극도공포: RSI 임계값 +8 (45 → 53, 더 쉽게 매수)
        # 극도탐욕: RSI 임계값 -8 (45 → 37, 매수 억제)
        return self.total_score * 2.0

    def is_macro_negative(self) -> bool:
        """거시 환경이 명백히 불리한지"""
        return self.macro_score <= -1.5


# ─────────────────────────────────────────
# 공포탐욕지수
# ─────────────────────────────────────────

def _score_fg(value: int) -> int:
    """FG 값 → 매매 점수 변환"""
    if value <= 20:  return +2   # Extreme Fear  → 강한 매수 신호
    if value <= 35:  return +1   # Fear          → 약한 매수 신호
    if value <= 65:  return  0   # Neutral       → 중립
    if value <= 80:  return -1   # Greed         → 약한 매도 신호
    return -2                    # Extreme Greed → 강한 매도 신호


def get_fear_greed(use_cache: bool = True) -> Optional[dict]:
    """alternative.me에서 공포탐욕지수 가져오기"""
    global _fg_cache

    now = time.time()
    if use_cache and _fg_cache and (now - _fg_cache["ts"]) < _FG_CACHE_TTL:
        log.debug("FG 캐시 사용")
        return _fg_cache["data"]

    try:
        resp = requests.get(
            "https://api.alternative.me/fng/",
            timeout=10,
            params={"limit": 1}
        )
        resp.raise_for_status()
        item = resp.json()["data"][0]
        data = {
            "value": int(item["value"]),
            "label": item["value_classification"],
            "score": _score_fg(int(item["value"]))
        }
        _fg_cache = {"data": data, "ts": now}
        log.info(f"공포탐욕지수: {data['value']} ({data['label']}) → 점수 {data['score']:+d}")
        return data

    except Exception as e:
        log.warning(f"공포탐욕지수 수집 실패: {e}")
        if _fg_cache:
            log.info("이전 FG 캐시 사용")
            return _fg_cache["data"]
        return None


# ─────────────────────────────────────────
# 매크로 지표 (yfinance)
# ─────────────────────────────────────────

def get_macro_score(use_cache: bool = True) -> Optional[dict]:
    """나스닥(QQQ) + 달러지수(DXY) 기반 거시 점수 계산"""
    global _macro_cache

    now = time.time()
    if use_cache and _macro_cache and (now - _macro_cache["ts"]) < _MACRO_CACHE_TTL:
        log.debug("매크로 캐시 사용")
        return _macro_cache["data"]

    try:
        import yfinance as yf

        score    = 0.0
        qqq_ret  = None
        dxy_ret  = None

        # 나스닥 ETF (QQQ) — 전일 대비 수익률
        try:
            qqq = yf.Ticker("QQQ").history(period="3d")
            if len(qqq) >= 2:
                qqq_ret = (qqq["Close"].iloc[-1] / qqq["Close"].iloc[-2] - 1) * 100
                # 나스닥 수익률 → BTC와 양의 상관관계
                if qqq_ret >= 1.5:    score += 1.5
                elif qqq_ret >= 0.5:  score += 0.5
                elif qqq_ret <= -1.5: score -= 1.5
                elif qqq_ret <= -0.5: score -= 0.5
                log.info(f"나스닥(QQQ) 수익률: {qqq_ret:+.2f}%")
        except Exception as e:
            log.warning(f"QQQ 수집 실패: {e}")

        # 달러지수 (DXY) — 달러 강세 = BTC 약세
        try:
            dxy = yf.Ticker("DX-Y.NYB").history(period="3d")
            if len(dxy) >= 2:
                dxy_ret = (dxy["Close"].iloc[-1] / dxy["Close"].iloc[-2] - 1) * 100
                # DXY와 BTC는 음의 상관관계
                if dxy_ret >= 0.5:    score -= 1.0
                elif dxy_ret >= 0.2:  score -= 0.5
                elif dxy_ret <= -0.5: score += 1.0
                elif dxy_ret <= -0.2: score += 0.5
                log.info(f"달러지수(DXY) 변화: {dxy_ret:+.2f}%")
        except Exception as e:
            log.warning(f"DXY 수집 실패: {e}")

        # 점수 범위 제한
        score = max(-2.0, min(2.0, score))

        data = {
            "score":   round(score, 2),
            "qqq_ret": round(qqq_ret, 2) if qqq_ret is not None else None,
            "dxy_ret": round(dxy_ret, 2) if dxy_ret is not None else None,
        }
        _macro_cache = {"data": data, "ts": now}
        log.info(f"매크로 점수: {score:+.2f} (QQQ={qqq_ret}, DXY={dxy_ret})")
        return data

    except ImportError:
        log.warning("yfinance 미설치 — 매크로 점수 건너뜀")
        return None
    except Exception as e:
        log.warning(f"매크로 점수 계산 실패: {e}")
        if _macro_cache:
            return _macro_cache["data"]
        return None


# ─────────────────────────────────────────
# 통합 센티먼트
# ─────────────────────────────────────────

def get_sentiment(use_cache: bool = True) -> SentimentData:
    """
    모든 외부 지표를 수집하고 통합 SentimentData 반환.
    수집 실패 시 중립값(0) 반환 — 봇 운영에 영향 없음.
    """
    fg   = get_fear_greed(use_cache)
    macro = get_macro_score(use_cache)

    fg_value = fg["value"]  if fg   else 50
    fg_label = fg["label"]  if fg   else "Neutral"
    fg_score = fg["score"]  if fg   else 0

    macro_score = macro["score"]   if macro else 0.0
    qqq_ret     = macro["qqq_ret"] if macro else None
    dxy_ret     = macro["dxy_ret"] if macro else None

    total_score = round(fg_score + macro_score, 2)

    sentiment = SentimentData(
        fg_value=fg_value,
        fg_label=fg_label,
        fg_score=fg_score,
        macro_score=macro_score,
        total_score=total_score,
        qqq_ret=qqq_ret,
        dxy_ret=dxy_ret,
        fetched_at=datetime.now(timezone.utc)
    )

    log.info(f"센티먼트 통합: {sentiment.summary()}")
    return sentiment
