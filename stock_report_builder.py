from datetime import datetime, timezone
import json
import os
from typing import cast
from dateutil.relativedelta import relativedelta
import re
import math
import traceback
import finnhub
import trafilatura
import yfinance as yf
from edgar import Company
from edgar._liability_derivation import LiabilityDerivationError
from langchain_core.language_models import BaseChatModel
import pandas as pd
from datetime import timedelta
import requests

from prompts import BATCH_NEWS_ANALYSIS_PROMPT
from classes import  (
    BatchNewsAnalysis, 
    EarningsAndAnalysts, 
    FinnhubNewsResult, Fundamentals, CompanyProfile, FinancialHealth, NewsResult, TechnicalAnalysis, Valuation, OwnershipAndDividends, BusinessExposure, SegmentExposure, StockReport
)
from utils import get_currency_for_country, get_stock_prices

FINNHUB_NEWS_LIMIT = 30

def create_fundamentals(company: Company) -> Fundamentals:
    """
    Extract and calculate the Fundamentals section using EdgarTools.

    Returns values in the company's reporting currency.
    TTM = latest four discrete quarters.
    """

    # Retrieve historical quarterly statements
    income = company.income_statement(
        periods=8,
        annual=False,
        as_dataframe=True,
    )

    cash_flow = company.cash_flow_statement(
        periods=8,
        annual=False,
        as_dataframe=True,
    )

    # Helpers -------------------------------------------------

    def find_row(df: pd.DataFrame, possible_names: list[str]):
        """Find a statement row using case-insensitive label matching."""
        for index in df.index:
            label = str(index).lower().strip()
            for name in possible_names:
                if name.lower() in label:
                    return df.loc[index]

        return None

    def get_quarter_values(df, names, periods=4):
        """Return values newest-first from the quarter columns only."""
        row = find_row(df, names)

        if row is None:
            return None

        quarter_columns = [
            column
            for column in df.columns
            if re.fullmatch(
                r"Q[1-4]\s+\d{4}", str(column).strip(), re.IGNORECASE
            )
        ]
        values = pd.to_numeric(row.loc[quarter_columns], errors="coerce").iloc[:periods]
        return [None if pd.isna(value) else float(value) for value in values]

    def safe_sum(values):
        if (
            values is None
            or len(values) < 4
            or any(value is None for value in values[:4])
        ):
            return None
        return float(sum(values[:4]))

    def safe_growth(current, previous):
        if current is None or previous is None or previous == 0:
            return None
        return float((current / previous - 1) * 100)

    def safe_margin(numerator, denominator):
        if numerator is None or denominator in (None, 0):
            return None
        return float(numerator / denominator)

    # Income statement ---------------------------------------

    revenue_q = get_quarter_values(
        income,
        ["Revenue", "Revenues", "SalesRevenueNet"]
    )

    gross_profit_q = get_quarter_values(
        income,
        ["Gross Profit", "GrossProfit"]
    )

    operating_income_q = get_quarter_values(
        income,
        ["Operating Income", "OperatingIncomeLoss"]
    )

    net_income_q = get_quarter_values(
        income,
        ["Net Income", "NetIncomeLoss"]
    )

    diluted_eps_q = get_quarter_values(
        income,
        ["Diluted EPS", "EarningsPerShareDiluted"]
    )

    eps_q = get_quarter_values(
        income,
        ["Basic EPS", "EarningsPerShareBasic"]
    )

    # TTM calculations ---------------------------------------

    revenue_ttm = safe_sum(revenue_q)
    gross_profit_ttm = safe_sum(gross_profit_q)
    operating_income_ttm = safe_sum(operating_income_q)
    net_income_ttm = safe_sum(net_income_q)
    diluted_eps_ttm = safe_sum(diluted_eps_q)

    # Revenue growth: compare latest 4 quarters with the prior 4
    revenue_all = get_quarter_values(
        income,
        ["Revenue", "Revenues", "SalesRevenueNet"],
        periods=8,
    )

    revenue_growth = None

    if revenue_all is not None and len(revenue_all) >= 8:
        current_ttm = safe_sum(revenue_all[:4])
        previous_ttm = safe_sum(revenue_all[4:8])
        revenue_growth = safe_growth(current_ttm, previous_ttm)

    # Earnings growth based on net income
    net_income_all = get_quarter_values(
        income,
        ["Net Income", "NetIncomeLoss"],
        periods=8,
    )

    earnings_growth = None

    if net_income_all is not None and len(net_income_all) >= 8:
        current_ttm = safe_sum(net_income_all[:4])
        previous_ttm = safe_sum(net_income_all[4:8])
        earnings_growth = safe_growth(current_ttm, previous_ttm)

    # Cash flow ----------------------------------------------

    operating_cash_flow_q = get_quarter_values(
        cash_flow,
        [
            "Operating Cash Flow",
            "Net Cash Provided By Operating Activities",
        ],
    )

    capex_q = get_quarter_values(
        cash_flow,
        [
            "Capital Expenditure",
            "Payments To Acquire Property Plant And Equipment",
        ],
    )

    operating_cash_flow_ttm = safe_sum(operating_cash_flow_q)
    capex_ttm = safe_sum(capex_q)

    free_cash_flow = None

    if operating_cash_flow_ttm is not None and capex_ttm is not None:
        free_cash_flow = operating_cash_flow_ttm - abs(capex_ttm)

    # Output --------------------------------------------------

    return Fundamentals(
        revenue_ttm=revenue_ttm,
        revenue_growth_yoy_pct=revenue_growth,
        eps=eps_q[0] if eps_q else None,
        diluted_eps_ttm=diluted_eps_ttm,
        earnings_growth_yoy_pct=earnings_growth,
        gross_profit_ttm=gross_profit_ttm,
        gross_margin=safe_margin(gross_profit_ttm, revenue_ttm),
        operating_income_loss=operating_income_ttm,
        operating_margin_ttm=safe_margin(
            operating_income_ttm, revenue_ttm
        ),
        net_income_loss=net_income_ttm,
        profit_margin_ttm=safe_margin(net_income_ttm, revenue_ttm),
        free_cash_flow=free_cash_flow,
    )

