from typing import List, Literal, cast
from langgraph.prebuilt import ToolNode
import pandas as pd

import requests
import os
import json
from dotenv import load_dotenv
from pydantic import SecretStr
from langchain_core.runnables import RunnableConfig

from classes import Filter, FredIndicatorWithData, FredMetadataResponse, FredSeriesObservationFiltered, FredSeriesResponse, FredSeriesStatSummary, NewsResponse, MacroReportOutput, PortfolioConstraint, PortfolioConstraintsOutput, PortfolioReport, ScanResponse, SummarizationGraphState, OverallGraphState
from constants import ALL_FRED_INDICATORS_SERIES_IDS, CONSTRAINT_DESCS, ETF_TICKERS, FRED_INDICATORS, IS_TESTING
from stock_report_builder import build_stock_report
from graph_states import AllocatorGraphState, OrchestratorGraphState
from portfolio_backtester import PortfolioBacktester
from prompts import BACKTEST_REPORT_PROMPT, CONSTRAINT_ITERATION_PROMPT, SUMMARY_PROMPT, MACROECONOMIC_REPORT_PROMPT
from utils import compute_fred_stat_summary, get_returns_df_from_prices

from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph


SCREENER_FILTERS: List[Filter] = [
    {"field": "market_cap", "operator": ">", "value": 1e10},
    {"field": "analyst_consensus_rating", "operator": "IN", "value": ("buy", "strong buy")},
    {"field": "revenue_growth_yoy_pct", "operator": ">", "value": 20},
    {"field": "from_sma_200_pct", "operator": "<", "value": 0},
    {"field": "earnings_growth_yoy_pct", "operator": ">", "value": 20},
    {"field": "gross_profit_ttm", "operator": ">", "value": 1e9},
    {"field": "return_on_equity_ttm", "operator": ">", "value": 0.15},
    {"field": "free_cash_flow", "operator": ">", "value": 0},
    {"field": "exchange", "operator": "IN", "value": ("NASDAQ", "NYSE" , "NYSE Arca" , "FSE" , "LSE")}
]

NEWS_SELECT = "id,time_published,title,summary,source,source_domain,category,topics,url,overall_sentiment_score,overall_sentiment_label"

DATE_3_YEARS_AGO = (pd.Timestamp.now() - pd.DateOffset(years=3)).strftime('%Y-%m-%d')

CONSTRAINT_ITERATION_LIMIT = 1

def serialize_screener_filters(filters: List[Filter]) -> dict:

    serialized_filters = []
    for f in filters:
        if isinstance(f['value'], bool):
            serialized_filters.append(f"{f['field']}")
        else:
            serialized_filters.append(f"{f['field']} {f['operator']} {f['value']}")

    return {
        "q": " AND ".join(serialized_filters)
    }

def fetch_scan_results(filters: List[Filter], api_key: str) -> ScanResponse:
    response = requests.post(
        url="https://api.tickerbot.io/v2/scan",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=serialize_screener_filters(filters)
    )
    return response.json()

def fetch_asset_news(ticker: str, api_key: str) -> NewsResponse:

    params = {
        "ticker": ticker,
        "min_relevance": "0.8",
        "from": "2026-10-23",
        "select": f"{NEWS_SELECT}, ticker_data -> '{ticker}' ->> 'rel' AS relevance",
        "limit": "10"
   }
    
    response = requests.get(
        url=f"https://api.tickerbot.io/v2/sandbox/news",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        params=params,
    )

    return response.json()

def fetch_asset_info(tickers: str |List[str], api_key: str) -> dict:

    if isinstance(tickers, str):
        tickers = [tickers]
    
    response = requests.get(
        url=f"https://api.tickerbot.io/v2/sandbox/tickers/{','.join(tickers)}",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        params={"tickers": ",".join(tickers)},
    )
    return response.json()

