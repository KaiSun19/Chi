from datetime import timedelta
from getpass import getpass
import os
from datetime import datetime , time as datetimeTime
from zoneinfo import ZoneInfo
import pandas as pd
import yfinance as yf
import time
import numpy as np
from sklearn.linear_model import LinearRegression

from pydantic import Field

from classes import StockReport, CompanyProfile, Fundamentals, FinancialHealth, Valuation, TechnicalAnalysis, EarningsAndAnalysts, OwnershipAndDividends, BusinessExposure, NewsResult
from pydantic import Field
from typing import Any, Literal

def set_env(var: str):
    if not os.environ.get(var):
        os.environ[var] = getpass.getpass(f"{var}: ")

def parse_stock_data_to_report(
    stock_data_result: dict[str, Any],
    stock_news_result: list[NewsResult] = Field(default_factory=list),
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

    if not isinstance(stock_news_result, list):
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
    
  if market_session_status() in ["weekend", "pre_market"] and end_date == datetime.today().strftime('%Y-%m-%d'):
    previous_day = datetime.strptime(end_date, '%Y-%m-%d') - timedelta(days=1)
    while previous_day.weekday() >= 5:  # 5 and 6 correspond to Saturday and Sunday
      previous_day -= timedelta(days=1)
      start_date = (datetime.strptime(start_date, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
    previous_day_str = previous_day.strftime('%Y-%m-%d')
    end_date = previous_day_str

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
              final_df = close_df.stack(future_stack=True).dropna().to_frame(name='c')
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
    df["asset_ret"] = np.log(df["asset"]).diff()
    df["benchmark_ret"] = np.log(df["benchmark"]).diff()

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
    prev_price = df.loc[first_valid_index, "asset"]

    prior_dates = df.loc[:first_valid_index].index[::-1]

    for date in prior_dates[1:]:
        if pd.isna(backfilled.loc[date]):
            if not pd.isna(df.loc[date + pd.Timedelta(days=0), "benchmark_ret"]):
                predicted_ret = alpha + beta * df.loc[date + pd.Timedelta(days=0), "benchmark_ret"]
                prev_price = prev_price / np.exp(predicted_ret)
                backfilled.loc[date] = prev_price
        else:
            prev_price = backfilled.loc[date]

    return backfilled.reindex(benchmark_series.index)