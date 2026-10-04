from typing import Any

from google.adk.events import Event

from adk_02_portfolio_desk.state import PORTFOLIO_KEY, RECORDED_TRADES_KEY
from tests.scripted import (
    done,
    new_session,
    scripted_runner,
    send,
    stored_state,
    trades,
)

PETR4_BUY = {"ticker": "PETR4", "side": "buy", "quantity": 100, "price": 38.2}
VALE3_BUY = {"ticker": "VALE3", "side": "buy", "quantity": 10, "price": 60.15}


def responses(events: list[Event]) -> list[dict[str, Any]]:
    return [
        response.response or {}
        for event in events
        for response in event.get_function_responses()
    ]


def held(state: dict[str, Any]) -> dict[str, int]:
    return {p["ticker"]: p["quantity"] for p in state[PORTFOLIO_KEY]["positions"]}


async def test_duplicate_parallel_calls_record_the_trade_once() -> None:
    runner = scripted_runner(trades(PETR4_BUY, PETR4_BUY), done())
    session_id = await new_session(runner)

    events = await send(runner, session_id)

    errors = [r["error"] for r in responses(events) if "error" in r]
    assert len(errors) == 1
    assert errors[0].startswith("DuplicateTradeError")
    assert held(await stored_state(runner, session_id)) == {"PETR4": 100}


async def test_distinct_parallel_calls_both_persist() -> None:
    runner = scripted_runner(trades(PETR4_BUY, VALE3_BUY), done())
    session_id = await new_session(runner)

    await send(runner, session_id)

    assert held(await stored_state(runner, session_id)) == {"PETR4": 100, "VALE3": 10}


async def test_same_trade_in_a_later_turn_is_recorded_again() -> None:
    runner = scripted_runner(trades(PETR4_BUY), done(), trades(PETR4_BUY), done())
    session_id = await new_session(runner)

    await send(runner, session_id)
    await send(runner, session_id)

    state = await stored_state(runner, session_id)
    assert held(state) == {"PETR4": 200}
    assert RECORDED_TRADES_KEY not in state