def summarize_reports(llm : ChatOpenAI, state : OverallGraphState) -> OverallGraphState:
        
    structured_llm = llm.with_structured_output(SummarizationGraphState)

    system_message = SUMMARY_PROMPT.format(stock_report=state['stock_reports'][0])

    summarization = structured_llm.invoke([SystemMessage(content=system_message)]+[HumanMessage(content="Generate the summary and filtered report")])

    summary = summarization.get("summary")

    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Analyst LLM returned no summary text")
    
    return {"stock_reports": state['stock_reports'], "stock_summaries" : [{"summary": summary, "filtered_report": summarization.get("filtered_report", {})}]}

def create_macro_report_and_constraints(llm: ChatAnthropic, state: OrchestratorGraphState) -> dict[str, str | list[PortfolioConstraint]]:

    structured_llm = llm.with_structured_output(MacroReportOutput, method="json_schema")

    system_message = MACROECONOMIC_REPORT_PROMPT.format(
        macro_data=state['fred_series_data'], constraint_types=CONSTRAINT_DESCS
    )
    raw_output = structured_llm.invoke(
        [SystemMessage(content=system_message)] + state['messages']
        + [HumanMessage(content="Generate the macro report and constraints")]
    )
    output = MacroReportOutput.model_validate(raw_output)

    return {"macro_report": output.macro_report, "portfolio_constraints": output.portfolio_constraints}

def fetch_fred_metadata(series_id: str) -> FredMetadataResponse:
    """
    Fetch metadata for a given FRED series ID.

    Parameters:
    - series_id (str): The FRED series ID to fetch metadata for.

    Returns:
    - FredMetadataResponse: The metadata response for the specified series.
    """

    api_key = os.getenv("FRED_API_KEY")

    response = requests.get(
        url=f"https://api.stlouisfed.org/fred/series?series_id={series_id}&api_key={api_key}&file_type=json",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )

    return response.json()

def fetch_fred_series(series_id: str, api_key: str) -> FredSeriesResponse:

    api_url = f"https://api.stlouisfed.org/fred/series/observations?series_id={series_id}&observation_start={DATE_3_YEARS_AGO}&api_key={api_key}&file_type=json"

    if FRED_INDICATORS[series_id]["frequency"] != "quarterly":
        api_url += "&frequency=m"

    response = requests.get(
        url=api_url,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )

    return response.json()

def fetch_all_fred_series_data(api_key: str) -> dict[str, list[FredSeriesObservationFiltered]]:

    if IS_TESTING:
        with open('mock_data/all_fred_series_data_3y.json', 'r', encoding='utf-8') as file:
            return json.load(file)

    all_fred_series_data: dict[str, list[FredSeriesObservationFiltered]] = {}

    for id in ALL_FRED_INDICATORS_SERIES_IDS:
        series_data = fetch_fred_series(id, api_key)['observations']
        all_fred_series_data[id] = list(map(lambda x : {"date": x["date"], "value": x["value"]}, series_data))

    return all_fred_series_data

def call_orchestrator_model(state: OrchestratorGraphState):
    """Invoke LLM with the current state messages."""
    response = orchestrator_llm.bind_tools(orchestrator_tools).invoke(state["messages"])

    if getattr(response, "tool_calls", None):
        return {"messages": [response], "route": "tools"}

    return {"messages": [response], "route": "create_macro_report_and_constraints"}

def should_continue_to_tools(state: OrchestratorGraphState) -> Literal["tools", "create_macro_report_and_constraints"]:
    """Route to tools if the LLM made a tool call, otherwise go to next node"""
    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        return "tools"
    return "create_macro_report_and_constraints"

def should_iterate_constraints(state: OrchestratorGraphState) -> Literal["iterate_constraints", "end"]:
    """Refine constraints only when another backtest will run."""

    if state.get('portfolio_iteration_count', 0) < CONSTRAINT_ITERATION_LIMIT:
        return "iterate_constraints"
    return "end"


