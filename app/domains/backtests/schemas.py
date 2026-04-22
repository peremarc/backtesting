from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _normalize_symbol(value: str) -> str:
    return value.strip().upper()


def _join_dates(values: list[date]) -> str:
    return ", ".join(item.isoformat() for item in values)


def _join_symbol_issues(values: dict[str, list[date]]) -> str:
    return "; ".join(f"{symbol}={_join_dates(items)}" for symbol, items in sorted(values.items()))


class SourceSpec(BaseModel):
    source_app: str | None = None
    requested_by: str | None = None


class TargetSpec(BaseModel):
    hypothesis_code: str | None = None
    strategy_code: str | None = None
    skill_candidate_code: str | None = None


class UniverseSpec(BaseModel):
    symbols: list[str]

    @field_validator("symbols")
    @classmethod
    def normalize_symbols(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("At least one symbol is required.")
        normalized: list[str] = []
        duplicates: list[str] = []
        seen: set[str] = set()
        for item in value:
            symbol = _normalize_symbol(item)
            if not symbol:
                raise ValueError("symbols must not contain blank entries")
            if symbol in seen and symbol not in duplicates:
                duplicates.append(symbol)
            seen.add(symbol)
            normalized.append(symbol)
        if duplicates:
            raise ValueError(f"symbols contains duplicate entries: {', '.join(duplicates)}")
        return normalized


class DailyBar(BaseModel):
    date: date
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_ohlc(self):
        if self.high < max(self.open, self.close):
            raise ValueError("high must be >= open and close")
        if self.low > min(self.open, self.close):
            raise ValueError("low must be <= open and close")
        return self


class DataSpec(BaseModel):
    source_type: Literal["synthetic_demo", "inline_bars"] = "synthetic_demo"
    timeframe: Literal["1D"] = "1D"
    start_date: date
    end_date: date
    seed: int = 17
    bars_by_symbol: dict[str, list[DailyBar]] | None = None

    @field_validator("bars_by_symbol", mode="before")
    @classmethod
    def normalize_bars_by_symbol(cls, value: Any) -> Any:
        if value is None or not isinstance(value, dict):
            return value
        normalized: dict[str, Any] = {}
        duplicates: list[str] = []
        for raw_symbol, bars in value.items():
            if not isinstance(raw_symbol, str):
                raise ValueError("bars_by_symbol keys must be strings")
            symbol = _normalize_symbol(raw_symbol)
            if not symbol:
                raise ValueError("bars_by_symbol must not contain blank symbol keys")
            if symbol in normalized and symbol not in duplicates:
                duplicates.append(symbol)
            normalized[symbol] = bars
        if duplicates:
            raise ValueError(f"bars_by_symbol contains duplicate symbols: {', '.join(duplicates)}")
        return normalized

    @model_validator(mode="after")
    def validate_dates_and_source(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be >= start_date")
        if self.source_type == "inline_bars" and not self.bars_by_symbol:
            raise ValueError("inline_bars source requires bars_by_symbol")
        if self.source_type != "inline_bars" or not self.bars_by_symbol:
            return self
        empty_symbols = [symbol for symbol, bars in sorted(self.bars_by_symbol.items()) if not bars]
        if empty_symbols:
            raise ValueError(
                f"inline_bars requires at least one bar for symbols: {', '.join(empty_symbols)}"
            )
        duplicate_dates: dict[str, list[date]] = {}
        outside_range: dict[str, list[date]] = {}
        for symbol, bars in sorted(self.bars_by_symbol.items()):
            seen_dates: set[date] = set()
            symbol_duplicates: list[date] = []
            symbol_outside_range: list[date] = []
            for bar in bars:
                if bar.date in seen_dates and bar.date not in symbol_duplicates:
                    symbol_duplicates.append(bar.date)
                seen_dates.add(bar.date)
                if not self.start_date <= bar.date <= self.end_date and bar.date not in symbol_outside_range:
                    symbol_outside_range.append(bar.date)
            if symbol_duplicates:
                duplicate_dates[symbol] = symbol_duplicates
            if symbol_outside_range:
                outside_range[symbol] = symbol_outside_range
        if duplicate_dates:
            raise ValueError(
                f"inline_bars contains duplicate trading dates: {_join_symbol_issues(duplicate_dates)}"
            )
        if outside_range:
            raise ValueError(
                "inline_bars contains bars outside "
                f"{self.start_date.isoformat()}..{self.end_date.isoformat()}: "
                f"{_join_symbol_issues(outside_range)}"
            )
        return self


class EntryRuleSpec(BaseModel):
    kind: Literal["breakout_high"] = "breakout_high"
    lookback_days: int = Field(default=20, ge=2, le=252)


class ExitRuleSpec(BaseModel):
    kind: Literal["risk_or_time"] = "risk_or_time"
    max_hold_days: int = Field(default=10, ge=1, le=252)
    stop_loss_pct: float = Field(default=0.05, gt=0, le=0.99)
    take_profit_pct: float = Field(default=0.10, gt=0, le=5.0)


class StrategySpec(BaseModel):
    engine: Literal["native_daily_ohlcv_replay"] = "native_daily_ohlcv_replay"
    side: Literal["long"] = "long"
    entry_rule: EntryRuleSpec = Field(default_factory=EntryRuleSpec)
    exit_rule: ExitRuleSpec = Field(default_factory=ExitRuleSpec)


class ExecutionModelSpec(BaseModel):
    initial_cash: float = Field(default=100000.0, gt=100)
    position_size_pct: float = Field(default=0.10, gt=0.01, le=1.0)
    commission_bps: float = Field(default=5.0, ge=0, le=1000)
    slippage_bps: float = Field(default=2.0, ge=0, le=1000)


class ValidationPlanSpec(BaseModel):
    split_mode: Literal["date_ratio"] = "date_ratio"
    train_ratio: float = Field(default=0.70, gt=0.1, lt=0.95)


class OutputSpec(BaseModel):
    include_trades: bool = True
    include_equity: bool = True


class BacktestSpec(BaseModel):
    spec_version: Literal["backtest_spec.v1"] = "backtest_spec.v1"
    name: str = Field(min_length=3, max_length=200)
    description: str | None = None
    source: SourceSpec = Field(default_factory=SourceSpec)
    target: TargetSpec = Field(default_factory=TargetSpec)
    universe: UniverseSpec
    data: DataSpec
    strategy: StrategySpec = Field(default_factory=StrategySpec)
    execution_model: ExecutionModelSpec = Field(default_factory=ExecutionModelSpec)
    validation_plan: ValidationPlanSpec = Field(default_factory=ValidationPlanSpec)
    outputs: OutputSpec = Field(default_factory=OutputSpec)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_universe_coverage(self):
        if self.data.source_type != "inline_bars" or not self.data.bars_by_symbol:
            return self
        missing = sorted(symbol for symbol in self.universe.symbols if symbol not in self.data.bars_by_symbol)
        if missing:
            raise ValueError(f"bars_by_symbol is missing symbols: {', '.join(missing)}")
        return self


class BacktestRunRead(BaseModel):
    run_id: str
    status: str
    name: str
    engine: str
    spec_version: str
    dataset_version: str
    requested_by: str | None = None
    source_app: str | None = None
    cancel_requested: bool
    submitted_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    result_summary: dict[str, Any] | None = None


class BacktestMetricScopeRead(BaseModel):
    scope: Literal["overall", "in_sample", "out_of_sample"]
    payload: dict[str, Any]


class BacktestMetricsRead(BaseModel):
    run_id: str
    status: str
    items: list[BacktestMetricScopeRead]


class BacktestTradeRead(BaseModel):
    id: int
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


class BacktestTradesRead(BaseModel):
    run_id: str
    status: str
    items: list[BacktestTradeRead]


class BacktestEquityPointRead(BaseModel):
    scope: str
    trade_date: date
    equity: float
    cash: float
    position_value: float


class BacktestEquityRead(BaseModel):
    run_id: str
    status: str
    items: list[BacktestEquityPointRead]


class BacktestArtifactRead(BaseModel):
    artifact_type: str
    content_type: str
    file_path: str
    size_bytes: int
    payload: dict[str, Any] | None = None


class BacktestArtifactsRead(BaseModel):
    run_id: str
    status: str
    items: list[BacktestArtifactRead]


class CapabilitiesRead(BaseModel):
    service: str
    version: str
    engines: list[str]
    supported_data_sources: list[str]
    supported_timeframes: list[str]
    supported_entry_rules: list[str]
    supported_exit_rules: list[str]
    validation_modes: list[str]


class HealthRead(BaseModel):
    status: str