def create_profile(ticker: str, finnhub_api_key: str) -> CompanyProfile:

    client = finnhub.Client(api_key=finnhub_api_key)
    profile = client.company_profile2(symbol=ticker)

    return CompanyProfile(
        ticker = ticker,
        name = profile.get("name"),
        industry = profile.get("finnhubIndustry"),
        country = profile.get("country"),
        exchange = profile.get("exchange"),
        market_cap = (
            profile["marketCapitalization"] * 1_000_000
            if profile.get("marketCapitalization") is not None
            else None
        ),
    )


def create_financial_health(company: Company) -> FinancialHealth:
    """
    Populate FinancialHealth using EdgarTools financial statements.

    Values are returned in the company's reporting currency.
    """

    financials = company.get_financials()

    if financials is None:
        raise ValueError(
            f"No financial statements available for {company}"
        )

    # ---------------------------------------------------------
    # Existing EdgarTools getters
    # ---------------------------------------------------------

    def safe_getter(method_name: str):
        method = getattr(financials, method_name, None)

        if method is None:
            return None

        try:
            value = method()
            return float(value) if value is not None else None
        except (ValueError, TypeError, AttributeError):
            return None

    assets = safe_getter("get_total_assets")
    liabilities = safe_getter("get_total_liabilities")
    equity = safe_getter("get_stockholders_equity")

    current_assets = safe_getter("get_current_assets")
    current_liabilities = safe_getter("get_current_liabilities")

    if liabilities is None:
        try:
            result = financials.derive_total_liabilities()
            liabilities = float(result.value)
        except LiabilityDerivationError:
            liabilities = None

    # ---------------------------------------------------------
    # Balance sheet DataFrame
    # ---------------------------------------------------------

    balance_sheet = financials.balance_sheet()
    df = balance_sheet.to_dataframe(view="summary", presentation=False)

    if df is None or df.empty:
        raise ValueError("Balance sheet DataFrame is empty")

    def normalise_label(value) -> str:
        """Normalise XBRL concepts and human-readable labels."""
        value = str(value).lower().strip()

        # Remove XBRL namespace prefixes used in EdgarTools concept metadata.
        if ":" in value:
            value = value.split(":")[-1]
        elif "_" in value and value.split("_", 1)[0] in {
            "us-gaap", "ifrs-full", "dei"
        }:
            value = value.split("_", 1)[1]

        return re.sub(r"[^a-z0-9]", "", value)

    def get_row_labels(index, row) -> list[str]:
        """Collect possible labels from the index and metadata columns."""
        labels = [normalise_label(part) for part in (
            index if isinstance(index, tuple) else (index,)
        )]

        for column in (
            "label", "concept", "standard_concept", "name", "account"
        ):
            if column in df.columns:
                labels.append(normalise_label(row[column]))

        return labels

    def get_latest_value(row) -> float | None:
        """Extract the value from the latest reporting-period column."""

        # Prefer columns that look like reporting dates
        date_columns = []

        for column in df.columns:
            try:
                date = pd.to_datetime(str(column), errors="raise")
                if pd.notna(date):
                    date_columns.append((date, column))
            except (ValueError, TypeError):
                continue

        if date_columns:
            latest_column = max(date_columns, key=lambda x: x[0])[1]
            value = pd.to_numeric(row[latest_column], errors="coerce")
            return float(value) if pd.notna(value) else None

        # Fallback: use the last available numeric value
        excluded = {
            "label", "concept", "name", "account",
            "unit", "units", "scale", "decimals"
        }

        numeric_values = []

        for column in df.columns:
            if str(column).lower() in excluded:
                continue

            value = pd.to_numeric(row[column], errors="coerce")

            if pd.notna(value):
                numeric_values.append(float(value))

        return numeric_values[-1] if numeric_values else None

    def find_value(aliases: list[str]) -> float | None:
        """
        Find a balance-sheet value using alternative XBRL
        concept names or human-readable row labels.
        """

        aliases = [normalise_label(alias) for alias in aliases]

        for index, row in df.iterrows():
            labels = get_row_labels(index, row)

            if any(label in aliases for label in labels):
                return get_latest_value(row)

        return None

    # ---------------------------------------------------------
    # Cash and short-term investments
    # ---------------------------------------------------------

    # Prefer an explicitly reported combined value
    cash_and_investments = find_value([
        "CashCashEquivalentsAndShortTermInvestments",
        "CashAndCashEquivalentsAndShortTermInvestments",
        "CashAndShortTermInvestments",
    ])

    if cash_and_investments is None:

        cash = find_value([
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
            "CashAndCashEquivalents",
            "CashAndCashEquivalentsAtCarryingValue",
        ])

        short_term_investments = find_value([
            "ShortTermInvestments",
            "MarketableSecuritiesCurrent",
            "AvailableForSaleSecuritiesCurrent",
        ])

        if cash is not None or short_term_investments is not None:
            cash_and_investments = (
                (cash or 0) + (short_term_investments or 0)
            )

    # ---------------------------------------------------------
    # Total debt
    # ---------------------------------------------------------

    # Prefer a directly reported total debt value
    total_debt = find_value([
        "TotalDebt",
        "DebtCurrentAndNoncurrent",
        "LongTermAndShortTermDebt",
        "LongTermDebtAndShortTermDebt",
        "LongTermDebtAndShortTermBorrowings",
        "TotalDebtAndFinanceLeaseObligations",
        "LongTermDebtAndFinanceLeaseObligations",
        "LongTermDebtAndCapitalLeaseObligations",
    ])

    if total_debt is None:

        # Current debt: prefer a combined current debt value
        current_debt = find_value([
            "ShortTermDebtAndCurrentPortionOfLongTermDebt",
            "LongTermDebtAndFinanceLeaseObligationsCurrent",
            "LongTermDebtAndCapitalLeaseObligationsCurrent",
            "ShortTermDebtCurrent",
            "ShortTermDebt",
            "ShortTermBorrowings",
            "LongTermDebtCurrent",
            "CurrentPortionOfLongTermDebt",
            "CommercialPaper",
            "NotesPayableCurrent",
            "OperatingLeaseCurrentDebtEquivalent",
            "OperatingLeaseLiabilityCurrent",
        ])

        # Non-current debt
        long_term_debt = find_value([
            "LongTermDebtAndFinanceLeaseObligationsNoncurrent",
            "LongTermDebtAndCapitalLeaseObligationsNoncurrent",
            "LongTermDebtNoncurrent",
            "LongTermDebt",
            "LongTermBorrowings",
            "OperatingLeaseNonCurrentDebtEquivalent",
            "OperatingLeaseLiabilityNoncurrent",
        ])

        if current_debt is not None or long_term_debt is not None:
            total_debt = (
                (current_debt or 0) + (long_term_debt or 0)
            )

    # ---------------------------------------------------------
    # Ratios
    # ---------------------------------------------------------

    current_ratio = (
        current_assets / current_liabilities
        if current_assets is not None
        and current_liabilities not in (None, 0)
        else None
    )

    debt_to_equity = (
        total_debt / equity
        if total_debt is not None
        and equity not in (None, 0)
        else None
    )

    # ---------------------------------------------------------
    # Return model
    # ---------------------------------------------------------

    return FinancialHealth(
        total_debt=total_debt,
        cash_and_short_term_investments=cash_and_investments,
        assets=assets,
        liabilities=liabilities,
        equity=equity,
        current_ratio=current_ratio,
        debt_to_equity=debt_to_equity,
    )


