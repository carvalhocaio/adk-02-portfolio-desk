from types import SimpleNamespace
from typing import cast

import pytest
from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest
from google.adk.sessions.state import State

from adk_02_portfolio_desk.budget import CALLS_KEY, EXHAUSTED_REPLY, LlmCallBudget
from tests.scripted import ScriptedLlm, calls, new_session, scripted_runner, send


def context(state: dict[str, int]) -> CallbackContext:
    return cast(CallbackContext, SimpleNamespace(state=state, invocation_id="inv"))


def test_budget_rejects_non_positive_limit() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        LlmCallBudget(0)


def test_budget_counts_calls_in_temp_state() -> None:
    budget = LlmCallBudget(2)
    state: dict[str, int] = {}

    replies = [budget(context(state), LlmRequest()) for _ in range(3)]

    assert replies[:2] == [None, None]
    assert replies[2] is not None
    assert replies[2].content is not None
    assert replies[2].content.parts is not None
    assert replies[2].content.parts[0].text == EXHAUSTED_REPLY
    assert state == {CALLS_KEY: 2}
    assert CALLS_KEY.startswith(State.TEMP_PREFIX)


def get_positions_forever() -> dict[str, list[str]]:
    """Returns no positions."""
    return {"positions": []}


async def test_budget_stops_a_tool_loop_and_resets_per_turn() -> None:
    max_calls = 3
    looping_turns = [calls("get_positions_forever", {}) for _ in range(2 * max_calls)]
    runner = scripted_runner(*looping_turns, tools=(get_positions_forever,))
    agent = cast(LlmAgent, runner.agent)
    agent.before_model_callback = LlmCallBudget(max_calls)
    llm = cast(ScriptedLlm, agent.model)
    session_id = await new_session(runner)

    for turn in (1, 2):
        events = await send(runner, session_id)

        assert len(llm.requests) == turn * max_calls
        final = events[-1]
        assert final.content is not None
        assert final.content.parts is not None
        assert final.content.parts[0].text == EXHAUSTED_REPLY
