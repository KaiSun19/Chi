from datetime import datetime
from typing import Any

import cvxpy as cp
import numpy as np
import pandas as pd

from classes import AnnualBacktestResult, BacktestResult, PortfolioConstraint
from constants import BACKTEST_ETFS as ETFS
from utils import get_cvar, get_max_drawdown, get_sharpe_ratio


def get_annual_backtest_reports(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.DataFrame | pd.Series,
) -> list[AnnualBacktestResult]:
    if isinstance(benchmark_returns, pd.DataFrame):
        if benchmark_returns.shape[1] != 1:
            raise ValueError("Benchmark returns must have exactly one column")
        benchmark_returns = benchmark_returns.iloc[:, 0]
    if not isinstance(portfolio_returns.index, pd.DatetimeIndex) or not isinstance(
        benchmark_returns.index, pd.DatetimeIndex
    ):
        raise ValueError("Portfolio and benchmark returns must have datetime indexes")

    years = portfolio_returns.index.year.unique()
    annual_results: list[AnnualBacktestResult] = []
    for year in years:
        portfolio_year_returns = portfolio_returns[portfolio_returns.index.year == year]
        benchmark_year_returns = benchmark_returns[benchmark_returns.index.year == year]
        if benchmark_year_returns.empty:
            raise ValueError(f"No benchmark returns available for {year}")

        annual_results.append(
            AnnualBacktestResult(
                year=int(year),
                portfolio_cum_return=float((portfolio_year_returns.cumsum().apply(np.exp)).iloc[-1]),
                benchmark_cum_return=float((benchmark_year_returns.cumsum().apply(np.exp)).iloc[-1]),
                portfolio_sharpe_ratio=float(get_sharpe_ratio(portfolio_year_returns)),
                benchmark_sharpe_ratio=float(get_sharpe_ratio(benchmark_year_returns)),
                portfolio_max_drawdown=float(get_max_drawdown(portfolio_year_returns)),
                benchmark_max_drawdown=float(get_max_drawdown(benchmark_year_returns)),
                portfolio_cvar_95=float(get_cvar(portfolio_year_returns)),
                benchmark_cvar_95=float(get_cvar(benchmark_year_returns))
            )
        )
    return annual_results