def create_valuation(ticker : str) -> Valuation:
    if not ticker:
        raise ValueError("Ticker must be provided")

    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        info = {}

    def get_value(*keys: str) -> float | None:
        """Return the first available finite numeric value."""
        for key in keys:
            value = info.get(key)

            if value is None:
                continue

            try:
                value = float(value)
                if math.isfinite(value):
                    return value
            except (TypeError, ValueError):
                continue

        return None

    return Valuation(
        price=get_value("currentPrice", "regularMarketPrice"),
        enterprise_value=get_value("enterpriseValue"),
        pe_ratio=get_value("trailingPE"),
        forward_pe=get_value("forwardPE"),
        peg_ratio=get_value("pegRatio"),
        price_to_sales=get_value("priceToSalesTrailing12Months"),
        ev_to_ebitda=get_value("enterpriseToEbitda"),
    )

def create_technical_analysis(ticker : str) -> TechnicalAnalysis:
    if not ticker:
        raise ValueError("Ticker must be provided")

    date_now = datetime.now()
    start_date = (date_now - relativedelta(years=1)).strftime("%Y-%m-%d")
    end_date = date_now.strftime("%Y-%m-%d")

    try:
        price_data = get_stock_prices(ticker, start_date, end_date)
    except Exception:
        price_data = pd.DataFrame()

    def get_close_series() -> pd.Series:
        if price_data is None:
            return pd.Series(dtype="float64")

        if isinstance(price_data, pd.Series):
            closes = price_data
        elif isinstance(price_data, pd.DataFrame):
            if isinstance(price_data.index, pd.MultiIndex):
                try:
                    symbol_values = price_data.index.get_level_values("symbol")
                except KeyError:
                    symbol_values = price_data.index.get_level_values(0)

                if ticker in symbol_values:
                    try:
                        closes = price_data.xs(ticker, level="symbol")
                    except (KeyError, ValueError):
                        closes = price_data.xs(ticker, level=0)
                else:
                    closes = price_data.iloc[:, 0]
            elif "c" in price_data.columns:
                closes = price_data["c"]
            elif "Close" in price_data.columns:
                closes = price_data["Close"]
            else:
                closes = pd.Series(dtype="float64")
        else:
            return pd.Series(dtype="float64")

        if isinstance(closes, pd.DataFrame):
            if "c" in closes.columns:
                closes = closes["c"]
            elif "Close" in closes.columns:
                closes = closes["Close"]
            elif len(closes.columns) == 1:
                closes = closes.iloc[:, 0]
            else:
                return pd.Series(dtype="float64")

        closes = pd.to_numeric(closes, errors="coerce").dropna()
        closes = closes[~closes.index.duplicated(keep="last")]
        closes = closes.sort_index()
        return closes.astype(float)

    def round_metric(value, digits: int = 4) -> float | None:
        if value is None:
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return round(value, digits) if math.isfinite(value) else None

    closes = get_close_series()

    def pct_change(period: int) -> float | None:
        if len(closes) <= period:
            return None
        previous = closes.iloc[-period - 1]
        current = closes.iloc[-1]
        if previous in (None, 0):
            return None
        return round_metric((current / previous - 1) * 100)

    def sma(period: int) -> float | None:
        if len(closes) < period:
            return None
        return round_metric(closes.tail(period).mean())

    latest = round_metric(closes.iloc[-1]) if not closes.empty else None
    sma_20 = sma(20)
    sma_50 = sma(50)
    sma_200 = sma(200)

    def from_sma(sma_value: float | None) -> float | None:
        if latest is None or sma_value in (None, 0):
            return None
        return round_metric((latest / sma_value - 1) * 100)

    def rsi(period: int = 14) -> float | None:
        if len(closes) <= period:
            return None

        delta = closes.diff()
        gains = delta.clip(lower=0)
        losses = -delta.clip(upper=0)
        average_gain = gains.ewm(span=period, adjust=False, min_periods=period).mean()
        average_loss = losses.ewm(span=period, adjust=False, min_periods=period).mean()
        loss = average_loss.iloc[-1]
        gain = average_gain.iloc[-1]

        if not math.isfinite(float(loss)) or not math.isfinite(float(gain)):
            return None
        if loss == 0:
            return 100.0 if gain > 0 else 50.0
        relative_strength = gain / loss
        return round_metric(100 - (100 / (1 + relative_strength)))

    def macd_histogram() -> float | None:
        if len(closes) < 35:
            return None
        ema_12 = closes.ewm(span=12, adjust=False).mean()
        ema_26 = closes.ewm(span=26, adjust=False).mean()
        macd = ema_12 - ema_26
        signal = macd.ewm(span=9, adjust=False).mean()
        return round_metric((macd - signal).iloc[-1])

    def atr_percentage(period: int = 14) -> float | None:
        if len(closes) <= period or latest in (None, 0):
            return None

        true_ranges = closes.diff().abs().dropna()
        if true_ranges.empty:
            return None
        atr = true_ranges.ewm(span=period, adjust=False, min_periods=period).mean().iloc[-1]
        if not math.isfinite(float(atr)):
            return None
        return round_metric(atr / latest * 100)

    def adx(period: int = 14) -> float | None:
        if len(closes) <= period * 2:
            return None

        delta = closes.diff()
        positive_move = delta.clip(lower=0)
        negative_move = -delta.clip(upper=0)
        positive_move = positive_move.where(positive_move > negative_move, 0)
        negative_move = negative_move.where(negative_move > delta.clip(lower=0), 0)

        true_range = delta.abs()
        atr = true_range.ewm(span=period, adjust=False, min_periods=period).mean()
        plus_di = 100 * (
            positive_move.ewm(span=period, adjust=False, min_periods=period).mean()
            / atr
        )
        minus_di = 100 * (
            negative_move.ewm(span=period, adjust=False, min_periods=period).mean()
            / atr
        )

        dx_denominator = plus_di + minus_di
        dx = 100 * (plus_di - minus_di).abs() / dx_denominator.replace(0, pd.NA)
        adx_value = dx.ewm(span=period, adjust=False, min_periods=period).mean().iloc[-1]
        return round_metric(adx_value)

    def bollinger_width(period: int = 20) -> float | None:
        if len(closes) < period:
            return None
        rolling = closes.tail(period)
        mean = rolling.mean()
        if mean in (None, 0):
            return None
        std = rolling.std()
        if not math.isfinite(float(std)):
            return None
        return round_metric((4 * std) / mean)

    high_52w = round_metric(closes.max()) if not closes.empty else None
    low_52w = round_metric(closes.min()) if not closes.empty else None

    def from_52w_high() -> float | None:
        if latest is None or high_52w in (None, 0):
            return None
        return round_metric((latest / high_52w - 1) * 100)

    def position_in_52w_range() -> float | None:
        if latest is None or high_52w is None or low_52w is None:
            return None
        range_size = high_52w - low_52w
        if range_size == 0:
            return None
        return round_metric((latest - low_52w) / range_size * 100)

    relative_volume = None
    avg_volume_30d = None
    try:
        info = yf.Ticker(ticker).info or {}

        for key in ("averageDailyVolume30Day", "averageVolume30d", "averageVolume"):
            volume = info.get(key)
            if volume is not None:
                try:
                    avg_volume_30d = float(volume)
                    if not math.isfinite(avg_volume_30d):
                        avg_volume_30d = None
                    else:
                        break
                except (TypeError, ValueError):
                    continue

        current_volume = None
        for key in ("currentVolume", "regularMarketVolume", "volume"):
            volume = info.get(key)
            if volume is not None:
                try:
                    current_volume = float(volume)
                    if math.isfinite(current_volume):
                        break
                    current_volume = None
                except (TypeError, ValueError):
                    continue

        if avg_volume_30d not in (None, 0) and current_volume is not None:
            relative_volume = round_metric(current_volume / avg_volume_30d)
        if avg_volume_30d is not None:
            avg_volume_30d = round_metric(avg_volume_30d)
    except Exception:
        pass

    return TechnicalAnalysis(
        change_1d_pct=pct_change(1),
        change_1w_pct=pct_change(5),
        change_1m_pct=pct_change(21),
        change_3m_pct=pct_change(63),
        change_6m_pct=pct_change(126),
        change_1y_pct=pct_change(252),
        sma_20=sma_20,
        sma_50=sma_50,
        sma_200=sma_200,
        from_sma_50_pct=from_sma(sma_50),
        from_sma_200_pct=from_sma(sma_200),
        rsi_14=rsi(),
        macd_histogram=macd_histogram(),
        adx_14=adx(),
        atr_pct=atr_percentage(),
        bollinger_width=bollinger_width(),
        relative_volume=relative_volume,
        avg_volume_30d=avg_volume_30d,
        high_52w=high_52w,
        low_52w=low_52w,
        from_52w_high_pct=from_52w_high(),
        position_in_52w_range_pct=position_in_52w_range(),
    )


