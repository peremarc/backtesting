from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from statistics import mean

from app.domains.backtests.datasets import DatasetSnapshot, build_dataset_snapshot
from app.domains.backtests.schemas import BacktestSpec, DailyBar


class RunCancelled(RuntimeError):
    pass


@dataclass(frozen=True)
class ExecutedTrade:
    scope: str
    symbol: str
    side: str
    entry_date: date
    exit_date: date
    entry_price: float
    exit_price: float
    quantity: int
    pnl_abs: float
    pnl_pct: float
    bars_held: int
    exit_reason: str


@dataclass(frozen=True)
class EquityPoint:
    scope: str
    trade_date: date
    equity: float
    cash: float
    position_value: float


@dataclass(frozen=True)
class EngineResult:
    dataset_snapshot: DatasetSnapshot
    split_summary: dict
    metrics_by_scope: dict[str, dict]
    trades: list[ExecutedTrade]
    equity_points: list[EquityPoint]
    result_summary: dict


def run_backtest_spec(spec: BacktestSpec, *, cancel_requested) -> EngineResult:
    dataset_snapshot = build_dataset_snapshot(spec)
    segments = _segment_bars(dataset_snapshot.symbol_bars, train_ratio=spec.validation_plan.train_ratio)
    split_summary = _build_split_summary(
        segments,
        split_mode=spec.validation_plan.split_mode,
        train_ratio=spec.validation_plan.train_ratio,
    )
    trades: list[ExecutedTrade] = []
    equity_points: list[EquityPoint] = []
    metrics_by_scope: dict[str, dict] = {}

    for scope in ("overall", "in_sample", "out_of_sample"):
        scope_bars = segments[scope]
        scope_trades, scope_equity = _run_scope(scope, scope_bars, spec, cancel_requested=cancel_requested)
        trades.extend(scope_trades)
        equity_points.extend(scope_equity)
        metrics_by_scope[scope] = _compute_metrics(
            scope=scope,
            trades=scope_trades,
            equity_points=scope_equity,
            initial_cash=spec.execution_model.initial_cash,
            symbol_count=max(len(scope_bars), 1),
            dataset_version=dataset_snapshot.dataset_version,
        )

    result_summary = {
        "engine": spec.strategy.engine,
        "dataset_version": dataset_snapshot.dataset_version,
        "symbol_count": len(dataset_snapshot.symbol_bars),
        "scopes_completed": list(metrics_by_scope),
        "overall_trade_count": metrics_by_scope["overall"]["trade_count"],
        "overall_total_return_pct": metrics_by_scope["overall"]["total_return_pct"],
        "split_summary": split_summary,
    }
    return EngineResult(
        dataset_snapshot=dataset_snapshot,
        split_summary=split_summary,
        metrics_by_scope=metrics_by_scope,
        trades=trades,
        equity_points=equity_points,
        result_summary=result_summary,
    )


def _segment_bars(symbol_bars: dict[str, list[DailyBar]], *, train_ratio: float) -> dict[str, dict[str, list[DailyBar]]]:
    overall = {symbol: list(bars) for symbol, bars in symbol_bars.items()}
    in_sample: dict[str, list[DailyBar]] = {}
    out_of_sample: dict[str, list[DailyBar]] = {}
    for symbol, bars in symbol_bars.items():
        if len(bars) < 4:
            in_sample[symbol] = list(bars)
            out_of_sample[symbol] = []
            continue
        split_index = max(2, min(len(bars) - 1, int(len(bars) * train_ratio)))
        in_sample[symbol] = list(bars[:split_index])
        out_of_sample[symbol] = list(bars[split_index:])
    return {"overall": overall, "in_sample": in_sample, "out_of_sample": out_of_sample}


