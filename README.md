# BTC 자동매매 시스템

업비트 KRW-BTC 자동매매 시스템 — 멀티 전략 시뮬레이션

## 구조

```
btc-trader/
├── config.py          # 전체 설정값 (전략 파라미터, 리스크 한도)
├── upbit_client.py    # 업비트 REST API 클라이언트
├── indicators.py      # 기술적 지표 (RSI, MA, MACD, 볼린저밴드)
├── strategy.py        # 6개 매매 전략 + 시그널 생성
├── sentiment.py       # 외부 지표 수집 (공포탐욕지수, 나스닥/DXY)
├── risk_manager.py    # 리스크 관리 (손절/익절/트레일링스탑)
├── paper_trader.py    # 페이퍼 트레이딩 엔진 (전략별 독립 인스턴스)
├── reporter.py        # 콘솔 출력 + 전략 비교 + 일일 리포트
├── notifier.py        # OpenClaw 채팅 알림
├── logger.py          # 로깅 설정
├── main.py            # 메인 실행 진입점 (멀티 전략 병렬)
├── logs/
│   ├── trader.log            # 전체 로그
│   ├── trades_<전략명>.csv   # 전략별 거래 내역
│   ├── latest_signal.json    # heartbeat 알림용
│   └── archive/              # 이전 세션 거래 기록
├── reports/
│   └── report_YYYY-MM-DD.txt
└── strategies/               # 전략 설명 문서
```

## 설치

```bash
cd btc-trader
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 설정

```bash
cp .env.example .env
# .env 파일에 업비트 API 키 입력
# ACTIVE_STRATEGY=rsi_macd  (활성 전략 변경 시)
```

## 실행

```bash
python main.py
```

---

## 멀티 전략 시뮬레이션

모든 전략이 동일 데이터로 동시 시뮬레이션됩니다. 활성 전략만 알림을 보내고, 나머지는 성과만 기록합니다.

### 전략 목록

| # | 전략 키 | 이름 | 핵심 지표 | 유형 |
|---|---------|------|-----------|------|
| 1 | `rsi_macd` | RSI+MACD | RSI + MACD + 센티먼트 | 역추세+보조 |
| 2 | `rsi_only` | RSI단독 | RSI 30/70 | 역추세 |
| 3 | `macd_cross` | MACD크로스 | MACD-시그널 교차 | 추세 추종 |
| 4 | `bollinger` | 볼린저밴드 | BB 상하단 바운스 | 변동성 |
| 5 | `golden_cross` | 골든크로스 | MA20/MA60 교차 | 추세 추종 |
| 6 | `triple` | 트리플확인 | RSI+MACD+BB 점수 | 복합 필터 |

### 활성 전략 변경

```bash
# .env 파일에서 변경
ACTIVE_STRATEGY=bollinger

# 또는 config.py에서 직접 수정
ACTIVE_STRATEGY = "triple"
```

### 성과 비교

- **매 12사이클(1시간)** 전략 비교 리포트 생성 (로그 + 알림)
- **일일 리포트**에 전체 전략 순위 포함
- 비교 지표: 수익률, 총 손익, 거래 횟수, 포지션 비율

---

## 전략 상세

### 1. RSI+MACD (기본 전략)
- 매수: RSI ≤ 45 (필수) + MACD 히스토그램 반전 또는 가격>MA20 (보조)
- 매도: RSI ≥ 65 (단독) 또는 MACD반전+가격<MA20 (복합)
- 센티먼트 필터: 공포탐욕지수로 RSI 임계값 동적 조정

### 2. RSI 단독
- 매수: RSI ≤ 30 / 매도: RSI ≥ 70
- 표준 RSI 기준값 사용, 가장 보수적

### 3. MACD 크로스오버
- 매수: MACD 라인이 시그널 라인을 상향 돌파 (골든크로스)
- 매도: MACD 라인이 시그널 라인을 하향 돌파 (데드크로스)

### 4. 볼린저밴드 바운스
- 매수: 가격 ≤ 하단밴드 (RSI<35 동반 시 신뢰도↑)
- 매도: 가격 ≥ 상단밴드 (RSI>65 동반 시 신뢰도↑)

### 5. 골든크로스/데드크로스
- 매수: MA20이 MA60을 상향 교차
- 매도: MA20이 MA60을 하향 교차

### 6. 트리플 확인 (복합)
- RSI + MACD + 볼린저밴드 점수 합산 (최대 7점)
- 3점 이상이면 진입, 점수에 비례해 신뢰도 결정

---

## 리스크 설정 (config.py)

| 설정 | 값 | 설명 |
|------|----|------|
| MAX_TRADES_PER_HOUR | 3 | 시간당 최대 거래 횟수 |
| MAX_POSITION_RATIO | 20% | 1회 최대 거래 금액 비율 |
| MAX_TOTAL_POSITION | 80% | 최대 포지션 비율 |
| STOP_LOSS_RATIO | -3% | 고정 손절 |
| TAKE_PROFIT_RATIO | +2.5% | 고정 익절 |
| TRAILING_STOP_RATIO | -2% | 트레일링 스탑 |
| COMPARE_EVERY_N_CYCLES | 12 | 전략 비교 주기 (사이클) |

---

## 로드맵

- **Phase 1 (현재)**: 멀티 전략 페이퍼 트레이딩 + 센티먼트 필터
- **Phase 2**: 실제 거래 연결 + 전략 핫스왑 + 모니터링 대시보드
- **Phase 3**: 온체인 지표 + 백테스팅 프레임워크
- **Phase 4**: 동적 전략 선택 (성과 기반 자동 전환) + 포트폴리오 최적화