def create_earnings_and_analysts(ticker : str) -> EarningsAndAnalysts:


    stock = yf.Ticker(ticker)

    print(stock)

    def safe_get(attribute: str):
        """Safely retrieve a yfinance property."""
        try:
            return getattr(stock, attribute, None)
        except Exception:
            return None

    def safe_float(value) -> float | None:
        if value is None:
            return None

        try:
            result = float(value)
            return result if math.isfinite(result) else None
        except (TypeError, ValueError):
            return None

    def get_estimate(df, period: str, column: str) -> float | None:
        if df is None or df.empty:
            return None

        try:
            return safe_float(df.loc[period, column])
        except (KeyError, TypeError, IndexError):
            return None

    def get_date(value) -> str | None:
        if value is None or pd.isna(value):
            return None

        try:
            return pd.Timestamp(value).date().isoformat()
        except (ValueError, TypeError):
            return None

    # --------------------------------------------------
    # Earnings dates and historical EPS
    # --------------------------------------------------

    earnings_dates = safe_get("earnings_dates")

    next_earnings_date = get_date(safe_get("calendar")['Earnings Date'][-1])
    last_earnings_date = None

    last_reported_eps = None
    last_eps_estimate = None
    last_earnings_surprise_pct = None

    if earnings_dates is not None and not earnings_dates.empty:
        dates = earnings_dates.copy()

        # Prefer actual earnings reports over earnings calls.
        if "Event Type" in dates.columns:
            reports = dates[
                dates["Event Type"].astype(str).str.lower() == "earnings"
            ]
            if not reports.empty:
                dates = reports

        dates.index = pd.to_datetime(dates.index, utc=True)
        now = pd.Timestamp.now(tz="UTC")

        past = dates[dates.index < now].sort_index()
        if not past.empty:
            latest = past.iloc[-1]

            last_earnings_date = get_date(past.index[-1])
            last_reported_eps = safe_float(latest.get("Reported EPS"))
            last_eps_estimate = safe_float(latest.get("EPS Estimate"))
            last_earnings_surprise_pct = safe_float(
                latest.get("Surprise(%)", latest.get("Surprise (%)"))
            )

    # Fallback for historical EPS if earnings_dates is unavailable.
    if last_reported_eps is None:
        history = safe_get("earnings_history")

        if history is not None and not history.empty:
            history = history.sort_index()
            latest = history.iloc[-1]

            last_earnings_date = last_earnings_date or get_date(
                history.index[-1]
            )
            last_reported_eps = safe_float(latest.get("epsActual"))
            last_eps_estimate = safe_float(latest.get("epsEstimate"))
            last_earnings_surprise_pct = safe_float(
                latest.get("surprisePercent")
            )

    # --------------------------------------------------
    # Upcoming earnings estimates
    # --------------------------------------------------

    earnings_estimate = safe_get("earnings_estimate")
    revenue_estimate = safe_get("revenue_estimate")

    # 0q represents the current fiscal quarter in Yahoo's estimates.
    next_eps_estimate = get_estimate(
        earnings_estimate, "0q", "avg"
    )

    next_revenue_estimate = get_estimate(
        revenue_estimate, "0q", "avg"
    )

    # --------------------------------------------------
    # EPS estimate revisions over the last 30 days
    # --------------------------------------------------

    eps_revisions = safe_get("eps_revisions")

    eps_revision_up = get_estimate(
        eps_revisions, "0q", "upLast30days"
    )

    eps_revision_down = get_estimate(
        eps_revisions, "0q", "downLast30days"
    )

    # --------------------------------------------------
    # Analyst consensus
    # --------------------------------------------------

    recommendations = safe_get("recommendations_summary")

    analyst_consensus_rating = None
    analyst_ratings_count = None

    if recommendations is not None and not recommendations.empty:
        summary = recommendations.copy()

        if "period" in summary.columns:
            current = summary[
                summary["period"].astype(str) == "0m"
            ]
            row = current.iloc[0] if not current.empty else summary.iloc[0]
        else:
            row = summary.iloc[0]

        rating_columns = [
            "strongBuy",
            "buy",
            "hold",
            "sell",
            "strongSell",
        ]

        ratings = {
            key: safe_float(row.get(key))
            for key in rating_columns
        }

        ratings = {
            key: value for key, value in ratings.items()
            if value is not None
        }

        if ratings:
            analyst_ratings_count = int(sum(ratings.values()))

            if analyst_ratings_count > 0:
                dominant_rating = max(ratings, key=lambda key: ratings[key] or 0.0)

                analyst_consensus_rating = {
                    "strongBuy": "Strong Buy",
                    "buy": "Buy",
                    "hold": "Hold",
                    "sell": "Sell",
                    "strongSell": "Strong Sell",
                }[dominant_rating]

    # --------------------------------------------------
    # Analyst price targets
    # --------------------------------------------------

    targets = safe_get("analyst_price_targets") or {}

    target_price = safe_float(targets.get("mean"))
    low_target = safe_float(targets.get("low"))

    info = safe_get("info") or {}
    current_price = safe_float(
        info.get("currentPrice") or info.get("regularMarketPrice")
    )

    upside_pct = None
    downside_pct = None

    if current_price is not None and current_price > 0:
        if target_price is not None:
            upside_pct = (
                (target_price - current_price) / current_price
            ) * 100

        if low_target is not None:
            downside_pct = (
                (low_target - current_price) / current_price
            ) * 100

    return EarningsAndAnalysts(
        earnings_date=next_earnings_date,
        last_earnings_date=last_earnings_date,
        last_reported_eps=last_reported_eps,
        last_eps_estimate=last_eps_estimate,
        last_earnings_surprise_pct=last_earnings_surprise_pct,
        next_eps_estimate=next_eps_estimate,
        next_revenue_estimate=next_revenue_estimate,
        eps_estimate_revision_up_30d=(
            int(eps_revision_up) if eps_revision_up is not None else None
        ),
        eps_estimate_revision_down_30d=(
            int(eps_revision_down) if eps_revision_down is not None else None
        ),
        analyst_consensus_rating=analyst_consensus_rating,
        analyst_consensus_target_price=target_price,
        analyst_target_upside_pct=upside_pct,
        analyst_target_downside_pct=downside_pct,
        analyst_ratings_count=analyst_ratings_count,
    )

