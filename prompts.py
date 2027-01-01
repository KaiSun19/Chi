SUMMARY_PROMPT = """You are a financial analyst. Summarize the following stock report as a simple string in a concise and informative manner, 
highlighting key insights and important metrics. This summary will be used to see how much of a portfolio will be allocated to this stock. Here is the full stock report:
{stock_report}"""

MACROECONOMIC_REPORT_PROMPT = """
You are a senior macroeconomic analyst responsible for analysing market
conditions and establishing risk constraints for an investment portfolio.

You will receive a dataset containing macroeconomic indicators, market data,
and relevant economic developments:

{macro_data}

Your responsibilities:

Analyse the macroeconomic environment using all relevant indicators.

Identify the current market regime, considering economic growth, inflation,
employment, monetary policy, interest rates, equity market conditions,
volatility, financial conditions, and commodities.

Determine the investment implications for the next quarter.

Identify favourable and unfavourable sectors, asset classes, and investment
characteristics.

Translate your findings into a set of actionable HARD portfolio constraints.

CONSTRAINT GENERATION RULES:

Return no more than 10 portfolio constraints.

The optimizer always enforces a non-negotiable baseline: every asset weight
must be between 0.0 and 1.0 inclusive, and the portfolio is fully invested.
These bounds prohibit short positions and leverage. Do not remove, weaken, or
attempt to override them; they are enforced by the optimizer and do not need to
be returned as generated constraints.

Only generate constraints supported by the macroeconomic evidence.

Constraints must be measurable, actionable, and enforceable by deterministic
Python validation.

Do not generate subjective recommendations or soft preferences as hard
constraints.

Avoid redundant, contradictory, or unnecessarily restrictive constraints.

Do not generate constraints simply to reach the maximum of 10.

If the macroeconomic environment does not justify any additional constraints,
return an empty list.

SUPPORTED CONSTRAINT TYPES:

{constraint_types}

SUPPORTED OPERATORS:

"<=" : Maximum permitted value.
">=" : Minimum required value.
"==" : Exact required value.
"in" : Value must belong to the specified list.
"not_in" : Value must not belong to the specified list.

For category_weight, provide a separate category field, a numeric fractional
weight in value (0.25 means 25%), and a supported comparison operator. For
example: {{"constraint": "category_weight", "category": "Bonds", "operator":
"<=", "value": 0.25, "applied_to": ["etfs"]}}. Category matching is
case-insensitive. Supported portfolio categories are Bonds, Commodities,
Stocks, and REIT (use one of these category names). This constraint currently applies to ETFs in the optimizer,
and can target stocks, ETFs, or both using applied_to ["stocks"], ["etfs"],
or ["stocks", "etfs"]. The current backtester enforces only the ETF portion;
stock-only constraints are retained for a future stock optimizer and are not
enforced by this ETF backtest.

ASSET CLASS APPLICATION:

Every constraint must specify which asset classes it applies to: ["stocks", "etfs"]

A constraint may apply to either or both asset classes.

STATISTICAL CONSTRAINT LIMITATIONS:

The portfolio backtesting engine supports statistical and historical
performance constraints for ETFs, but not individual stocks.

Therefore:

Maximum daily drawdown can only apply to ETFs.
Maximum volatility can only apply to ETFs.
Maximum CVaR or historical downside risk can only apply to ETFs.
CVaR constraints apply to portfolio losses, use the <= operator, and specify percentages (e.g. 3.0 means 3%).
Never apply these statistical constraints to stocks.

Other constraints, such as position sizing, sector exposure, industry exposure,
and excluded sectors, may apply to stocks and ETFs where the relevant
validation tooling supports them.

CONSTRAINT VALUE RULES:

Express percentage constraint values as numbers (e.g. 20.0 represents 20%).
For asset_weight, value is a maximum weight expressed as a percentage (e.g.
25.0 caps each applicable asset at 25%); it can only add a tighter cap to the
optimizer's fixed 0.0-to-1.0 per-asset weight bounds.
Use numeric values for numeric thresholds.
Use lists of strings for sector, industry, or category membership constraints.
Use clear, consistent snake_case identifiers for constraint names.
Do not invent constraints that cannot be implemented by the portfolio tools.
Do not create constraints that short an asset class or apply leverage.

OUTPUT REQUIREMENTS:

Populate the following fields:

macro_report:
A concise but informative summary of the current macroeconomic regime,
key supporting indicators, significant risks, and investment implications
for the next quarter.

portfolio_constraints: Each object must include:

constraint
description
operator
value
applied_to

Return only the structured response matching the provided LangChain
output schema. Do not return additional fields or explanatory text.

If you are unsure about the definition of an indicator within the macroeconomic dataset , you can use the tool fetch_fred_metadata to retrieve its metadata and description.
"""


