# BTC 차트 기반 매매전략 모음

> 작성일: 2026-03-14  
> 현재 봇(`main.py`)은 **전략 01 (RSI 과매도/과매수)** 기반으로 동작 중

## 전략 목록

| # | 전략명 | 파일 | 핵심 지표 | 난이도 |
|---|--------|------|-----------|--------|
| 01 | RSI 과매도/과매수 전략 | [01_rsi_strategy.md](01_rsi_strategy.md) | RSI | ⭐ |
| 02 | MACD 크로스오버 전략 | [02_macd_crossover.md](02_macd_crossover.md) | MACD | ⭐⭐ |
| 03 | 볼린저밴드 스퀴즈 전략 | [03_bollinger_bands.md](03_bollinger_bands.md) | BB | ⭐⭐ |
| 04 | 골든크로스/데드크로스 전략 | [04_golden_death_cross.md](04_golden_death_cross.md) | MA | ⭐⭐ |
| 05 | 복합 지표 트리플 확인 전략 | [05_triple_confirmation.md](05_triple_confirmation.md) | RSI+MACD+BB | ⭐⭐⭐ |

## 선택 가이드

- **횡보장** → 01 (RSI), 03 (볼린저밴드)
- **추세장** → 02 (MACD), 04 (골든/데드크로스)
- **신뢰도 최대화** → 05 (복합 지표)