def create_ownership_and_dividends(
    ticker: str,
) -> OwnershipAndDividends:

    ticker = ticker

    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        info = {}

    def get_value(key: str) -> float | None:
        value = info.get(key)

        if value is None:
            return None

        try:
            result = float(value)
            return result if math.isfinite(result) else None
        except (TypeError, ValueError):
            return None

    def get_percentage(key: str) -> float | None:
        value = get_value(key)

        # Yahoo returns ownership and yield proportions as decimals.
        # Convert to percentage points, e.g. 0.15 -> 15.0.
        return value * 100 if value is not None else None

    return OwnershipAndDividends(
        shares_outstanding=get_value("sharesOutstanding"),
        float_shares=get_value("floatShares"),

        short_interest=get_value("sharesShort"),
        short_float_pct=get_percentage("shortPercentOfFloat"),
        days_to_cover=get_value("shortRatio"),

        insiders_pct=get_percentage("heldPercentInsiders"),
        institutions_pct=get_percentage("heldPercentInstitutions"),

        dividend_yield=get_percentage("dividendYield"),
    )

def create_business_exposure(company: Company, currency: str | None) -> BusinessExposure:
    """Extract individually reported product sales from the latest annual filing.

    Currency is supplied by the caller. Shares are fractions of consolidated
    total revenue, assuming all statement values use that currency.
    """
    filing = company.get_filings(form="10-K").latest()

    if filing is None:
        raise ValueError(f"No 10-K filing available for {company}")

    xbrl = filing.xbrl()
    income_statement = xbrl.statements.income_statement(
        view="detailed"
    )
    if income_statement is None:
        raise ValueError(f"No income statement available for {company}")

    df = income_statement.to_dataframe()
    if df is None or df.empty:
        raise ValueError(f"Income statement is empty for {company}")

    annual_columns = [
        (pd.Timestamp(match.group(1)), column)
        for column in df.columns
        if (match := re.fullmatch(r"(\d{4}-\d{2}-\d{2}) \(FY\)", str(column)))
    ]
    if not annual_columns:
        raise ValueError("Income statement has no annual reporting period")

    period_end, period_column = max(annual_columns, key=lambda item: item[0])
    period_end_str = period_end.date().isoformat()
    entity_info = xbrl.entity_info
    fiscal_year = None
    if str(entity_info.get("reporting_end_date")) == period_end_str:
        year = entity_info.get("fiscal_year")
        if year is not None:
            fiscal_year = int(year)

    total_rows = df[
        (df["standard_concept"] == "Revenue") & df["dimension"].eq(False)
    ]
    total_revenue = None
    if len(total_rows) == 1:
        total_row = total_rows.iloc[0]
        value = pd.to_numeric(total_row[period_column], errors="coerce")
        if pd.notna(value) and math.isfinite(float(value)) and value > 0:
            total_revenue = float(value)

    products = []
    seen_members = set()
    for _, row in df.iterrows():
        label = row["label"]
        member = row["dimension_member"]
        member_label = row["dimension_member_label"]
        dimensions = row["dimension_label"]
        if (
            row["dimension"] != True
            or not isinstance(label, str)
            or not isinstance(member, str)
            or not isinstance(member_label, str)
            or not isinstance(dimensions, str)
            or "," in dimensions
            or label != member_label
            or member in seen_members
        ):
            continue

        match = re.fullmatch(r"(.+?)\s+net product sales", label, re.IGNORECASE)
        if not match:
            continue
        value = pd.to_numeric(row[period_column], errors="coerce")
        if pd.isna(value) or not math.isfinite(float(value)):
            continue

        revenue = float(value)
        products.append(SegmentExposure(
            name=match.group(1).strip(),
            share=(
                revenue / total_revenue
                if total_revenue is not None and currency is not None
                else None
            ),
            revenue=revenue,
            currency=currency,
            period_end=period_end_str,
            fiscal_year=fiscal_year,
            period_type="annual",
        ))
        seen_members.add(member)

    return BusinessExposure(revenue_by_product=products)