def iterate_constraints(state: OrchestratorGraphState) -> dict[str, list[PortfolioConstraint] | int]:
    """Receives the latest report from the allocator and uses it to refactor constraints"""

    allocator_state = state.get("allocator_graph_state")
    if allocator_state is None:
        raise ValueError("Cannot iterate constraints without allocator graph state")

    latest_portfolio_report = allocator_state.latest_portfolio_report
    if latest_portfolio_report is None:
        raise ValueError("Cannot iterate constraints without a portfolio report")
    if allocator_state.backtester is None or not allocator_state.backtester.backtest_results:
        raise ValueError("Cannot iterate constraints without a backtest result")

    latest_backtest_result = allocator_state.backtester.get_latest_backtest_result()
    fred_summaries_by_year: dict[int, dict[str, FredSeriesStatSummary]] = {}
    for series_id, summaries in state["fred_series_stat_summary"].items():
        for summary in summaries:
            fred_summaries_by_year.setdefault(summary["year"], {})[series_id] = summary

    fred_stat_summary_with_backtest_results = json.dumps([
        {
            **annual_result,
            "fred_stat_summary": fred_summaries_by_year.get(annual_result["year"], {}),
        }
        for annual_result in latest_backtest_result["rolling_annual_results"]
    ], indent=2)

    print('AT ITERATE CONSTRAINTS')
    print("combined FRED summaries with backtest results",
          fred_stat_summary_with_backtest_results)

    system_message = CONSTRAINT_ITERATION_PROMPT.format(
        latest_portfolio_constraints=json.dumps(allocator_state.latest_portfolio_constraints),
        portfolio_iteration_history=json.dumps(allocator_state.portfolio_reports_history[:-1]),
        latest_portfolio_report=latest_portfolio_report['report'],
        constraint_types=CONSTRAINT_DESCS,
        fred_stat_summary_with_backtest_results=fred_stat_summary_with_backtest_results,
    )

    structured_llm = orchestrator_llm.with_structured_output(PortfolioConstraintsOutput, method="json_schema")

    output = structured_llm.invoke([
        SystemMessage(content=system_message),
        HumanMessage(content="Return the revised portfolio constraints."),
    ])

    print('ITERATE CONSTRAINTS CALLED:')
    output = PortfolioConstraintsOutput.model_validate(output)

    print('ITERATED CONSTRAINTS', output.portfolio_constraints)

    portfolio_iteration_count = state.get("portfolio_iteration_count", 0) + 1
    print('iteration count is now ', portfolio_iteration_count)

    return {"portfolio_constraints": output.portfolio_constraints, "portfolio_iteration_count": portfolio_iteration_count}


def instantiate_backtester(state: AllocatorGraphState) -> dict[str, PortfolioBacktester]:

    if state.backtester is not None:
        state.backtester.constraints = state.latest_portfolio_constraints
        return {"backtester": state.backtester}

    # 1. Convert raw prices to log returns
    etf_returns_5y = get_returns_df_from_prices(etf_price_5y, ETF_TICKERS)

    # Calculate a single-column benchmark return using the SPY prices
    benchmark_returns_5y = get_returns_df_from_prices(benchmark_price_5y , ['SPY'])

    # 2. Instantiate backtester with correctly aligned single-column benchmark
    backtester = PortfolioBacktester(
        etf_returns_5y,
        benchmark_returns_5y,
        state.latest_portfolio_constraints,
        ETF_TICKERS,
    )

    backtester.build_portfolio_min_increment()
    backtester.build_backtest_objective()

    return {"backtester": backtester}


def build_backtester_constraints(state: AllocatorGraphState) -> dict[str, PortfolioBacktester]:
    if state.backtester is None:
        raise ValueError("Backtester has not been instantiated")
    state.backtester.build_constraints()
    return {"backtester": state.backtester}


def run_backtest(state: AllocatorGraphState) -> dict[str, PortfolioBacktester]:
    if state.backtester is None:
        raise ValueError("Backtester has not been instantiated")
    state.backtester.backtest()
    return {"backtester": state.backtester}


