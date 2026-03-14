"""
main.py — BTC 자동매매 시스템 Phase 1

실행: python3 main.py

모드: 멀티 전략 페이퍼 트레이딩
  - 모든 등록 전략을 동시 시뮬레이션
  - 주기적으로 성과 비교 리포트 생성
  - 활성 전략(ACTIVE_STRATEGY) 기준으로 알림 전송
"""

import time
from datetime import datetime

import config
from upbit_client import UpbitClient
from indicators   import candles_to_df, add_all_indicators, get_latest
from strategy     import get_all_strategies, get_strategy, Signal, ALL_STRATEGY_NAMES
from paper_trader import PaperTrader
from reporter     import (
    log_signal_summary, log_portfolio_status,
    log_strategy_comparison, save_daily_report,
)
from notifier import (
    notify_signal, notify_trade, notify_summary, notify_sentiment,
    notify_strategy_comparison, SUMMARY_EVERY_N_CYCLES,
)
from sentiment import get_sentiment
from logger    import get_logger

log = get_logger("main")


def run_multi_cycle(client, runners, sentiment, active_name):
    """
    캔들 데이터 1회 수집 → 모든 전략에 대해 시그널 생성 + 거래 실행.
    Returns: {strategy_name: (status, signal)}
    """
    candles    = client.get_candles(config.MARKET, config.CANDLE_UNIT, config.CANDLE_COUNT)
    df         = candles_to_df(candles)
    df         = add_all_indicators(df)
    indicators = get_latest(df)

    results = {}
    for name, (strategy, trader) in runners.items():
        signal = strategy.analyze(df, sentiment=sentiment)

        if name == active_name:
            log_signal_summary(indicators, signal)

        status = trader.status(signal.price)
        if name == active_name:
            notify_signal(signal, status)

        if trader.btc_volume > 0:
            record = trader.check_stop_take(signal.price, signal)
            if record and name == active_name:
                notify_trade(record, record.action)

        if signal.signal == Signal.BUY:
            record = trader.buy(signal)
            if record and name == active_name:
                notify_trade(record, "BUY")
        elif signal.signal == Signal.SELL and trader.btc_volume > 0:
            record = trader.sell(signal)
            if record and name == active_name:
                notify_trade(record, "SELL")

        status = trader.status(signal.price)
        results[name] = (status, signal)

    if active_name in results:
        log_portfolio_status(results[active_name][0])

    return results


def main():
    active_name = config.ACTIVE_STRATEGY
    if active_name not in ALL_STRATEGY_NAMES:
        log.error(f"알 수 없는 활성 전략: {active_name}. 사용 가능: {ALL_STRATEGY_NAMES}")
        return

    strategies = get_all_strategies()
    runners = {}
    for name, strategy in strategies.items():
        trader = PaperTrader(strategy_name=name, log_trades=True)
        runners[name] = (strategy, trader)

    log.info("=" * 60)
    log.info("  BTC 자동매매 시스템 — 멀티 전략 시뮬레이션")
    log.info(f"  마켓: {config.MARKET} | {config.CANDLE_UNIT}분봉")
    log.info(f"  활성 전략: {active_name} ({strategies[active_name].name})")
    log.info(f"  시뮬레이션 전략: {', '.join(strategies.keys())}")
    log.info(f"  초기 잔고: {config.PAPER_INITIAL_BALANCE:,.0f} KRW (전략별 독립)")
    log.info(f"  체크 주기: {config.CHECK_INTERVAL_SECONDS}초")
    log.info(f"  비교 주기: {config.COMPARE_EVERY_N_CYCLES}사이클")
    log.info("=" * 60)

    client = UpbitClient()
    last_report_date  = None
    cycle_count       = 0
    current_sentiment = get_sentiment()
    notify_sentiment(current_sentiment)

    log.info("시스템 시작. Ctrl+C로 종료.")

    try:
        while True:
            cycle_count += 1
            log.info(f"─── 사이클 #{cycle_count} ───")

            if cycle_count % config.SENTIMENT_REFRESH_CYCLES == 0:
                log.info("센티먼트 갱신 중...")
                current_sentiment = get_sentiment(use_cache=False)

            try:
                results = run_multi_cycle(
                    client, runners, current_sentiment, active_name
                )
            except Exception as e:
                log.error(f"사이클 오류: {e}", exc_info=True)
                time.sleep(30)
                continue

            active_status, active_signal = results.get(active_name, (None, None))

            if cycle_count % SUMMARY_EVERY_N_CYCLES == 0 and active_status:
                notify_summary(cycle_count, active_status, active_signal, current_sentiment)

            if cycle_count % config.COMPARE_EVERY_N_CYCLES == 0:
                all_statuses = {n: r[0] for n, r in results.items()}
                log_strategy_comparison(all_statuses, active_name)
                notify_strategy_comparison(all_statuses, active_name, cycle_count)

            today = datetime.now().date()
            if last_report_date != today and datetime.now().hour >= 23:
                all_statuses = {n: r[0] for n, r in results.items()}
                active_trades = runners[active_name][1].trade_history
                save_daily_report(
                    active_status, active_trades,
                    all_statuses=all_statuses, active_name=active_name,
                )
                last_report_date = today

            log.info(f"다음 체크까지 {config.CHECK_INTERVAL_SECONDS}초 대기...")
            time.sleep(config.CHECK_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        log.info("종료 신호. 최종 리포트 생성 중...")
        ticker      = client.get_ticker(config.MARKET)
        final_price = float(ticker.get("trade_price", 0))
        if final_price > 0:
            all_statuses = {}
            for name, (strategy, trader) in runners.items():
                all_statuses[name] = trader.status(final_price)
            log_strategy_comparison(all_statuses, active_name)
            active_trades = runners[active_name][1].trade_history
            save_daily_report(
                all_statuses[active_name], active_trades,
                all_statuses=all_statuses, active_name=active_name,
            )
        log.info("시스템 종료.")


if __name__ == "__main__":
    main()