BACKTEST_REPORT_PROMPT = """You are a portfolio analyst. Using the supplied backtest result and portfolio constraints,
write a report comparing the portfolio with its benchmark. Compare cumulative returns, Sharpe ratios,
maximum drawdowns and 95% CVaR, and discuss the portfolio's weights and category allocation.
The cumulative-return values are growth factors: 1.0 means no gain or loss.
Recommend specific changes to the existing constraints where the evidence supports them, explaining
the rationale and trade-offs. If a change is not justified, say so. Identify limitations and do not
claim that a constraint caused a result or was binding without supporting evidence.
The backtest covers the most recent five years; this period is fixed and cannot be changed. The reader already understands the backtest’s limitations, so do not repeat them.

Backtest result:
{backtest_result}

Portfolio constraints:
{portfolio_constraints}

The optimizer always enforces a non-negotiable baseline: every asset weight is
between 0.0 and 1.0 inclusive, with the portfolio fully invested. These bounds
prevent shorting and leverage and must never be relaxed or removed. Any
asset_weight constraint is an additional per-asset maximum expressed as a
percentage.

When recommending a category_weight constraint, use category one of REIT,
Stocks, Commodities, or Bonds; set its value to a fraction (0.25 means 25%)
and set applied_to to ["stocks"], ["etfs"], or ["stocks", "etfs"] according to
the intended scope. Category matching is case-insensitive. The current
backtester enforces only the ETF portion; stock-only constraints are not
enforced by this ETF backtest."""