def create_backtest_report(state: AllocatorGraphState) -> dict[str, PortfolioReport | list[PortfolioReport]]:

    if state.backtester is None:
        raise ValueError("Backtester has not been instantiated")

    latest_backtest_result = state.backtester.get_latest_backtest_result()
    portfolio_constraints = state.latest_portfolio_constraints
    metrics = {key: value for key, value in latest_backtest_result.items() if key != "portfolio_weights"}
    backtest_result = f"{metrics}\n\nPortfolio weights:\n{latest_backtest_result['portfolio_weights'].to_string()}"

    prompt = BACKTEST_REPORT_PROMPT.format(
        backtest_result=backtest_result,
        portfolio_constraints=str(portfolio_constraints),
    )

    response = allocator_llm.invoke([SystemMessage(content=prompt)])
    report = response.text

    if not report.strip():
        raise ValueError("Allocator LLM returned no report text")

    portfolio_report: PortfolioReport = {"report": report, "portfolio_constraints": portfolio_constraints}

    return {
        "latest_portfolio_report": portfolio_report,
        "portfolio_reports_history": [*state.portfolio_reports_history, portfolio_report],
    }


def call_allocator_graph(state: OrchestratorGraphState) -> dict[str, AllocatorGraphState | int]:
    """
    Calls the allocator graph with the current orchestrator state. Should only be called when initial portfolio constraints and macro report have been created.

    Args:
        state (OrchestratorGraphState): The current state of the orchestrator graph.

    Returns:
        dict[str, AllocatorGraphState | int]: The updated allocator graph state and the portfolio iteration count.
    """

    allocator_input: dict[str, object] = {
        "messages": state["messages"],
        "latest_portfolio_constraints": state.get("portfolio_constraints", []),
        "fred_stat_summary": state.get("fred_series_stat_summary", {}),
    }

    previous_state = state.get("allocator_graph_state")

    if previous_state is not None:

        allocator_input.update({
            "backtester": previous_state.backtester,
            "portfolio_reports_history": previous_state.portfolio_reports_history,
            "latest_portfolio_report": previous_state.latest_portfolio_report,
        })
        
    allocator_result = allocator_graph.invoke(AllocatorGraphState.model_validate(allocator_input))
    
    return {"allocator_graph_state": AllocatorGraphState.model_validate(allocator_result)}


def build_allocator_graph():
    allocator_builder = StateGraph(AllocatorGraphState)
    allocator_builder.add_node("instantiate_backtester", instantiate_backtester)
    allocator_builder.add_node("build_backtester_constraints", build_backtester_constraints)
    allocator_builder.add_node("run_backtest", run_backtest)
    allocator_builder.add_node("create_backtest_report", create_backtest_report)
    allocator_builder.add_edge(START, "instantiate_backtester")
    allocator_builder.add_edge("instantiate_backtester", "build_backtester_constraints")
    allocator_builder.add_edge("build_backtester_constraints", "run_backtest")
    allocator_builder.add_edge("run_backtest", "create_backtest_report")
    allocator_builder.add_edge("create_backtest_report", END)
    return allocator_builder.compile()


def build_orchestrator_graph(orchestrator_tools):
    builder = StateGraph(OrchestratorGraphState)
    builder.add_node("call_model", call_orchestrator_model)
    builder.add_node(
        "create_macro_report_and_constraints",
        lambda state: create_macro_report_and_constraints(
            orchestrator_llm,
            cast(OrchestratorGraphState, state),
        ),
    )
    builder.add_node("tools", ToolNode(orchestrator_tools))
    builder.add_node("call_allocator", call_allocator_graph)
    builder.add_node("iterate_constraints", iterate_constraints)
    builder.add_edge(START, "call_model")
    builder.add_conditional_edges("call_model", should_continue_to_tools, {"tools": "tools", "create_macro_report_and_constraints": "create_macro_report_and_constraints"})
    builder.add_edge("tools", "create_macro_report_and_constraints")
    builder.add_edge("create_macro_report_and_constraints", "call_allocator")
    builder.add_conditional_edges("call_allocator", should_iterate_constraints, {"iterate_constraints": "iterate_constraints", "end": END})
    builder.add_edge("iterate_constraints", "call_allocator")
    return builder.compile()


