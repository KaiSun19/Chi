from datetime import date, timedelta
from getpass import getpass
import os
from datetime import datetime , time as datetimeTime
from zoneinfo import ZoneInfo
import pandas as pd
import yfinance as yf
import time
import numpy as np
from sklearn.linear_model import LinearRegression

from classes import FredSeriesObservationFiltered, FredSeriesStatSummary, StockReport, CompanyProfile, Fundamentals, FinancialHealth, Valuation, TechnicalAnalysis, EarningsAndAnalysts, OwnershipAndDividends, BusinessExposure, NewsResult
from constants import COUNTRY_CURRENCY
from typing import Any, List, Literal, cast

def set_env(var: str):
    if not os.environ.get(var):
        os.environ[var] = getpass.getpass(f"{var}: ")

def get_currency_for_country(country: str | None) -> str | None:
    return COUNTRY_CURRENCY.get(country.strip().upper()) if country else None

def parse_stock_data_to_report(
    stock_data_result: dict[str, Any],
    stock_news_result: list[NewsResult] | None = None,
    ticker: str | None = None,
) -> StockReport:
    """
    Parse Tickerbot API response into a StockReport object.

    Args:
        stock_data_result (dict[str, Any]): The raw response from Tickerbot.
        stock_news_result (list[NewsResult]): The list of news results for the stock.
        ticker (str | None): The ticker symbol to extract from the response.

    Returns:
        StockReport: The parsed stock report.

    Raises:
        ValueError: If the response is invalid or contains multiple tickers without specifying one.
        KeyError: If the specified ticker is not found in the response.
    """

    if not isinstance(stock_data_result, dict) or not stock_data_result:
        raise ValueError("Invalid Tickerbot response")
    

    if not isinstance(stock_data_result, dict):
        raise ValueError("Invalid ticker data")

    if stock_news_result is None:
        stock_news_result = []
    elif not isinstance(stock_news_result, list):
        raise ValueError("Invalid stock news result")

    return StockReport(
        ticker=ticker,
        company_profile=CompanyProfile.model_validate(stock_data_result),
        fundamentals=Fundamentals.model_validate(stock_data_result),
        financial_health=FinancialHealth.model_validate(stock_data_result),
        valuation=Valuation.model_validate(stock_data_result),
        technical_analysis=TechnicalAnalysis.model_validate(stock_data_result),
        earnings_and_analysts=EarningsAndAnalysts.model_validate(stock_data_result),
        ownership_and_dividends=OwnershipAndDividends.model_validate(stock_data_result),
        business_exposure=BusinessExposure.model_validate(stock_data_result),
        news=stock_news_result,

        price_asof=stock_data_result.get("price_asof"),
        ratios_asof=stock_data_result.get("ratios_asof"),
        reporting_currency=stock_data_result.get("reporting_currency"),
        fundamentals_basis=stock_data_result.get("fundamentals_basis"),
    )

def market_session_status() -> Literal["pre_market", "market_hours", "after_market", "weekend"]:
  now_et_dt = datetime.now(ZoneInfo("America/New_York"))
  if now_et_dt.weekday() >= 5:
    return "weekend"

  now_et = now_et_dt.time()

  market_open = datetimeTime(9, 30)
  market_end = datetimeTime(21, 0)

  if now_et < market_open:
    return "pre_market"
  elif market_open <= now_et < market_end:
    return "market_hours"
  else:
    return "after_market"

