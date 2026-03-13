# BTC 자동매매 시스템

업비트 KRW-BTC 자동매매 시스템 (Phase 1: 페이퍼 트레이딩)

## 구조

```
btc-trader/
├── config.py          # 전체 설정값 (전략 파라미터, 리스크 한도)
├── upbit_client.py    # 업비트 REST API 클라이언트
├── indicators.py      # 기술적 지표 (RSI, MA, MACD, 볼린저밴드)
├── strategy.py        # 매매 전략 + 시그널 생성
├── risk_manager.py    # 리스크 관리 (횟수/비율 제한, 손절/익절)
├── paper_trader.py    # 페이퍼 트레이딩 엔진
├── reporter.py        # 콘솔 출력 + 일일 리포트
├── logger.py          # 로깅 설정
├── main.py            # 메인 실행 진입점
├── logs/
│   ├── trader.log     # 전체 로그
│   └── trades.csv     # 거래 내역 CSV
└── reports/
    └── report_YYYY-MM-DD.txt  # 일일 리포트
```

## 설치

```bash
cd btc-trader
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 설정

```bash
cp .env.example .env
# .env 파일에 업비트 API 키 입력
```

## 실행

```bash
# 페이퍼 트레이딩 (기본값, 실제 주문 없음)
python main.py

# 5초마다 체크하는 빠른 테스트 모드 (config.py에서 CHECK_INTERVAL_SECONDS 조정)
```

## 전략 (Phase 1: RSI + MACD)

### 매수 조건 (다중 조건 확인)
1. RSI(14) ≤ 35 (과매도 구간)
2. MACD 히스토그램 음수→양수 전환 (모멘텀 반전)
3. 현재가 > MA20 (단기 상승 추세)

→ 조건 1 + (2 또는 3) 이상 충족 시 매수 시그널

### 매도 조건
1. RSI(14) ≥ 65 (과매수 구간)
2. MACD 히스토그램 양수→음수 전환
3. 현재가 < MA20 AND RSI > 50

→ 조건 1 또는 (2+3 동시) 충족 시 매도 시그널

### 손절/익절
- 손절: 진입가 대비 -3%
- 익절: 진입가 대비 +5%

## 리스크 설정 (config.py)

| 설정                  | 기본값 | 설명                       |
|-----------------------|--------|----------------------------|
| MAX_TRADES_PER_HOUR   | 3      | 시간당 최대 거래 횟수       |
| MAX_POSITION_RATIO    | 20%    | 1회 최대 거래 금액 비율     |
| MAX_TOTAL_POSITION    | 80%    | 최대 포지션 비율            |
| STOP_LOSS_RATIO       | -3%    | 손절 기준                  |
| TAKE_PROFIT_RATIO     | +5%    | 익절 기준                  |

## 로드맵

- **Phase 1 (현재)**: 데이터 수집 + 기술적 지표 + 페이퍼 트레이딩
- **Phase 2**: 실제 거래 연결 + 텔레그램 알림 + 모니터링 대시보드
- **Phase 3**: 외부 데이터 (Fear & Greed, 온체인) + 백테스팅
- **Phase 4**: 다중 전략 + 포트폴리오 최적화
