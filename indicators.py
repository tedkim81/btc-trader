"""
indicators.py — 기술적 지표 계산

외부 라이브러리 없이 pandas만으로 구현
지표: RSI, SMA, EMA, MACD, 볼린저 밴드
"""

import pandas as pd
import numpy as np
from typing import Tuple

import config
from logger import get_logger

log = get_logger("indicators")


def candles_to_df(candles: list[dict]) -> pd.DataFrame:
    """
    업비트 캔들 응답 → DataFrame
    업비트는 최신 캔들이 인덱스 0 → 역순 정렬 필요
    """
    if not candles:
        raise ValueError("캔들 데이터가 비어 있습니다")

    df = pd.DataFrame(candles)
    df = df.rename(columns={
        "candle_date_time_kst": "datetime",
        "opening_price":        "open",
        "high_price":           "high",
        "low_price":            "low",
        "trade_price":          "close",
        "candle_acc_trade_volume": "volume",
    })
    df["datetime"] = pd.to_datetime(df["datetime"])
    df = df[["datetime", "open", "high", "low", "close", "volume"]]
    df = df.sort_values("datetime").reset_index(drop=True)  # 오래된 것 → 최신 순
    return df


# ─────────────────────────────────────────
# 이동평균
# ─────────────────────────────────────────

def sma(series: pd.Series, period: int) -> pd.Series:
    """단순 이동평균 (SMA)"""
    return series.rolling(window=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    """지수 이동평균 (EMA)"""
    return series.ewm(span=period, adjust=False).mean()


# ─────────────────────────────────────────
# RSI
# ─────────────────────────────────────────

def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """
    RSI (Relative Strength Index)
    Wilder's smoothing method 사용
    """
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    # Wilder smoothing (첫 번째는 단순 평균, 이후 지수 가중)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


# ─────────────────────────────────────────
# MACD
# ─────────────────────────────────────────

def macd(
    series: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    MACD 계산
    Returns: (macd_line, signal_line, histogram)
    """
    ema_fast    = ema(series, fast)
    ema_slow    = ema(series, slow)
    macd_line   = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    histogram   = macd_line - signal_line
    return macd_line, signal_line, histogram


# ─────────────────────────────────────────
# 볼린저 밴드
# ─────────────────────────────────────────

def bollinger_bands(
    series: pd.Series,
    period: int = 20,
    std_dev: float = 2.0
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    볼린저 밴드
    Returns: (upper, middle, lower)
    """
    middle = sma(series, period)
    std    = series.rolling(window=period).std()
    upper  = middle + std_dev * std
    lower  = middle - std_dev * std
    return upper, middle, lower


# ─────────────────────────────────────────
# 통합 지표 계산
# ─────────────────────────────────────────

def add_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    DataFrame에 모든 지표 컬럼 추가
    """
    close = df["close"]

    df["rsi"]           = rsi(close, config.RSI_PERIOD)
    df["ma_short"]      = sma(close, config.MA_SHORT)
    df["ma_long"]       = sma(close, config.MA_LONG)
    df["ema_short"]     = ema(close, config.MA_SHORT)

    macd_line, signal_line, histogram = macd(
        close,
        fast=config.MACD_FAST,
        slow=config.MACD_SLOW,
        signal=config.MACD_SIGNAL
    )
    df["macd"]          = macd_line
    df["macd_signal"]   = signal_line
    df["macd_hist"]     = histogram

    bb_upper, bb_mid, bb_lower = bollinger_bands(close, period=20)
    df["bb_upper"]      = bb_upper
    df["bb_mid"]        = bb_mid
    df["bb_lower"]      = bb_lower

    # 파생 지표
    df["ma_cross"]      = df["ma_short"] - df["ma_long"]   # 양수 = 골든크로스
    df["price_vs_ma20"] = (close - df["ma_short"]) / df["ma_short"] * 100  # MA 대비 %

    return df


def get_latest(df: pd.DataFrame) -> dict:
    """가장 최신 캔들의 지표값 dict 반환"""
    row = df.iloc[-1]
    return {
        "datetime":     row["datetime"],
        "close":        row["close"],
        "rsi":          round(row["rsi"], 2)     if not pd.isna(row["rsi"])    else None,
        "ma_short":     round(row["ma_short"], 0) if not pd.isna(row["ma_short"]) else None,
        "ma_long":      round(row["ma_long"], 0)  if not pd.isna(row["ma_long"])  else None,
        "macd":         round(row["macd"], 0)     if not pd.isna(row["macd"])     else None,
        "macd_signal":  round(row["macd_signal"], 0) if not pd.isna(row["macd_signal"]) else None,
        "macd_hist":    round(row["macd_hist"], 0)   if not pd.isna(row["macd_hist"])   else None,
        "bb_upper":     round(row["bb_upper"], 0) if not pd.isna(row["bb_upper"]) else None,
        "bb_lower":     round(row["bb_lower"], 0) if not pd.isna(row["bb_lower"]) else None,
        "ma_cross":     round(row["ma_cross"], 0) if not pd.isna(row["ma_cross"]) else None,
    }