def get_stock_prices(symbols, start_date: str | None = None, end_date: str | None = None) -> pd.DataFrame:
  """Retrieves stock close prices for one or more symbols using yfinance.

  Args:
    symbols: A stock ticker string (e.g., 'AAPL') or list of ticker strings.
    start_date: Optional start date in %Y-%m-%d format.
    end_date: End date in %Y-%m-%d format.

  Returns:
    A DataFrame indexed by ['symbol', 't'] with close prices in column 'c'.
  """
  if end_date is None:
    raise ValueError("get_stock_prices: end_date is required.")

  retry_count = 3

  if start_date is None:
    start_date = end_date

  single_day = start_date == end_date
  if market_session_status() in ["weekend", "pre_market"] and end_date == datetime.today().strftime('%Y-%m-%d'):
    previous_day = datetime.strptime(end_date, '%Y-%m-%d') - timedelta(days=1)
    while previous_day.weekday() >= 5:  # 5 and 6 correspond to Saturday and Sunday
      previous_day -= timedelta(days=1)
      if not single_day:
        start_date = (datetime.strptime(start_date, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
    previous_day_str = previous_day.strftime('%Y-%m-%d')
    end_date = previous_day_str
    if single_day:
      start_date = previous_day_str

  if type(symbols) == str:
    symbols = [symbols]

  empty_df = pd.DataFrame(columns=['c'], index=pd.MultiIndex.from_arrays([[], []], names=['symbol', 't']))

  if not symbols:
    return empty_df

  # yfinance end date is exclusive, so add one day to include end_date.
  end_date_inclusive = (datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')

  if start_date == end_date:
    start_date = (datetime.strptime(start_date, '%Y-%m-%d') - timedelta(days=5)).strftime('%Y-%m-%d')

  attempts = 0
  while attempts < retry_count:
    try:
      downloaded_prices = yf.download(
        tickers=symbols,
        start=start_date,
        end=end_date_inclusive,
        progress=False,
        auto_adjust=False,
        group_by='ticker',
      )

      if downloaded_prices is not None and not downloaded_prices.empty:
        if isinstance(downloaded_prices.columns, pd.MultiIndex):
          close_df = downloaded_prices.xs('Close', axis=1, level=1)
          available_symbols = [symbol for symbol in symbols if symbol in close_df.columns]

          if available_symbols:
            close_df = close_df[available_symbols]
            close_df = close_df.apply(pd.to_numeric, errors='coerce').dropna(how='all')

            if not close_df.empty:
              final_df = pd.DataFrame(close_df.stack(future_stack=True).dropna(), columns=['c'])
              final_df.index = final_df.index.set_names(['t', 'symbol'])

              t_index = pd.to_datetime(final_df.index.get_level_values('t'))
              if getattr(t_index, 'tz', None) is not None:
                t_index = t_index.tz_localize(None)

              final_df.index = pd.MultiIndex.from_arrays(
                [final_df.index.get_level_values('symbol'), t_index],
                names=['symbol', 't'],
              )
              final_df = final_df.sort_index()
              return final_df
        elif 'Close' in downloaded_prices.columns:
          # Defensive fallback if yfinance returns flat columns for a single symbol.
          close_prices = pd.to_numeric(downloaded_prices['Close'], errors='coerce').dropna()
          if not close_prices.empty:
            final_df = pd.DataFrame({'c': close_prices})
            t_index = pd.to_datetime(final_df.index)
            if getattr(t_index, 'tz', None) is not None:
              t_index = t_index.tz_localize(None)

            final_df.index = pd.MultiIndex.from_arrays(
              [[symbols[0]] * len(final_df), t_index],
              names=['symbol', 't'],
            )
            final_df = final_df.sort_index()
            return final_df

      attempts += 1
      if attempts < retry_count:
        delay = 0.01 * (10 ** attempts)
        print(f"get_stock_prices retry {attempts}/{retry_count - 1}: No data found for {symbols}. Retrying in {delay}s")
        time.sleep(delay)
      else:
        print(f"get_stock_prices: No data found for symbols: {symbols} for dates {start_date} to {end_date}.")

    except Exception as e:
      attempts += 1
      if attempts < retry_count:
        delay = 0.01 * (10 ** attempts)
        print(f"get_stock_prices error for {symbols}: {e}. Retrying in {delay}s")
        time.sleep(delay)
      else:
        print(f"get_stock_prices error for {symbols}: {e}. All retries exhausted.")

  return empty_df


def backfill_missing_data(incomplete_series: pd.Series,
                          benchmark_series: pd.Series) -> pd.Series:
    """
    Backfills missing historical prices using return regression on a benchmark.

    Uses log returns regression:
        r_asset = alpha + beta * r_benchmark

    Then reconstructs missing prices by compounding predicted returns.
    """


    # Drop the symbol level if present in the MultiIndex
    if incomplete_series.index.nlevels > 1: 
        incomplete_series = incomplete_series.droplevel(0)
    if benchmark_series.index.nlevels > 1:
        benchmark_series = benchmark_series.droplevel(0)

    # Align index
    df = pd.concat(
        [incomplete_series.rename("asset"),
         benchmark_series.rename("benchmark")],
        axis=1
    ).sort_index()

    # Compute log returns
    df["asset_ret"] = pd.Series(
        np.log(df["asset"].to_numpy(dtype=float)),
        index=df.index,
    ).diff()
    df["benchmark_ret"] = pd.Series(
        np.log(df["benchmark"].to_numpy(dtype=float)),
        index=df.index,
    ).diff()

    # Only train on periods where both returns exist
    train = df.dropna(subset=["asset_ret", "benchmark_ret"])

    print(train)

    if len(train) < 20:
        print("Not enough overlapping return data.")
        return incomplete_series.reindex(benchmark_series.index)

    # Fit regression on returns
    X = train[["benchmark_ret"]]
    y = train["asset_ret"]

    model = LinearRegression()
    model.fit(X, y)

    alpha = model.intercept_
    beta = model.coef_[0]

    # Predict missing asset returns
    missing = df[df["asset"].isna() & df["benchmark_ret"].notna()].copy()

    if missing.empty:
        return incomplete_series.reindex(benchmark_series.index)

    missing["predicted_ret"] = alpha + beta * missing["benchmark_ret"]

    # Reconstruct prices by walking backward from first known price
    backfilled = df["asset"].copy()

    first_valid_index = df["asset"].first_valid_index()

    if first_valid_index is None:
        return incomplete_series.reindex(benchmark_series.index)

    # Backfill backwards only
    asset_values = df["asset"].to_numpy(dtype=float)
    first_valid_position = df.index.get_loc(first_valid_index)
    if not isinstance(first_valid_position, int):
        raise ValueError("Asset and benchmark index must contain unique dates")
    prev_price = float(asset_values[first_valid_position])

    prior_dates = df.loc[:first_valid_index].index[::-1]

    for date in prior_dates[1:]:
        date_position = df.index.get_loc(date)
        if not isinstance(date_position, int):
            raise ValueError("Asset and benchmark index must contain unique dates")
        if pd.isna(backfilled.at[date]):
            benchmark_return = float(df["benchmark_ret"].to_numpy(dtype=float)[date_position])
            if not pd.isna(benchmark_return):
                predicted_ret = alpha + beta * float(benchmark_return)
                prev_price = prev_price / np.exp(predicted_ret)
                backfilled.at[date] = prev_price
        else:
            prev_price = float(backfilled.to_numpy(dtype=float)[date_position])

    return backfilled.reindex(benchmark_series.index)

def get_returns_df_from_prices(prices_df: pd.DataFrame, ticker_list: List[str]) -> pd.DataFrame:

  prices_df_copy = prices_df.copy()

  if prices_df.index.nlevels > 1:
    prices_collection: dict[str, pd.Series] = {}
    for ticker in ticker_list:
      prices_collection[ticker] = prices_df.loc[ticker]['c']
    prices_df_copy = pd.DataFrame(prices_collection)

  price_ratios = prices_df_copy / prices_df_copy.shift(1)
  return pd.DataFrame(
      np.log(price_ratios.to_numpy(dtype=float)),
      index=price_ratios.index,
      columns=price_ratios.columns,
  ).dropna()


def get_sharpe_ratio(
    returns_df: pd.DataFrame | pd.Series,
    return_col: str | None = None,
) -> float:
    """
    Calculates the annualized Sharpe ratio from a DataFrame or Series of periodic returns.
    Assumes risk free rate is the return of a 3-Month US Treasury Bill and no. trading days in a year is 252
    """
    periods_per_year = 252
    risk_free_rate = get_stock_prices('^IRX' , start_date = (datetime.today() - pd.DateOffset(days=7)).strftime('%Y-%m-%d'), end_date=datetime.today().strftime('%Y-%m-%d')).loc['^IRX'].iloc[-1]['c'] / 100

    if returns_df.empty:
        return np.nan

    if isinstance(returns_df, pd.Series):
        returns_df = returns_df.to_frame()

    if return_col is not None:
        if return_col not in returns_df.columns:
            raise ValueError(f"Column '{return_col}' not found in DataFrame.")
        returns = returns_df[return_col].dropna()
    else:
        returns = returns_df[returns_df.columns[0]].dropna()

    if len(returns) < 2:
        return np.nan

    rf_per_period = (1 + risk_free_rate) ** (1 / periods_per_year) - 1
    excess_returns = returns - rf_per_period

    std_dev = excess_returns.std(ddof=1)
    if std_dev == 0 or np.isnan(std_dev):
        return np.nan

    sharpe_ratio = (excess_returns.mean() / std_dev) * np.sqrt(periods_per_year)
    return float(sharpe_ratio)


def get_max_drawdown(
    returns_df: pd.DataFrame | pd.Series,
    return_col: str | None = None,
) -> float:
    """
    Calculates the maximum drawdown of a returns series or DataFrame.
    """
    if returns_df.empty:
        return np.nan

    if isinstance(returns_df, pd.Series):
        returns_df = returns_df.to_frame()

    if return_col is not None:
        if return_col not in returns_df.columns:
            raise ValueError(f"Column '{return_col}' not found in DataFrame.")
        returns = returns_df[return_col].dropna()
    else:
        returns = returns_df[returns_df.columns[0]].dropna()

    if len(returns) == 0:
        return np.nan

    cumulative_wealth = (returns).cumsum().apply(np.exp)
    running_max = cumulative_wealth.cummax()
    drawdowns = (cumulative_wealth - running_max) / running_max
    return float(abs(drawdowns.min()))


def get_cvar(returns_df : pd.DataFrame | pd.Series, return_col : str | None = None , alpha = 0.95) -> float:
  """
  Calculates the Conditional Value-at-Risk (CVaR) of a returns series or DataFrame.
  """
  if returns_df.empty:
      return np.nan

  if isinstance(returns_df, pd.Series):
      returns_df = returns_df.to_frame()

  if return_col is not None:
      if return_col not in returns_df.columns:
          raise ValueError(f"Column '{return_col}' not found in DataFrame.")
      returns = returns_df[return_col].dropna()
  else:
      returns = returns_df[returns_df.columns[0]].dropna()

  cutoff_index = max(1, int(round(len(returns) * (1 - alpha))))
  returns_at_cvar = returns.sort_values(ascending=True)[:cutoff_index]
  return float(returns_at_cvar.mean())

def compute_fred_stat_summary(
    series_data: list[FredSeriesObservationFiltered],
    description: str,
) -> list[FredSeriesStatSummary]:
    """Summarize available observations by year using population standard deviation.

    FRED's "." missing values are excluded; years without values are omitted.
    """
    values_by_year: dict[int, list[float]] = {}
    for observation in series_data:
        if observation["value"] == ".":
            continue
        year = date.fromisoformat(observation["date"]).year
        values_by_year.setdefault(year, []).append(float(observation["value"]))

    return [
        {
            "year": year,
            "description": description,
            "average": cast(float, np.round(np.mean(values), 4)),
            "high": cast(float, max(values)),
            "low": cast(float, min(values)),
            "standard_deviation": cast(float, np.round(np.std(values, ddof=0), 4)),
        }
        for year, values in sorted(values_by_year.items())
    ]
