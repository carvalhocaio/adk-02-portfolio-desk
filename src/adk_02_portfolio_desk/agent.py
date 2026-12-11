from google.adk.agents import LlmAgent

from .budget import LlmCallBudget
from .prompts import DESCRIPTION, STATIC_INSTRUCTION, desk_status
from .settings import Settings, get_settings
from .tool_errors import report_tool_error
from .tools import (
    clear_scenario,
    get_exposure,
    get_positions,
    record_trade,
    simulate_trade,
)

AGENT_NAME = "portfolio_desk"
TOOLS = (record_trade, get_positions, get_exposure, simulate_trade, clear_scenario)


def build_agent(settings: Settings) -> LlmAgent:
    return LlmAgent(
        name=AGENT_NAME,
        model=settings.agent_model,
        description=DESCRIPTION,
        static_instruction=STATIC_INSTRUCTION,
        instruction=desk_status,
        tools=list(TOOLS),
        before_model_callback=LlmCallBudget(settings.max_llm_calls),
        on_tool_error_callback=report_tool_error,
    )


root_agent = build_agent(get_settings())
