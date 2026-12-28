from typing import Annotated, NotRequired, TypedDict

from langgraph.graph import add_messages
from pydantic import BaseModel, ConfigDict, Field

from classes import FredIndicatorWithData, PortfolioConstraint, PortfolioReport, FredSeriesStatSummary
from portfolio_backtester import PortfolioBacktester


class AllocatorGraphState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    messages: Annotated[list, add_messages] = Field(default_factory=list)
    backtester: PortfolioBacktester | None = None
    portfolio_reports_history: list[PortfolioReport] = Field(default_factory=list)
    latest_portfolio_constraints: list[PortfolioConstraint] = Field(default_factory=list)
    latest_portfolio_report: PortfolioReport | None = None


class OrchestratorGraphState(TypedDict):
    messages: Annotated[list, add_messages]
    fred_series_data: dict[str, FredIndicatorWithData]
    fred_series_stat_summary: dict[str, list[FredSeriesStatSummary]]
    portfolio_constraints: NotRequired[list[PortfolioConstraint]]
    macro_report: str
    portfolio_iteration_count: NotRequired[int]
    allocator_graph_state: AllocatorGraphState