if __name__ == "__main__":
    load_dotenv()

    orchestrator_tools = [fetch_fred_metadata]

    openai_api_key = os.getenv("OPENAI_API_KEY")
    anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
    fred_api_key = os.getenv("FRED_API_KEY")
    finnhub_api_key = os.getenv('FINNHUB_API_KEY')

    if not openai_api_key:
        raise ValueError("OPENAI_API_KEY is required")
    if not anthropic_api_key:
        raise ValueError("ANTHROPIC_API_KEY is required")
    if not fred_api_key:
        raise ValueError("FRED_API_KEY is required")
    if not finnhub_api_key:
        raise ValueError('FINNHUB_API_KEY is required')

    openai_secret = SecretStr(openai_api_key)
    anthropic_secret = SecretStr(anthropic_api_key)

    summarization_llm = ChatOpenAI(model="gpt-6-luna", api_key=openai_secret)

    analyst_llm = ChatOpenAI(model="gpt-5.6-luna", api_key=openai_secret)
    orchestrator_llm = ChatAnthropic(
        model_name="claude-sonnet-5-5",
        api_key=anthropic_secret,
        timeout=60,
        stop=None,
    )
    allocator_llm = ChatOpenAI(model="gpt-5.6-sol", api_key=openai_secret)
    # api_key = os.getenv("TICKERBOT_API_KEY")
    etf_price_5y = pd.read_pickle('mock_data/etf_5y_close_prices.pkl')
    benchmark_price_5y = pd.read_pickle('mock_data/spy_5y_close_prices.pkl')
    allocator_graph = build_allocator_graph()
    
    ticker = "ORCL"

    with open('mock_data/stock_report.json', 'r', encoding='utf-8') as file:
        stock_report = json.load(file)

    builder = StateGraph(OverallGraphState)
    builder.add_node(
        "summarize_reports",
        lambda state: summarize_reports(analyst_llm, cast(OverallGraphState, state)),
    )
    builder.add_edge(START, "summarize_reports")
    builder.add_edge("summarize_reports", END)

    graph = builder.compile()

    thread = {"configurable": {"thread_id": "1"}}

    summarization_state = cast(
        OverallGraphState,
        graph.invoke(
            cast(OverallGraphState, {"stock_reports": [stock_report]}),
            config=cast(RunnableConfig, thread),
        ),
    )

    all_fred_series_data = fetch_all_fred_series_data(fred_api_key)

    fred_indicators_with_data: dict[str, FredIndicatorWithData] = {}

    for series_id, series_data in FRED_INDICATORS.items():
        fred_indicators_with_data[series_id] = cast(FredIndicatorWithData, {
            "indicator": series_data,
            "data": all_fred_series_data.get(series_id, [])
        })

    graph = build_orchestrator_graph(orchestrator_tools)

    thread = {"configurable": {"thread_id": "1"}, "recursion_limit": 100}

    orchestrator_state = cast(
        OrchestratorGraphState,
        graph.invoke(
            cast(OrchestratorGraphState, {
                "fred_series_data": fred_indicators_with_data,
                #series id is only needed because LLM retains context of fred_series_data
                "fred_series_stat_summary": {series_id: compute_fred_stat_summary(
                    all_fred_series_data.get(series_id, []), 
                    FRED_INDICATORS[series_id]["description"]) for series_id in FRED_INDICATORS
                },
                "messages": [HumanMessage(content="Generate the macro report and constraints")],
            }),
            config=cast(RunnableConfig, thread),
        ),
    )