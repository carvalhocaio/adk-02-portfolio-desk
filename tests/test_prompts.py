from decimal import Decimal
from types import MappingProxyType, SimpleNamespace
from typing import Any, cast

from google.adk.agents.readonly_context import ReadonlyContext

from adk_02_portfolio_desk.domain import Portfolio, Side, Trade
from adk_02_portfolio_desk.prompts import desk_status
from adk_02_portfolio_desk.state import save_portfolio, save_scenario


def context(state: dict[str, Any]) -> ReadonlyContext:
    return cast(ReadonlyContext, SimpleNamespace(state=MappingProxyType(state)))


def test_status_of_an_empty_desk() -> None:
    assert desk_status(context({})) == (
        "Desk status: The user holds no positions yet. "
        "No what-if scenario is active in this conversation."
    )


def test_status_counts_positions_and_simulated_trades() -> None:
    state: dict[str, Any] = {}
    save_portfolio(
        state,
        Portfolio()
        .apply(Trade("PETR4", Side.BUY, 100, Decimal("38.20")))
        .apply(Trade("VALE3", Side.BUY, 10, Decimal("60.15"))),
    )
    save_scenario(state, (Trade("PETR4", Side.SELL, 50, Decimal("41.00")),))

    assert desk_status(context(state)) == (
        "Desk status: The user holds 2 position(s). "
        "A what-if scenario with 1 simulated trade(s) is active in this conversation."
    )
