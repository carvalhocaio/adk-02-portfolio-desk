from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from google.adk.evaluation.eval_case import EvalCase, IntermediateData
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_set import EvalSet
from google.adk.sessions.state import State
from google.adk.tools import ToolContext

import adk_02_portfolio_desk
from adk_02_portfolio_desk.agent import TOOLS
from adk_02_portfolio_desk.tool_errors import RECOVERABLE_ERRORS

EVALS_DIR = Path(__file__).parents[1] / "evals"
TOOLS_BY_NAME = {tool.__name__: tool for tool in TOOLS}
EXPECTED_ERRORS = {"oversell_rejected": ["InsufficientPositionError"]}

EVAL_SETS = {
    path.name.split(".")[0]: EvalSet.model_validate_json(path.read_text())
    for path in sorted(EVALS_DIR.glob("*.evalset.json"))
}
EVAL_CASES = [
    pytest.param(eval_case, id=f"{name}:{eval_case.eval_id}")
    for name, eval_set in EVAL_SETS.items()
    for eval_case in eval_set.eval_cases
]


@pytest.mark.parametrize(
    "config", sorted(EVALS_DIR.glob("*_config.json")), ids=lambda path: path.stem
)
def test_eval_configs_parse(config: Path) -> None:
    assert EvalConfig.model_validate_json(config.read_text()).criteria


@pytest.mark.parametrize("eval_case", EVAL_CASES)
def test_eval_cases_target_this_agent(eval_case: EvalCase) -> None:
    assert eval_case.session_input is not None
    assert eval_case.session_input.app_name == adk_02_portfolio_desk.__name__


def test_each_eval_case_has_its_own_user() -> None:
    user_ids = [
        eval_case.session_input.user_id if eval_case.session_input else None
        for eval_set in EVAL_SETS.values()
        for eval_case in eval_set.eval_cases
    ]

    assert len(set(user_ids)) == len(user_ids)


def replay(eval_case: EvalCase) -> list[str]:
    assert eval_case.session_input is not None
    assert eval_case.conversation is not None
    stored = dict(eval_case.session_input.state)
    errors: list[str] = []
    for invocation in eval_case.conversation:
        assert isinstance(invocation.intermediate_data, IntermediateData)
        state = State(value=stored, delta={})
        context = cast(ToolContext, SimpleNamespace(state=state))
        for tool_use in invocation.intermediate_data.tool_uses:
            assert tool_use.name is not None
            try:
                TOOLS_BY_NAME[tool_use.name](
                    **(tool_use.args or {}), tool_context=context
                )
            except RECOVERABLE_ERRORS as error:
                errors.append(type(error).__name__)
        stored = {
            key: value
            for key, value in state.to_dict().items()
            if not key.startswith(State.TEMP_PREFIX)
        }
    return errors


@pytest.mark.parametrize("eval_case", EVAL_CASES)
def test_expected_trajectories_replay_against_the_real_tools(
    eval_case: EvalCase,
) -> None:
    assert replay(eval_case) == EXPECTED_ERRORS.get(eval_case.eval_id, [])
