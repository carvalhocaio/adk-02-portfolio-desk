import asyncio
from collections.abc import AsyncGenerator
from decimal import Decimal
from typing import Any, cast

from google.adk.agents import LlmAgent
from google.adk.events import Event
from google.adk.models import LlmRequest, LlmResponse
from google.adk.sessions import BaseSessionService, DatabaseSessionService
from google.adk.sessions.state import State
from google.adk.tools import ToolContext

from adk_02_portfolio_desk.ledger import rebuild_portfolio, user_events
from adk_02_portfolio_desk.models import PortfolioReport
from adk_02_portfolio_desk.state import PORTFOLIO_KEY, SCENARIO_KEY, load_portfolio
from adk_02_portfolio_desk.tools import get_positions, record_trade, simulate_trade
from tests.scripted import (
    APP_NAME,
    USER_ID,
    ScriptedLlm,
    calls,
    done,
    new_session,
    scripted_runner,
    send,
    trades,
)

PETR4_BUY = {"ticker": "PETR4", "side": "buy", "quantity": 100, "price": 38.2}
PETR4_SIM_SELL = {"ticker": "PETR4", "side": "sell", "quantity": 50, "price": 41.0}
VALE3_BUY = {"ticker": "VALE3", "side": "buy", "quantity": 10, "price": 60.15}


async def reload(database_url: str, session_id: str | None = None) -> dict[str, Any]:
    service = DatabaseSessionService(db_url=database_url)
    try:
        session = (
            await service.get_session(
                app_name=APP_NAME, user_id=USER_ID, session_id=session_id
            )
            if session_id
            else await service.create_session(app_name=APP_NAME, user_id=USER_ID)
        )
        assert session is not None
        return session.state
    finally:
        await service.close()


def tickers(state: dict[str, Any]) -> list[str]:
    return [p["ticker"] for p in state[PORTFOLIO_KEY]["positions"]]


async def test_state_scopes_survive_a_restart(database_url: str) -> None:
    service = DatabaseSessionService(db_url=database_url)
    runner = scripted_runner(
        trades(PETR4_BUY),
        calls("simulate_trade", PETR4_SIM_SELL),
        done(),
        session_service=service,
        tools=(record_trade, simulate_trade),
    )
    session_id = await new_session(runner)
    await send(runner, session_id)
    await service.close()

    same_session = await reload(database_url, session_id)
    other_session = await reload(database_url)

    assert tickers(same_session) == ["PETR4"]
    assert same_session[SCENARIO_KEY]["trades"][0]["side"] == "sell"
    assert tickers(other_session) == ["PETR4"]
    assert SCENARIO_KEY not in other_session
    assert not any(key.startswith(State.TEMP_PREFIX) for key in same_session)


def append_in_place(ticker: str, tool_context: ToolContext) -> dict[str, bool]:
    """Adds a position by mutating the stored portfolio value in place."""
    portfolio = tool_context.state[PORTFOLIO_KEY]
    portfolio["positions"].append({"ticker": ticker, "quantity": 1, "cost": "1.00"})
    return {"ok": True}


def append_decimal_in_place(ticker: str, tool_context: ToolContext) -> dict[str, bool]:
    """Adds a position with a Decimal cost by mutating the portfolio in place."""
    portfolio = tool_context.state[PORTFOLIO_KEY]
    portfolio["positions"].append(
        {"ticker": ticker, "quantity": 1, "cost": Decimal("1.00")}
    )
    return {"ok": True}


def positions_seen(events: list[Event]) -> list[str]:
    (response,) = [
        r
        for event in events
        for r in event.get_function_responses()
        if r.name == "get_positions"
    ]
    report = PortfolioReport.model_validate((response.response or {})["result"])
    return [position.ticker for position in report.positions]


async def test_in_place_mutation_persists_across_turns(
    session_service: BaseSessionService,
) -> None:
    runner = scripted_runner(
        trades(PETR4_BUY),
        done(),
        calls("append_in_place", {"ticker": "VALE3"}),
        calls("get_positions", {}),
        done(),
        calls("get_positions", {}),
        done(),
        session_service=session_service,
        tools=(record_trade, append_in_place, get_positions),
    )
    session_id = await new_session(runner)
    await send(runner, session_id)

    same_turn = positions_seen(await send(runner, session_id))
    next_turn = positions_seen(await send(runner, session_id))

    assert same_turn == ["PETR4", "VALE3"]
    assert next_turn == ["PETR4", "VALE3"]


async def test_non_json_in_place_mutation_lasts_only_the_current_turn(
    session_service: BaseSessionService,
) -> None:
    runner = scripted_runner(
        trades(PETR4_BUY),
        done(),
        calls("append_decimal_in_place", {"ticker": "VALE3"}),
        calls("get_positions", {}),
        done(),
        calls("get_positions", {}),
        done(),
        session_service=session_service,
        tools=(record_trade, append_decimal_in_place, get_positions),
    )
    session_id = await new_session(runner)
    await send(runner, session_id)

    same_turn = positions_seen(await send(runner, session_id))
    next_turn = positions_seen(await send(runner, session_id))

    assert same_turn == ["PETR4", "VALE3"]
    assert next_turn == ["PETR4"]


class GatedLlm(ScriptedLlm):
    gate: asyncio.Barrier

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        if not self.requests:
            await self.gate.wait()
        async for response in super().generate_content_async(llm_request, stream):
            yield response


async def test_concurrent_turns_lose_a_user_state_update(
    session_service: BaseSessionService,
) -> None:
    gate = asyncio.Barrier(2)
    runners = []
    for trade in (PETR4_BUY, VALE3_BUY):
        runner = scripted_runner(session_service=session_service)
        cast(LlmAgent, runner.agent).model = GatedLlm(
            model="gated", turns=[trades(trade), done()], gate=gate
        )
        runners.append(runner)
    sessions = [await new_session(runner) for runner in runners]

    await asyncio.gather(*map(send, runners, sessions))

    fresh = await session_service.create_session(app_name=APP_NAME, user_id=USER_ID)
    events = await user_events(session_service, app_name=APP_NAME, user_id=USER_ID)
    assert len(load_portfolio(fresh.state).positions) == 1
    assert [p.ticker for p in rebuild_portfolio(events).positions] == [
        "PETR4",
        "VALE3",
    ]
