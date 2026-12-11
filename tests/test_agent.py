from typing import Any

from google.adk.agents import LlmAgent
from google.adk.models import LlmRequest
from google.adk.runners import InMemoryRunner

from adk_02_portfolio_desk import agent
from adk_02_portfolio_desk.budget import LlmCallBudget
from adk_02_portfolio_desk.prompts import DESCRIPTION, STATIC_INSTRUCTION, desk_status
from adk_02_portfolio_desk.settings import Settings
from adk_02_portfolio_desk.tool_errors import report_tool_error
from tests.scripted import (
    APP_NAME,
    ScriptedLlm,
    calls,
    done,
    new_session,
    send,
    trades,
)

PETR4_BUY = {"ticker": "PETR4", "side": "buy", "quantity": 100, "price": 38.2}
PETR4_SIM_SELL = {"ticker": "PETR4", "side": "sell", "quantity": 50, "price": 41.0}


def settings(**env: Any) -> Settings:
    return Settings(_env_file=None, GOOGLE_API_KEY="key", **env)


def test_build_agent_wires_tools_and_callbacks() -> None:
    built = agent.build_agent(settings(PORTFOLIO_DESK_MODEL="m"))

    assert (built.name, built.model) == (agent.AGENT_NAME, "m")
    assert built.description == DESCRIPTION
    assert built.static_instruction == STATIC_INSTRUCTION
    assert built.instruction is desk_status
    assert [tool.__name__ for tool in built.tools] == [
        "record_trade",
        "get_positions",
        "get_exposure",
        "simulate_trade",
        "clear_scenario",
    ]
    assert isinstance(built.before_model_callback, LlmCallBudget)
    assert built.on_tool_error_callback is report_tool_error


def test_root_agent_is_exposed_for_adk() -> None:
    assert isinstance(agent.root_agent, LlmAgent)
    assert agent.root_agent.name == agent.AGENT_NAME


def status_seen(request: LlmRequest) -> str:
    texts = [
        part.text
        for content in request.contents
        for part in content.parts or []
        if part.text and "Desk status:" in part.text
    ]
    assert len(texts) == 1
    return texts[0]


async def test_each_model_call_sees_the_current_state() -> None:
    llm = ScriptedLlm(
        model="scripted",
        turns=[
            trades(PETR4_BUY),
            done(),
            calls("simulate_trade", PETR4_SIM_SELL),
            done(),
        ],
    )
    desk = agent.build_agent(settings()).model_copy(update={"model": llm})
    runner = InMemoryRunner(agent=desk, app_name=APP_NAME)
    session_id = await new_session(runner)

    await send(runner, session_id)
    await send(runner, session_id)

    statuses = [status_seen(request) for request in llm.requests]
    assert ["no positions yet" in s for s in statuses] == [True, False, False, False]
    assert ["1 simulated trade(s)" in s for s in statuses] == [
        False,
        False,
        False,
        True,
    ]
    system_instructions = [str(r.config.system_instruction) for r in llm.requests]
    assert all(STATIC_INSTRUCTION in s for s in system_instructions)
    assert all("Desk status" not in s for s in system_instructions)