class PortfolioBacktester:
    def __init__(
        self,
        portfolio_returns_df: pd.DataFrame,
        benchmark_returns_df: pd.DataFrame | pd.Series,
        constraints: list[PortfolioConstraint],
        asset_universe: list[str],
    ):
        """
        Constructor method to instantiate properties.
        """
        self.portfolio_returns = portfolio_returns_df
        self.constraints = constraints
        self.parsed_constraints: list[Any] = []
        self.benchmark_returns = benchmark_returns_df
        self.updated_at = datetime.now().isoformat()
        self.objective: cp.Maximize | None = None
        self.portfolio_row_count = None
        self.portfolio_asset_count = None
        self.portfolio_weights: cp.Expression | None = None
        self.portfolio_weights_as_integers: cp.Variable | None = None
        self.asset_universe = asset_universe
        self.backtest_results: list[BacktestResult] = []

    def build_portfolio_min_increment(self) -> None:
      R = np.asarray(self.portfolio_returns.values)
      _, N = R.shape
      k = cp.Variable(N, integer=True)
      w = 0.002 * k

      self.portfolio_weights = w
      self.portfolio_weights_as_integers = k

    def build_backtest_objective(self) -> None:

      sharpe_like = self.portfolio_returns.mean() / self.portfolio_returns.std()
      R = np.asarray(self.portfolio_returns.values)
      T, N = R.shape

      self.portfolio_row_count = T
      self.portfolio_asset_count = N

      mu = (
          0.7 * sharpe_like
          + 0.3 * sharpe_like.mean()
      ).values
      mu = np.asarray(mu, dtype=float)

      if self.portfolio_weights is None:
          raise RuntimeError("Portfolio weights must be built before the objective")
      self.objective = cp.Maximize(mu @ self.portfolio_weights)

    def build_constraints(self) -> None:

      if self.objective is None:
        print('Objective needs to be set before constraints can be built.')
        return
      if self.portfolio_weights is None or self.portfolio_weights_as_integers is None:
        raise RuntimeError("Portfolio weights must be built before constraints can be built")

      #Choosing the worst 5% daily returns of portfolio backtest
      alpha = 0.95

      parsed_constraints: list[Any] = [
        cp.sum(self.portfolio_weights_as_integers) == 500,
        self.portfolio_weights >= 0,
        self.portfolio_weights <= 1,
      ]

      category_weight_constraints = [
        c for c in self.constraints
        if c.get('constraint') == 'category_weight' and 'etfs' in c['applied_to']
      ]

      applicable_constraints = [c for c in self.constraints if 'etfs' in c['applied_to']]
      asset_weight_constraints = [c for c in applicable_constraints if c.get('constraint') == 'asset_weight']

      for constraint in asset_weight_constraints:
        value = constraint.get('value')
        if not isinstance(value, (int, float)) or isinstance(value, bool):
          raise ValueError("asset_weight constraints require a numeric percentage")
        if constraint.get('operator') == '<=':
          parsed_constraints.append(self.portfolio_weights <= value / 100)
        elif constraint.get('operator') == '>=':
          parsed_constraints.append(self.portfolio_weights >= value / 100)

      category_by_ticker = {
        asset['ticker']: asset['category']
        for asset in ETFS
      }
      supported_categories = set(category_by_ticker.values())

      for constraint in category_weight_constraints:
        category = constraint.get('category')
        value = constraint.get('value')
        if not isinstance(category, str) or not category.strip():
          raise ValueError("category_weight constraints require a non-empty category")
        matched_category = next(
          (
            supported_category
            for supported_category in supported_categories
            if supported_category.casefold() == category.strip().casefold()
          ),
          None,
        )
        if matched_category is None:
          allowed_categories = ", ".join(sorted(supported_categories))
          raise ValueError(
            f"category_weight category must be one of: {allowed_categories}"
          )
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
          raise ValueError("category_weight constraints require a numeric fraction between 0 and 1")

        category_mask = np.array([
          category_by_ticker.get(str(ticker), '').casefold() == matched_category.casefold()
          for ticker in self.portfolio_returns.columns
        ])
        if not category_mask.any():
          raise ValueError(f"No portfolio assets found for category {category!r}")

        category_weight = cp.sum(self.portfolio_weights[category_mask])
        if constraint.get('operator') == '<=':
          parsed_constraints.append(category_weight <= value)
        elif constraint.get('operator') == '>=':
          parsed_constraints.append(category_weight >= value)
        elif constraint.get('operator') == '==':
          parsed_constraints.append(category_weight == value)
        else:
          raise ValueError("category_weight requires the <=, >=, or == operator")

      for constraint_type in ('cvar', 'cvar_down'):
        cvar_constraints = [c for c in applicable_constraints if c['constraint'] == constraint_type]
        if not cvar_constraints:
          continue

        returns = self.portfolio_returns
        if constraint_type == 'cvar_down':
          benchmark = self.benchmark_returns.iloc[:, 0] if isinstance(self.benchmark_returns, pd.DataFrame) else self.benchmark_returns
          benchmark = benchmark.reindex(returns.index)
          if benchmark.isna().any():
            raise ValueError('Benchmark returns must cover all portfolio return dates')
          returns = returns.loc[benchmark < 0]
        if returns.empty:
          raise ValueError(f'No return observations available for {constraint_type}')

        var = cp.Variable()
        z = cp.Variable(len(returns), nonneg=True)
        cvar = var + cp.sum(z) / ((1 - alpha) * len(returns))
        returns_array = np.asarray(returns.values, dtype=float)
        parsed_constraints.append(z >= -returns_array @ self.portfolio_weights - var)
        for constraint in cvar_constraints:
          if constraint['operator'] != '<=' or not isinstance(constraint['value'], (int, float)) or isinstance(constraint['value'], bool):
            raise ValueError(f'{constraint_type} requires a numeric percentage and the <= operator')
          parsed_constraints.append(cvar <= constraint['value'] / 100)

      beta_constraints = [ c for c in applicable_constraints if c.get('constraint') == 'beta']

      if beta_constraints:
        benchmark = (
          np.asarray(self.benchmark_returns.iloc[:, 0], dtype=float)
          if isinstance(self.benchmark_returns, pd.DataFrame)
          else np.asarray(self.benchmark_returns, dtype=float)
        )
        if benchmark.size == 0:
          raise ValueError("Benchmark returns must not be empty")
        benchmark_variance = float(np.var(benchmark))
        if benchmark_variance == 0:
          raise ValueError("Benchmark returns must have non-zero variance")

        betas = []

        for col in self.portfolio_returns.columns:
            r = np.asarray(self.portfolio_returns[col], dtype=float)
            beta = np.cov(r, benchmark)[0, 1] / benchmark_variance
            betas.append(beta)

        beta_vector = np.array(betas)

        for constraint in beta_constraints:
          value = constraint.get('value')
          if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError("beta constraints require a numeric value")
          if constraint.get('operator') == '<=':
            parsed_constraints.append(beta_vector @ self.portfolio_weights <= value)
          elif constraint.get('operator') == '>=':
            parsed_constraints.append(beta_vector @ self.portfolio_weights >= value)

      self.parsed_constraints = parsed_constraints

    def _update_timestamp(self) -> None:
        """
        Helper method to update the internal state change timestamp.
        """
        self.updated_at = datetime.now().isoformat()

    def get_latest_backtest_result(self) -> BacktestResult:
        """
        Helper method to return the latest backtest result.
        """
        return sorted(self.backtest_results, key=lambda x: x['backtest_time'])[-1]

    def create_backtest_results(self, weights: pd.Series) -> BacktestResult:
      """
      Helper method to create a new backtest result.
      """
      if self.benchmark_returns.empty or self.portfolio_returns.empty:
          raise ValueError("Portfolio and benchmark returns must not be empty")

      category_weights = {}

      portfolio_returns_series = pd.Series(0.0, index=self.portfolio_returns.index)
      for ticker, weight in weights.items():
          if ticker in self.portfolio_returns.columns:
              portfolio_returns_series += self.portfolio_returns[ticker] * weight

              # populating category_weights
              category = next((etf['category'] for etf in ETFS if etf.get('ticker') == ticker), None)
              if category:
                  category_weights[category] = category_weights.get(category, 0.0) + weight

      portfolio_cum_return = (portfolio_returns_series.cumsum().apply(np.exp))
      benchmark_cum_return = (self.benchmark_returns.iloc[:, 0].cumsum().apply(np.exp) if isinstance(self.benchmark_returns, pd.DataFrame) else self.benchmark_returns.cumsum().apply(np.exp))

      portfolio_sharpe = get_sharpe_ratio(portfolio_returns_series)
      benchmark_sharpe = get_sharpe_ratio(self.benchmark_returns)

      portfolio_max_drawdown = get_max_drawdown(portfolio_returns_series)
      benchmark_max_drawdown = get_max_drawdown(self.benchmark_returns)

      portfolio_cvar = get_cvar(portfolio_returns_series)
      benchmark_cvar = get_cvar(self.benchmark_returns)

      metrics = (portfolio_sharpe, benchmark_sharpe, portfolio_max_drawdown,
                 benchmark_max_drawdown, portfolio_cvar, benchmark_cvar)
      
      if not all(np.isfinite(metric) for metric in metrics):
          raise ValueError("Backtest metrics could not be calculated from the supplied returns")

      return BacktestResult(
          backtest_time=datetime.fromisoformat(self.updated_at),
          portfolio_weights=pd.DataFrame(weights, columns=['weight']),
          benchmark_cum_return=float(benchmark_cum_return.iloc[-1]),
          portfolio_cum_return=float(portfolio_cum_return.iloc[-1]),
          benchmark_sharpe_ratio=float(benchmark_sharpe),
          portfolio_sharpe_ratio=float(portfolio_sharpe),
          portfolio_max_drawdown=float(portfolio_max_drawdown),
          benchmark_max_drawdown=float(benchmark_max_drawdown),
          portfolio_cvar_95=float(portfolio_cvar),
          benchmark_cvar_95=float(benchmark_cvar),
          portfolio_category_allocation=category_weights,
          rolling_annual_results=get_annual_backtest_reports(portfolio_returns_series, self.benchmark_returns)
      )

    def backtest(self) -> None:
      """
      Perform a backtest given current constraints and update backtest_results
      """
      if self.objective is None:
        raise RuntimeError("Backtest objective has not been set")
      if self.portfolio_weights is None:
        raise RuntimeError("Portfolio weights have not been built")

      problem = cp.Problem(self.objective, self.parsed_constraints)
      problem.solve(verbose=False)

      if problem.status != cp.OPTIMAL or self.portfolio_weights.value is None:
        raise RuntimeError(f"Backtest optimization failed: {problem.status}")
      
      weight_values = np.asarray(self.portfolio_weights.value, dtype=float).reshape(-1)
      weights = pd.Series(weight_values, index=self.portfolio_returns.columns)

      self._update_timestamp()
      self.backtest_results.append(self.create_backtest_results(weights))