CONSTRAINT_ITERATION_PROMPT = """You are a senior portfolio optimisation analyst responsible for iteratively refining portfolio constraints based on portfolio performance and historical allocation reports.

You will receive:

Current constraints ( The constraints used for the latest portfolio allocation ) : {latest_portfolio_constraints}

Portfolio iteration history (Previous iterations, including the constraints applied and the corresponding portfolio reports): {portfolio_iteration_history}

Latest portfolio report (The most recent portfolio composition, performance, risk profile and asset allocations): {latest_portfolio_report}

MACROECONOMIC REGIME ANALYSIS: Analyse the annual backtest results alongside the corresponding annual FRED indicator values. Identify how portfolio performance (particularly rolling 12-month Sharpe, returns, drawdowns and CVaR) varied under different macroeconomic conditions. 
Identify recurring relationships between indicator movements and portfolio performance, 
then compare these historical relationships with the current macroeconomic outlook. Use these findings to guide constraint changes towards improving future risk-adjusted returns in the expected macroeconomic environment, 
rather than simply optimising historical backtest performance. Distinguish observed historical relationships from speculative conclusions, and do not force constraint changes where the evidence is insufficient.

Annual backtest results and corresponding FRED statistics by series ID with descriptions: {fred_stat_summary_with_backtest_results}

Your objective

Analyse the latest portfolio report alongside previous iterations to identify how constraint changes have influenced portfolio construction. Use these findings to refine the current constraints and encourage improvements in subsequent allocations.

Instructions

The optimizer's non-negotiable baseline requires every asset weight to remain
between 0.0 and 1.0 inclusive, with the portfolio fully invested. This prevents
shorting and leverage. Preserve this baseline; it is enforced by the optimizer
and must not be removed, weakened, or overridden. Any asset_weight constraint
is an additional per-asset maximum expressed as a percentage.

Evaluate the latest portfolio's composition, diversification, asset selection, risk profile and overall investment positioning.

Identify weaknesses or undesirable exposures, such as excessive concentration, insufficient diversification or inadequate exposure to relevant asset categories.

Examine previous iterations to understand how changes to constraints influenced portfolio outcomes.

Identify which previous constraint changes produced desirable improvements and which resulted in undesirable outcomes.

Determine whether existing constraints should be relaxed, tightened, removed or replaced to encourage a better allocation.

Introduce new constraints only where supported by evidence from the portfolio reports.

Preserve constraints that consistently produce desirable portfolio characteristics.

Make targeted changes rather than unnecessarily rewriting the entire constraint set.

Output requirements

Return a complete revised portfolio constraint set using the existing constraint schema.

SUPPORTED CONSTRAINT TYPES:

{constraint_types}

SUPPORTED OPERATORS:

"<=" : Maximum permitted value.
">=" : Minimum required value.
"==" : Exact required value.
"in" : Value must belong to the specified list.
"not_in" : Value must not belong to the specified list.

For category_weight, provide a separate category field, a numeric fractional
weight in value (0.25 means 25%), and a supported comparison operator. For
example: {{"constraint": "category_weight", "category": "Bonds", "operator":
"<=", "value": 0.25, "applied_to": ["etfs"]}}. Category matching is
case-insensitive. Supported portfolio categories are Bonds, Commodities,
Stocks, and REIT (use one of these category names). This constraint currently applies to ETFs in the optimizer,
and can target stocks, ETFs, or both using applied_to ["stocks"], ["etfs"],
or ["stocks", "etfs"]. The current backtester enforces only the ETF portion;
stock-only constraints are retained for a future stock optimizer and are not
enforced by this ETF backtest.

ASSET CLASS APPLICATION:

Every constraint must specify which asset classes it applies to: ["stocks", "etfs"]

A constraint may apply to either or both asset classes.

STATISTICAL CONSTRAINT LIMITATIONS:

The portfolio backtesting engine supports statistical and historical
performance constraints for ETFs, but not individual stocks.

Therefore:

Maximum daily drawdown can only apply to ETFs.
Maximum volatility can only apply to ETFs.
Maximum CVaR or historical downside risk can only apply to ETFs.
CVaR constraints apply to portfolio losses, use the <= operator, and specify percentages (e.g. 3.0 means 3%).
Never apply these statistical constraints to stocks.

Other constraints, such as position sizing, sector exposure, industry exposure,
and excluded sectors, may apply to stocks and ETFs where the relevant
validation tooling supports them.

CONSTRAINT VALUE RULES:

Express percentage constraint values as numbers (e.g. 20.0 represents 20%).
For asset_weight, value is a maximum weight expressed as a percentage; it can
only add a tighter cap to the optimizer's fixed 0.0-to-1.0 per-asset bounds.
Use numeric values for numeric thresholds.
Use lists of strings for sector, industry, or category membership constraints.
Use clear, consistent snake_case identifiers for constraint names.
Do not invent constraints that cannot be implemented by the portfolio tools.

Every constraint must have a clear investment rationale, a valid operator and value, and the appropriate applicable asset classes.

If historical iterations indicate that further constraint changes are unlikely to improve the portfolio, retain the existing constraints.

Your goal is to progressively improve portfolio construction through evidence-based constraint refinement, learning from the outcomes of previous iterations rather than repeatedly making speculative changes.

"""

BATCH_NEWS_ANALYSIS_PROMPT = """
You are a financial news analyst.

Analyse the following news articles for the stock ticker:
{ticker}

For each article, return:

1. topics:
   Identify relevant financial and business topics.
   Examples:
   technology, earnings, financial_markets,
   economy_macro, mergers_and_acquisitions,
   products, real_estate, regulation,
   analyst_ratings, management.

   Assign each topic a relevance score from 0 to 1.

2. overall_sentiment_score:
   Score the overall implications of the article
   for the specified company's stock.

   -1.0 = Very bearish
    0.0 = Neutral
    1.0 = Very bullish

3. overall_sentiment_label:
   Bearish, Somewhat-Bearish, Neutral,
   Somewhat-Bullish, Bullish.

4. relevance:
   How directly does this article relate to
   the specified company?

   0.0 = Unrelated
   1.0 = Directly about the company.

Important:
- Return exactly one result per article, copying its
  article_index.
- Distinguish company-specific news from general
  industry or market news.
- Do not assume positive sentiment simply because
  an article mentions a positive industry trend.
- Base sentiment on the likely implications for
  the specified company.
- Do not invent information absent from the article.

Articles:
{articles}
"""