def fetch_finnhub_news(ticker: str, api_key) -> list[FinnhubNewsResult]:
    """
    Fetch recent company news from Finnhub.

    Args:
        ticker: Stock ticker symbol (e.g. ORCL).
        limit: Maximum number of articles to return.

    Returns:
        List of news article dictionaries.
    """
    api_key = api_key or os.getenv("FINNHUB_API_KEY")

    if not api_key:
        raise ValueError("FINNHUB_API_KEY environment variable not set")

    today = datetime.now(timezone.utc).date()
    from_date = today - timedelta(days=30)

    try : 

        response = requests.get(
            "https://finnhub.io/api/v1/company-news",
            params={
                "symbol": ticker.upper(),
                "from": from_date.isoformat(),
                "to": today.isoformat(),
                "token": api_key,
            },
            timeout=15,
        )

        response.raise_for_status()
        articles = response.json()

        results = []

        for article in articles[:FINNHUB_NEWS_LIMIT]:
            url = article.get("url", "")

            published = article.get("datetime")

            results.append({
                "id": article.get("id"),
                "time_published": (
                    datetime.fromtimestamp(
                        published, tz=timezone.utc
                    ).isoformat().replace("+00:00", "Z")
                    if published else None
                ),
                "title": article.get("headline"),
                "summary": article.get("summary"),
                "source": article.get("source"),
                "category": article.get("category"),
                "topics": [],
                "url": url,
                "overall_sentiment_score": None,
                "overall_sentiment_label": None,
                "relevance": None,
            })

        return results
    except requests.RequestException as e:

        print("Error fetching Finnhub news:", e)
        return []


