import pytest
from pydantic import ValidationError

from adk_02_portfolio_desk.settings import Settings

ENV_NAMES = ("GOOGLE_API_KEY", "ADK_MAX_LLM_CALLS", "PORTFOLIO_DESK_MAX_LLM_CALLS")


def settings(**env: str) -> Settings:
    return Settings(_env_file=None, **env)


def test_defaults_with_gemini_api_key() -> None:
    loaded = settings(GOOGLE_API_KEY="key")

    assert (loaded.agent_model, loaded.max_llm_calls) == ("gemini-flash-latest", 6)


@pytest.mark.parametrize(
    "env",
    [
        pytest.param({}, id="gemini api without key"),
        pytest.param({"GOOGLE_GENAI_USE_ENTERPRISE": "1"}, id="vertex without project"),
        pytest.param(
            {"GOOGLE_API_KEY": "key", "PORTFOLIO_DESK_MAX_LLM_CALLS": "0"},
            id="budget below one",
        ),
        pytest.param(
            {
                "GOOGLE_API_KEY": "key",
                "PORTFOLIO_DESK_MAX_LLM_CALLS": "8",
                "ADK_MAX_LLM_CALLS": "8",
            },
            id="budget not below adk limit",
        ),
    ],
)
def test_invalid_settings(env: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValidationError):
        settings(**env)


def test_unlimited_adk_calls_accept_any_budget() -> None:
    loaded = settings(GOOGLE_API_KEY="key", ADK_MAX_LLM_CALLS="0")

    assert loaded.adk_max_llm_calls == 0
