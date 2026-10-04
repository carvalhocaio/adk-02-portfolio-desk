import asyncio
from collections.abc import Iterable
from functools import reduce

from google.adk.events import Event
from google.adk.sessions import BaseSessionService

from .domain import Portfolio, Trade
from .models import TradeReceipt
from .tools import record_trade

RECORD_TRADE = record_trade.__name__
RESULT_KEY = "result"


def recorded_trades(events: Iterable[Event]) -> tuple[Trade, ...]:
    return tuple(
        TradeReceipt.model_validate(response.response[RESULT_KEY]).trade.to_trade()
        for event in sorted(events, key=lambda e: e.timestamp)
        for response in event.get_function_responses()
        if response.name == RECORD_TRADE
        and response.response
        and RESULT_KEY in response.response
    )


def rebuild_portfolio(events: Iterable[Event]) -> Portfolio:
    return reduce(Portfolio.apply, recorded_trades(events), Portfolio())


async def user_events(
    session_service: BaseSessionService, *, app_name: str, user_id: str
) -> list[Event]:
    listing = await session_service.list_sessions(app_name=app_name, user_id=user_id)
    sessions = await asyncio.gather(
        *(
            session_service.get_session(
                app_name=app_name, user_id=user_id, session_id=session.id
            )
            for session in listing.sessions
        )
    )
    return [event for session in sessions if session for event in session.events]