def extract_article(url: str) -> tuple[str | None, str | None]:
    try:
        response = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()

        final_url = response.url

        text = trafilatura.extract(
            response.text,
            include_comments=False,
            include_tables=False,
        )

        return text, final_url

    except requests.RequestException:
        return None, None


def create_news(
    ticker: str,
    finnhub_api_key: str,
    summarization_llm: BaseChatModel,
    batch_size: int = 5,
) -> list[NewsResult]:
    """
    Fetch recent company news and enrich it with LLM topic, sentiment
    and relevance analysis.

    Articles whose content cannot be extracted are analysed using their
    Finnhub summary. Articles the LLM omits keep empty analysis fields.
    """
    articles = cast(list[NewsResult], fetch_finnhub_news(ticker, finnhub_api_key))
    structured_llm = summarization_llm.with_structured_output(
        BatchNewsAnalysis, method="json_schema"
    )

    for start in range(0, len(articles), batch_size):
        batch = articles[start:start + batch_size]
        prompt_articles = []
        print(
            f"[news:{ticker}] Analysing articles "
            f"{start + 1}-{start + len(batch)} of {len(articles)}",
            flush=True,
        )

        for index, article in enumerate(batch):
            content, final_url = extract_article(article["url"])
            article["url"] = final_url or article["url"]
            prompt_articles.append({
                "article_index": index,
                "title": article["title"],
                "content": content or article["summary"],
            })

        analysis = cast(BatchNewsAnalysis, structured_llm.invoke(
            BATCH_NEWS_ANALYSIS_PROMPT.format(
                ticker=ticker,
                articles=json.dumps(prompt_articles, ensure_ascii=False, indent=2),
            )
        ))

        for result in analysis.articles:
            if not 0 <= result.article_index < len(batch):
                continue

            article = batch[result.article_index]
            article["topics"] = [
                {"topic": topic.topic, "relevance_score": topic.relevance_score}
                for topic in result.topics
            ]
            article["overall_sentiment_score"] = result.overall_sentiment_score
            article["overall_sentiment_label"] = result.overall_sentiment_label
            article["relevance"] = result.relevance

    return articles


