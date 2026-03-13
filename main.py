"""
main.py — BTC 자동매매 시스템 Phase 1

실행: python3 main.py

모드: 페이퍼 트레이딩 (실제 주문 없음)
출력: logs/trader.log (모든 분석 결과 기록)
      logs/trades.csv (거래 내역)
      reports/        (일일 리포트)
"""

import time
import argparse
from datetime import datetime

import config
from upbit_client import UpbitClient
from indicators   import candles_to_df, add_all_indicators, get_latest
from strategy     import get_strategy, Signal
from paper_trader import PaperTrader
from reporter     import log_signal_summary, log_portfolio_status, save_daily_report
from notifier     import notify_signal, notify_trade, notify_summary, SUMMARY_EVERY_N_CYCLES
from logger       import get_logger

log = get_logger("main")


def run_cycle(client: UpbitClient, strategy, trader: PaperTrader) -> tuple:
    """한 번의 분석 + 매매 사이클. (status, signal) 반환"""

    # 1. 캔들 수집 + 지표 계산
    candles = client.get_candles(config.MARKET, config.CANDLE_UNIT, config.CANDLE_COUNT)
    df      = candles_to_df(candles)
    df      = add_all_indicators(df)
    indicators = get_latest(df)

    # 2. 시그널 생성
    signal = strategy.analyze(df)

    # 3. 로그 기록
    log_signal_summary(indicators, signal)

    # 4. 시그널 알림 (매수/매도일 때만)
    status = trader.status(signal.price)
    notify_signal(signal, status)

    # 5. 손절/익절 체크 (포지션 있을 때 우선)
    if trader.btc_volume > 0:
        record = trader.check_stop_take(signal.price, signal)
        if record:
            notify_trade(record, record.action)

    # 6. 시그널에 따라 거래
    if signal.signal == Signal.BUY:
        record = trader.buy(signal)
        if record:
            notify_trade(record, "BUY")
    elif signal.signal == Signal.SELL and trader.btc_volume > 0:
        record = trader.sell(signal)
        if record:
            notify_trade(record, "SELL")

    # 7. 포트폴리오 현황 기록
    status = trader.status(signal.price)
    log_portfolio_status(status)

    return status, signal


def main():
    log.info("=" * 55)
    log.info("  BTC 자동매매 시스템 Phase 1 — 페이퍼 트레이딩")
    log.info(f"  마켓: {config.MARKET} | {config.CANDLE_UNIT}분봉 | RSI+MACD 전략")
    log.info(f"  초기 가상 잔고: {config.PAPER_INITIAL_BALANCE:,.0f} KRW")
    log.info(f"  체크 주기: {config.CHECK_INTERVAL_SECONDS}초")
    log.info(f"  리스크: 시간당 {config.MAX_TRADES_PER_HOUR}회 | 1회 최대 {config.MAX_POSITION_RATIO*100:.0f}%")
    log.info(f"  손절: {config.STOP_LOSS_RATIO*100:.0f}% | 익절: +{config.TAKE_PROFIT_RATIO*100:.0f}%")
    log.info("=" * 55)

    client   = UpbitClient()
    strategy = get_strategy("rsi_macd")
    trader   = PaperTrader()

    last_report_date = None
    cycle_count      = 0

    log.info("시스템 시작. Ctrl+C로 종료.")

    try:
        while True:
            cycle_count += 1
            log.info(f"─── 사이클 #{cycle_count} ───")

            try:
                status, signal = run_cycle(client, strategy, trader)
            except Exception as e:
                log.error(f"사이클 오류: {e}", exc_info=True)
                time.sleep(30)
                continue

            # 주기적 요약 알림 (SUMMARY_EVERY_N_CYCLES 마다)
            if cycle_count % SUMMARY_EVERY_N_CYCLES == 0:
                notify_summary(cycle_count, status, signal)

            # 일일 리포트 (23시 이후, 날짜 바뀌었을 때)
            today = datetime.now().date()
            if last_report_date != today and datetime.now().hour >= 23:
                filepath, content = save_daily_report(status, trader.trade_history)
                last_report_date  = today

            log.info(f"다음 체크까지 {config.CHECK_INTERVAL_SECONDS}초 대기...")
            time.sleep(config.CHECK_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        log.info("종료 신호. 최종 리포트 생성 중...")
        ticker      = client.get_ticker(config.MARKET)
        final_price = float(ticker.get("trade_price", 0))
        if final_price > 0:
            final_status = trader.status(final_price)
            log_portfolio_status(final_status)
            save_daily_report(final_status, trader.trade_history)
        log.info("시스템 종료.")


if __name__ == "__main__":
    main()