def _run_scope(scope: str, symbol_bars: dict[str, list[DailyBar]], spec: BacktestSpec, *, cancel_requested) -> tuple[list[ExecutedTrade], list[EquityPoint]]:
    if not symbol_bars:
        return [], []
    per_symbol_cash = spec.execution_model.initial_cash / max(len(symbol_bars), 1)
    symbol_equity: dict[str, list[EquityPoint]] = {}
    trades: list[ExecutedTrade] = []
    for symbol, bars in symbol_bars.items():
        if cancel_requested():
            raise RunCancelled("Backtest run cancelled by user.")
        symbol_trades, equity_points = _simulate_symbol(
            scope=scope,
            symbol=symbol,
            bars=bars,
            allocated_cash=per_symbol_cash,
            spec=spec,
            cancel_requested=cancel_requested,
        )
        trades.extend(symbol_trades)
        symbol_equity[symbol] = equity_points
    return trades, _aggregate_equity(scope, symbol_equity, per_symbol_cash)


def _simulate_symbol(
    *,
    scope: str,
    symbol: str,
    bars: list[DailyBar],
    allocated_cash: float,
    spec: BacktestSpec,
    cancel_requested,
) -> tuple[list[ExecutedTrade], list[EquityPoint]]:
    if spec.strategy.entry_rule.kind == "moving_average_cross":
        return _simulate_symbol_moving_average(
            scope=scope,
            symbol=symbol,
            bars=bars,
            allocated_cash=allocated_cash,
            spec=spec,
            cancel_requested=cancel_requested,
        )
    return _simulate_symbol_breakout(
        scope=scope,
        symbol=symbol,
        bars=bars,
        allocated_cash=allocated_cash,
        spec=spec,
        cancel_requested=cancel_requested,
    )


