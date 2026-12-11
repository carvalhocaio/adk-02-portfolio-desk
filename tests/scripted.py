from collections.abc import AsyncGenerator, Callable, Sequence
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.events import Event
from google.adk.models import BaseLlm, LlmRequest, LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService, InMemorySessionService
from google.genai import types
from pydantic import Field

from adk_02_portfolio_desk.tool_errors import report_tool_error
from adk_02_portfolio_desk.tools import record_trade

APP_NAME = "portfolio_desk_probe"
USER_ID = "caio"


class ScriptedLlm(BaseLlm):
    turns: list[list[types.Part]]
    requests: list[LlmRequest] = Field(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        self.requests.append(llm_request)
        yield LlmResponse(content=types.Content(role="model", parts=self.turns.pop(0)))


def calls(name: str, *args: dict[str, Any]) -> list[types.Part]:
    return [
        types.Part(function_call=types.FunctionCall(name=name, args=a)) for a in args
    ]


def trades(*args: dict[str, Any]) -> list[types.Part]:
    return calls("record_trade", *args)


def done() -> list[types.Part]:
    return [types.Part(text="Done.")]


def scripted_runner(
    *turns: list[types.Part],
    session_service: BaseSessionService | None = None,
    tools: Sequence[Callable[..., Any]] = (record_trade,),
) -> Runner:
    agent = LlmAgent(
        name="portfolio_desk_probe",
        model=ScriptedLlm(model="scripted", turns=list(turns)),
        tools=list(tools),
        on_tool_error_callback=report_tool_error,
    )
    return Runner(
        agent=agent,
        app_name=APP_NAME,
        session_service=session_service or InMemorySessionService(),
    )


async def new_session(runner: Runner) -> str:
    session = await runner.session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID
    )
    return session.id


async def send(runner: Runner, session_id: str) -> list[Event]:
    message = types.Content(role="user", parts=[types.Part(text="record it")])
    return [
        event
        async for event in runner.run_async(
            user_id=USER_ID, session_id=session_id, new_message=message
        )
    ]


async def stored_state(runner: Runner, session_id: str) -> dict[str, Any]:
    session = await runner.session_service.get_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=session_id
    )
    assert session is not None
    return session.state
