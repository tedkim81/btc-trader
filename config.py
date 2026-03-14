"""
config.py — 전체 시스템 설정값
전략 파라미터, 리스크 한도, API 설정 등을 한 곳에서 관리
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────
# 업비트 API
# ─────────────────────────────────────────
UPBIT_ACCESS_KEY = os.getenv("UPBIT_ACCESS_KEY", "")
UPBIT_SECRET_KEY = os.getenv("UPBIT_SECRET_KEY", "")
UPBIT_API_BASE   = "https://api.upbit.com/v1"

# ─────────────────────────────────────────
# 거래 대상
# ─────────────────────────────────────────
MARKET = "KRW-BTC"          # 업비트 마켓 코드
CANDLE_UNIT = 60             # 캔들 단위 (분): 1, 3, 5, 15, 30, 60, 240
CANDLE_COUNT = 200           # 한 번에 가져올 캔들 수 (최대 200)

# ─────────────────────────────────────────
# 기술적 지표 파라미터
# ─────────────────────────────────────────
RSI_PERIOD      = 14
MA_SHORT        = 20         # 단기 이동평균
MA_LONG         = 60         # 장기 이동평균
MACD_FAST       = 12
MACD_SLOW       = 26
MACD_SIGNAL     = 9

# ─────────────────────────────────────────
# 전략 시그널 임계값
# ─────────────────────────────────────────
RSI_OVERSOLD    = 45         # RSI 이 값 이하 → 매수 고려
RSI_OVERBOUGHT  = 65         # RSI 이 값 이상 → 매도 고려 (72→65 완화)

# ─────────────────────────────────────────
# 리스크 관리
# ─────────────────────────────────────────
MAX_TRADES_PER_HOUR    = 3           # 시간당 최대 거래 횟수
MAX_POSITION_RATIO     = 0.20        # 1회 거래 시 총 자본의 최대 비율 (20%)
MAX_TOTAL_POSITION     = 0.80        # 최대 포지션 비율 (총 자본의 80%)
STOP_LOSS_RATIO        = -0.03       # 손절 기준 (-3%)
TAKE_PROFIT_RATIO      = 0.025       # 익절 기준 (+2.5%, 5%→2.5% 빠른 익절)
TRAILING_STOP_RATIO    = 0.02        # 트레일링 스탑 (고점 대비 -2%)

# ─────────────────────────────────────────
# 페이퍼 트레이딩
# ─────────────────────────────────────────
PAPER_INITIAL_BALANCE  = float(os.getenv("PAPER_INITIAL_BALANCE", 1_000_000))
PAPER_FEE_RATE         = 0.0005      # 업비트 수수료 0.05%

# ─────────────────────────────────────────
# 실행 주기
# ─────────────────────────────────────────
CHECK_INTERVAL_SECONDS = 300         # 5분마다 시그널 체크

# ─────────────────────────────────────────
# 멀티 전략 시뮬레이션
# ─────────────────────────────────────────
ACTIVE_STRATEGY        = os.getenv("ACTIVE_STRATEGY", "rsi_macd")
COMPARE_EVERY_N_CYCLES = 12       # 12사이클(1시간)마다 전략 비교 리포트

# ─────────────────────────────────────────
# 센티먼트 (외부 지표) 설정
# ─────────────────────────────────────────
SENTIMENT_ENABLED         = True    # 센티먼트 필터 활성화 여부
SENTIMENT_REFRESH_CYCLES  = 6       # N 사이클마다 센티먼트 갱신 (30분 주기)
# FG 점수 경계값 (strategy.py에서 RSI 임계값 조정에 사용)
FG_EXTREME_FEAR  = 20   # 이하 → 강한 매수 가중치
FG_EXTREME_GREED = 80   # 이상 → 강한 매도 가중치

# ─────────────────────────────────────────
# 로깅 / 파일 경로
# ─────────────────────────────────────────
LOG_LEVEL         = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE          = "logs/trader.log"
TRADE_LOG_FILE    = "logs/trades.csv"
REPORT_DIR        = "reports"