def _simulate_symbol_breakout(
    *,
    scope: str,
    symbol: str,
    bars: list[DailyBar],
    allocated_cash: float,
    spec: BacktestSpec,
    cancel_requested,
) -> tuple[list[ExecutedTrade], list[EquityPoint]]:
    if not bars:
        return [], []
    commission_rate = spec.execution_model.commission_bps / 10_000.0
    slippage_rate = spec.execution_model.slippage_bps / 10_000.0
    lookback = spec.strategy.entry_rule.lookback_days or 20
    max_hold_days = spec.strategy.exit_rule.max_hold_days or 10
    stop_loss_pct = spec.strategy.exit_rule.stop_loss_pct or 0.05
    take_profit_pct = spec.strategy.exit_rule.take_profit_pct or 0.10
    position_size_pct = spec.execution_model.position_size_pct

    trades: list[ExecutedTrade] = []
    equity_points: list[EquityPoint] = []
    cash = allocated_cash
    position: dict | None = None

    for index, bar in enumerate(bars):
        if cancel_requested():
            raise RunCancelled("Backtest run cancelled by user.")

        if position is not None:
            bars_held = index - position["entry_index"]
            exit_price: float | None = None
            exit_reason: str | None = None
            stop_price = position["entry_price"] * (1 - stop_loss_pct)
            take_price = position["entry_price"] * (1 + take_profit_pct)
            if index > position["entry_index"]:
                if bar.low <= stop_price:
                    exit_price = stop_price * (1 - slippage_rate)
                    exit_reason = "stop_loss"
                elif bar.high >= take_price:
                    exit_price = take_price * (1 - slippage_rate)
                    exit_reason = "take_profit"
                elif bars_held >= max_hold_days:
                    exit_price = bar.close * (1 - slippage_rate)
                    exit_reason = "time_exit"
            if exit_price is not None and exit_reason is not None:
                proceeds = exit_price * position["quantity"]
                exit_commission = proceeds * commission_rate
                cash += proceeds - exit_commission
                pnl_abs = cash - position["cash_before_entry"]
                pnl_pct = pnl_abs / max(position["cash_before_entry"], 1.0)
                trades.append(
                    ExecutedTrade(
                        scope=scope,
                        symbol=symbol,
                        side="long",
                        entry_date=position["entry_date"],
                        exit_date=bar.date,
                        entry_price=round(position["entry_price"], 4),
                        exit_price=round(exit_price, 4),
                        quantity=position["quantity"],
                        pnl_abs=round(pnl_abs, 4),
                        pnl_pct=round(pnl_pct, 6),
                        bars_held=bars_held,
                        exit_reason=exit_reason,
                    )
                )
                position = None

        if position is None and index >= lookback:
            breakout_level = max(item.high for item in bars[index - lookback : index])
            if bar.close > breakout_level:
                entry_price = bar.close * (1 + slippage_rate)
                notional_budget = cash * position_size_pct
                quantity = int(notional_budget // entry_price)
                if quantity > 0:
                    gross_cost = entry_price * quantity
                    entry_commission = gross_cost * commission_rate
                    total_cost = gross_cost + entry_commission
                    if total_cost <= cash:
                        cash_before_entry = cash
                        cash -= total_cost
                        position = {
                            "entry_index": index,
                            "entry_date": bar.date,
                            "entry_price": entry_price,
                            "quantity": quantity,
                            "cash_before_entry": cash_before_entry,
                        }

        if position is None:
            position_value = 0.0
        else:
            position_value = position["quantity"] * bar.close
        equity_points.append(
            EquityPoint(
                scope=scope,
                trade_date=bar.date,
                equity=round(cash + position_value, 4),
                cash=round(cash, 4),
                position_value=round(position_value, 4),
            )
        )

    if position is not None:
        final_bar = bars[-1]
        exit_price = final_bar.close * (1 - slippage_rate)
        proceeds = exit_price * position["quantity"]
        exit_commission = proceeds * commission_rate
        cash += proceeds - exit_commission
        pnl_abs = cash - position["cash_before_entry"]
        pnl_pct = pnl_abs / max(position["cash_before_entry"], 1.0)
        trades.append(
            ExecutedTrade(
                scope=scope,
                symbol=symbol,
                side="long",
                entry_date=position["entry_date"],
                exit_date=final_bar.date,
                entry_price=round(position["entry_price"], 4),
                exit_price=round(exit_price, 4),
                quantity=position["quantity"],
                pnl_abs=round(pnl_abs, 4),
                pnl_pct=round(pnl_pct, 6),
                bars_held=max(0, len(bars) - 1 - position["entry_index"]),
                exit_reason="segment_end",
            )
        )
        equity_points[-1] = EquityPoint(
            scope=scope,
            trade_date=final_bar.date,
            equity=round(cash, 4),
            cash=round(cash, 4),
            position_value=0.0,
        )

    return trades, equity_points


def _simulate_symbol_moving_average(
    *,
    scope: str,
    symbol: str,
    bars: list[DailyBar],
    allocated_cash: float,
    spec: BacktestSpec,
    cancel_requested,
) -> tuple[list[ExecutedTrade], list[EquityPoint]]:
    if not bars:
        return [], []
    commission_rate = spec.execution_model.commission_bps / 10_000.0
    slippage_rate = spec.execution_model.slippage_bps / 10_000.0
    position_size_pct = spec.execution_model.position_size_pct
    fast_window = spec.strategy.entry_rule.fast_window or 20
    slow_window = spec.strategy.entry_rule.slow_window or 50
    closes = [bar.close for bar in bars]
    fast_values = _rolling_mean(closes, fast_window)
    slow_values = _rolling_mean(closes, slow_window)

    trades: list[ExecutedTrade] = []
    equity_points: list[EquityPoint] = []
    cash = allocated_cash
    position: dict | None = None

    for index, bar in enumerate(bars):
        if cancel_requested():
            raise RunCancelled("Backtest run cancelled by user.")

        current_fast = fast_values[index]
        current_slow = slow_values[index]
        previous_fast = fast_values[index - 1] if index > 0 else None
        previous_slow = slow_values[index - 1] if index > 0 else None
        crossed_up = (
            previous_fast is not None
            and previous_slow is not None
            and current_fast is not None
            and current_slow is not None
            and previous_fast <= previous_slow
            and current_fast > current_slow
        )
        crossed_down = (
            previous_fast is not None
            and previous_slow is not None
            and current_fast is not None
            and current_slow is not None
            and previous_fast >= previous_slow
            and current_fast < current_slow
        )

        if position is not None and crossed_down and index > position["entry_index"]:
            exit_price = bar.close * (1 - slippage_rate)
            proceeds = exit_price * position["quantity"]
            exit_commission = proceeds * commission_rate
            cash += proceeds - exit_commission
            pnl_abs = cash - position["cash_before_entry"]
            pnl_pct = pnl_abs / max(position["cash_before_entry"], 1.0)
            trades.append(
                ExecutedTrade(
                    scope=scope,
                    symbol=symbol,
                    side="long",
                    entry_date=position["entry_date"],
                    exit_date=bar.date,
                    entry_price=round(position["entry_price"], 4),
                    exit_price=round(exit_price, 4),
                    quantity=position["quantity"],
                    pnl_abs=round(pnl_abs, 4),
                    pnl_pct=round(pnl_pct, 6),
                    bars_held=index - position["entry_index"],
                    exit_reason="moving_average_crossunder",
                )
            )
            position = None

        if position is None and crossed_up:
            entry_price = bar.close * (1 + slippage_rate)
            notional_budget = cash * position_size_pct
            quantity = int(notional_budget // entry_price)
            if quantity > 0:
                gross_cost = entry_price * quantity
                entry_commission = gross_cost * commission_rate
                total_cost = gross_cost + entry_commission
                if total_cost <= cash:
                    cash_before_entry = cash
                    cash -= total_cost
                    position = {
                        "entry_index": index,
                        "entry_date": bar.date,
                        "entry_price": entry_price,
                        "quantity": quantity,
                        "cash_before_entry": cash_before_entry,
                    }

        position_value = 0.0 if position is None else position["quantity"] * bar.close
        equity_points.append(
            EquityPoint(
                scope=scope,
                trade_date=bar.date,
                equity=round(cash + position_value, 4),
                cash=round(cash, 4),
                position_value=round(position_value, 4),
            )
        )

    if position is not None:
        final_bar = bars[-1]
        exit_price = final_bar.close * (1 - slippage_rate)
        proceeds = exit_price * position["quantity"]
        exit_commission = proceeds * commission_rate
        cash += proceeds - exit_commission
        pnl_abs = cash - position["cash_before_entry"]
        pnl_pct = pnl_abs / max(position["cash_before_entry"], 1.0)
        trades.append(
            ExecutedTrade(
                scope=scope,
                symbol=symbol,
                side="long",
                entry_date=position["entry_date"],
                exit_date=final_bar.date,
                entry_price=round(position["entry_price"], 4),
                exit_price=round(exit_price, 4),
                quantity=position["quantity"],
                pnl_abs=round(pnl_abs, 4),
                pnl_pct=round(pnl_pct, 6),
                bars_held=max(0, len(bars) - 1 - position["entry_index"]),
                exit_reason="segment_end",
            )
        )
        equity_points[-1] = EquityPoint(
            scope=scope,
            trade_date=final_bar.date,
            equity=round(cash, 4),
            cash=round(cash, 4),
            position_value=0.0,
        )

    return trades, equity_points


def _aggregate_equity(scope: str, symbol_equity: dict[str, list[EquityPoint]], allocated_cash: float) -> list[EquityPoint]:
    if not symbol_equity:
        return []
    all_dates = sorted({point.trade_date for points in symbol_equity.values() for point in points})
    by_symbol = {
        symbol: {point.trade_date: point for point in points}
        for symbol, points in symbol_equity.items()
    }
    last_cash = {symbol: allocated_cash for symbol in symbol_equity}
    last_position = {symbol: 0.0 for symbol in symbol_equity}
    aggregated: list[EquityPoint] = []
    for current_date in all_dates:
        total_cash = 0.0
        total_position = 0.0
        for symbol, date_points in by_symbol.items():
            point = date_points.get(current_date)
            if point is not None:
                last_cash[symbol] = point.cash
                last_position[symbol] = point.position_value
            total_cash += last_cash[symbol]
            total_position += last_position[symbol]
        aggregated.append(
            EquityPoint(
                scope=scope,
                trade_date=current_date,
                equity=round(total_cash + total_position, 4),
                cash=round(total_cash, 4),
                position_value=round(total_position, 4),
            )
        )
    return aggregated


def _compute_metrics(
    *,
    scope: str,
    trades: list[ExecutedTrade],
    equity_points: list[EquityPoint],
    initial_cash: float,
    symbol_count: int,
    dataset_version: str,
) -> dict:
    final_equity = equity_points[-1].equity if equity_points else initial_cash
    total_return_pct = ((final_equity / initial_cash) - 1.0) * 100.0 if initial_cash else 0.0
    trade_count = len(trades)
    wins = [trade for trade in trades if trade.pnl_abs > 0]
    losses = [trade for trade in trades if trade.pnl_abs < 0]
    win_rate_pct = (len(wins) / trade_count) * 100.0 if trade_count else 0.0
    avg_trade_return_pct = mean([trade.pnl_pct * 100.0 for trade in trades]) if trades else 0.0
    best_trade_pct = max((trade.pnl_pct * 100.0 for trade in trades), default=0.0)
    worst_trade_pct = min((trade.pnl_pct * 100.0 for trade in trades), default=0.0)
    profit_factor = None
    loss_sum = abs(sum(trade.pnl_abs for trade in losses))
    if loss_sum > 0:
        profit_factor = round(sum(trade.pnl_abs for trade in wins) / loss_sum, 4)
    elif wins:
        profit_factor = None
    max_drawdown_pct = _max_drawdown_pct(equity_points, initial_cash)
    return {
        "scope": scope,
        "dataset_version": dataset_version,
        "symbol_count": symbol_count,
        "bars": len(equity_points),
        "trade_count": trade_count,
        "win_rate_pct": round(win_rate_pct, 4),
        "total_return_pct": round(total_return_pct, 4),
        "final_equity": round(final_equity, 4),
        "avg_trade_return_pct": round(avg_trade_return_pct, 4),
        "best_trade_pct": round(best_trade_pct, 4),
        "worst_trade_pct": round(worst_trade_pct, 4),
        "max_drawdown_pct": round(max_drawdown_pct, 4),
        "profit_factor": profit_factor,
    }


def _build_split_summary(
    segments: dict[str, dict[str, list[DailyBar]]],
    *,
    split_mode: str,
    train_ratio: float,
) -> dict:
    return {
        "split_mode": split_mode,
        "train_ratio": round(train_ratio, 6),
        "scopes": {
            scope: _summarize_scope(scope, symbol_bars)
            for scope, symbol_bars in segments.items()
        },
    }


def _summarize_scope(scope: str, symbol_bars: dict[str, list[DailyBar]]) -> dict:
    total_bars = sum(len(bars) for bars in symbol_bars.values())
    symbols: dict[str, dict] = {}
    first_dates: list[date] = []
    last_dates: list[date] = []
    for symbol, bars in sorted(symbol_bars.items()):
        first_bar = bars[0] if bars else None
        last_bar = bars[-1] if bars else None
        if first_bar is not None:
            first_dates.append(first_bar.date)
        if last_bar is not None:
            last_dates.append(last_bar.date)
        symbols[symbol] = {
            "bar_count": len(bars),
            "start_date": first_bar.date.isoformat() if first_bar else None,
            "end_date": last_bar.date.isoformat() if last_bar else None,
        }
    return {
        "scope": scope,
        "symbol_count": len(symbol_bars),
        "bar_count": total_bars,
        "start_date": min(first_dates).isoformat() if first_dates else None,
        "end_date": max(last_dates).isoformat() if last_dates else None,
        "symbols": symbols,
    }


def _max_drawdown_pct(equity_points: list[EquityPoint], initial_cash: float) -> float:
    peak = initial_cash
    max_drawdown = 0.0
    for point in equity_points:
        peak = max(peak, point.equity)
        if peak <= 0:
            continue
        drawdown = ((point.equity / peak) - 1.0) * 100.0
        max_drawdown = min(max_drawdown, drawdown)
    return max_drawdown


def _rolling_mean(values: list[float], window: int) -> list[float | None]:
    if window <= 0:
        raise ValueError("window must be > 0")
    result: list[float | None] = []
    rolling_sum = 0.0
    for index, value in enumerate(values):
        rolling_sum += value
        if index >= window:
            rolling_sum -= values[index - window]
        if index + 1 < window:
            result.append(None)
        else:
            result.append(rolling_sum / window)
    return result
