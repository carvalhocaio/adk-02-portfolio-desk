from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from google.adk.events import Event
from google.adk.sessions import (
    BaseSessionService,
    DatabaseSessionService,
    InMemorySessionService,
)
from google.genai import types

from adk_02_portfolio_desk.domain import (
    InsufficientPositionError,
    Portfolio,
    Side,
    Trade,
)
from adk_02_portfolio_desk.ledger import (
    rebuild_portfolio,
    recorded_trades,
    user_events,
)
from adk_02_portfolio_desk.models import TradeReceipt
from adk_02_portfolio_desk.state import load_portfolio
from tests.scripted import (
    APP_NAME,
    USER_ID,
    done,
    new_session,
    scripted_runner,
    send,
    stored_state,
    trades,
)

PETR4_BUY = Trade("PETR4", Side.BUY, 100, Decimal("38.20"))
VALE3_BUY = Trade("VALE3", Side.BUY, 10, Decimal("60.15"))
PETR4_SELL = Trade("PETR4", Side.SELL, 40, Decimal("41.00"))


def response_event(timestamp: float, *responses: tuple[str, dict[str, Any]]) -> Event:
    parts = [
        types.Part(function_response=types.FunctionResponse(name=name, response=body))
        for name, body in responses
    ]
    return Event(
        invocation_id=f"inv-{timestamp}",
        author="probe",
        timestamp=timestamp,
        content=types.Content(role="user", parts=parts),
    )


def receipt(trade: Trade, portfolio: Portfolio) -> tuple[str, dict[str, Any]]:
    body = TradeReceipt.of(trade, portfolio.apply(trade)).model_dump(mode="json")
    return "record_trade", {"result": body}


def test_reads_only_successful_record_trade_responses() -> None:
    events = [
        response_event(
            1.0,
            receipt(PETR4_BUY, Portfolio()),
            ("record_trade", {"error": "DuplicateTradeError: already recorded"}),
            ("get_positions", {"result": {"positions": [], "total_cost": "0"}}),
        )
    ]

    assert recorded_trades(events) == (PETR4_BUY,)


def test_orders_trades_by_event_timestamp() -> None:
    bought = Portfolio().apply(PETR4_BUY)
    events = [
        response_event(3.0, receipt(PETR4_SELL, bought)),
        response_event(1.0, receipt(PETR4_BUY, Portfolio())),
        response_event(2.0, receipt(VALE3_BUY, bought)),
    ]

    assert recorded_trades(events) == (PETR4_BUY, VALE3_BUY, PETR4_SELL)


def test_keeps_part_order_within_a_merged_event() -> None:
    events = [
        response_event(
            1.0, receipt(PETR4_BUY, Portfolio()), receipt(VALE3_BUY, Portfolio())
        )
    ]

    assert recorded_trades(events) == (PETR4_BUY, VALE3_BUY)


def test_history_with_a_missing_buy_cannot_be_rebuilt() -> None:
    events = [response_event(1.0, receipt(PETR4_SELL, Portfolio().apply(PETR4_BUY)))]

    with pytest.raises(InsufficientPositionError):
        rebuild_portfolio(events)


@pytest.fixture(params=["in_memory", "sqlite"])
async def session_service(
    request: pytest.FixtureRequest, tmp_path: Path
) -> AsyncIterator[BaseSessionService]:
    if request.param == "in_memory":
        yield InMemorySessionService()
        return
    service = DatabaseSessionService(db_url=f"sqlite+aiosqlite:///{tmp_path}/s.db")
    yield service
    await service.close()


def call_args(trade: Trade) -> dict[str, Any]:
    return {
        "ticker": trade.ticker,
        "side": trade.side.value,
        "quantity": trade.quantity,
        "price": float(trade.price),
    }


async def test_events_from_every_session_rebuild_the_user_portfolio(
    session_service: BaseSessionService,
) -> None:
    oversell = Trade("PETR4", Side.SELL, 101, Decimal("41.00"))
    runner = scripted_runner(
        trades(call_args(PETR4_BUY), call_args(VALE3_BUY)),
        done(),
        trades(call_args(oversell)),
        done(),
        trades(call_args(PETR4_SELL)),
        done(),
        session_service=session_service,
    )
    first = await new_session(runner)
    await send(runner, first)
    second = await new_session(runner)
    await send(runner, second)
    await send(runner, second)

    events = await user_events(session_service, app_name=APP_NAME, user_id=USER_ID)

    assert recorded_trades(events) == (PETR4_BUY, VALE3_BUY, PETR4_SELL)
    assert rebuild_portfolio(events) == load_portfolio(
        await stored_state(runner, second)
    )