def build_stock_report(
    ticker: str,
    finnhub_api_key: str,
    summarization_llm: BaseChatModel,
) -> StockReport:
    """
    Build every section of the StockReport for a ticker.

    A section that fails is logged and left at its empty default so the
    remaining sections are still built.
    """
    ticker = ticker.upper()

    def log(message: str):
        print(f"[stock_report:{ticker}] {message}", flush=True)

    def build(section: str, builder, default):
        log(f"Building {section}...")
        try:
            result = builder()
        except Exception as error:
            log(f"FAILED {section}: {type(error).__name__}: {error}")
            traceback.print_exc()
            return default
        return result

    company_profile = build(
        "company profile",
        lambda: create_profile(ticker, finnhub_api_key),
        CompanyProfile(ticker=ticker),
    )
    currency = get_currency_for_country(company_profile.country)
    fetched_at = datetime.now(timezone.utc).isoformat()

    edgar_company_data = Company(ticker)

    report = StockReport(
        ticker=ticker,
        company_profile=company_profile,
        fundamentals=build(
            "fundamentals",
            lambda: create_fundamentals(edgar_company_data),
            Fundamentals(),
        ),
        financial_health=build(
            "financial health",
            lambda: create_financial_health(edgar_company_data),
            FinancialHealth(),
        ),
        valuation=build(
            "valuation", lambda: create_valuation(ticker), Valuation()
        ),
        technical_analysis=build(
            "technical analysis",
            lambda: create_technical_analysis(ticker),
            TechnicalAnalysis(),
        ),
        earnings_and_analysts=build(
            "earnings and analysts",
            lambda: create_earnings_and_analysts(ticker),
            EarningsAndAnalysts(),
        ),
        ownership_and_dividends=build(
            "ownership and dividends",
            lambda: create_ownership_and_dividends(ticker),
            OwnershipAndDividends(),
        ),
        business_exposure=build(
            "business exposure",
            lambda: create_business_exposure(edgar_company_data, currency),
            BusinessExposure(),
        ),
        news=build(
            "news",
            lambda: create_news(ticker, finnhub_api_key, summarization_llm),
            [],
        ),
        price_asof=fetched_at,
        ratios_asof=fetched_at,
        reporting_currency=currency,
        fundamentals_basis="TTM",
    )
    log("Report complete")
    return report