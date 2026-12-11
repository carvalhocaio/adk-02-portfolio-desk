import json
from typing import cast

from adk_02_portfolio_desk.agent import TOOLS
from tests.scripted import ScriptedLlm, calls, done, new_session, scripted_runner, send

PETR4_BUY = {"ticker": "PETR4", "side": "buy", "quantity": 100, "price": 38.2}
PETR4_SIM_SELL = {"ticker": "PETR4", "side": "sell", "quantity": 50, "price": 41.0}


async def test_every_tool_result_reaches_the_model_as_json() -> None:
    runner = scripted_runner(
        calls("record_trade", PETR4_BUY),
        calls("get_positions", {}),
        calls("get_exposure", {}),
        calls("simulate_trade", PETR4_SIM_SELL),
        calls("clear_scenario", {}),
        done(),
        tools=TOOLS,
    )
    session_id = await new_session(runner)

    await send(runner, session_id)

    requests = cast(ScriptedLlm, runner.agent.model).requests
    responses = [
        part.function_response
        for request in requests
        for content in request.contents
        for part in content.parts or []
        if part.function_response
    ]
    assert {response.name for response in responses} == {
        tool.__name__ for tool in TOOLS
    }
    for request in requests:
        for content in request.contents:
            json.dumps(content.model_dump(exclude_none=True))
