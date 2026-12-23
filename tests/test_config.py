from decimal import Decimal
from pathlib import Path

import pytest

from understudy.config import ConfigError, get_secret, load_config

REPO_CONFIG_PATH = Path(__file__).parent.parent / "understudy.toml"
SECRET_NAME = "UNDERSTUDY_TEST_SECRET"


def write_file(folder: Path, name: str, content: str) -> Path:
    path = folder / name
    path.write_text(content)
    return path


def test_repo_config_loads() -> None:
    config = load_config(REPO_CONFIG_PATH)
    gemini = config.get_model("gemini")
    assert gemini.provider == "gemini"
    assert gemini.model_id == "gemini-3.1-flash-lite"
    assert config.get_model("qwen-2b").provider == "openai_compat"


def test_agent_calls_the_router_by_default() -> None:
    config = load_config(REPO_CONFIG_PATH)
    assert config.agent.model == "router"
    assert config.get_model("router").base_url == "http://127.0.0.1:8000/v1"
    assert config.agent.approval_limit == Decimal("500000")


def test_approval_limit_must_be_positive(tmp_path: Path) -> None:
    content = '[models.x]\nprovider = "regex"\nmodel_id = "x"\n[agent]\napproval_limit = 0\n'
    path = write_file(tmp_path, "understudy.toml", content)
    with pytest.raises(ConfigError, match="invalid"):
        load_config(path)


def test_missing_file_raises() -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(Path("no-such-file.toml"))


def test_unknown_provider_raises(tmp_path: Path) -> None:
    content = '[models.bad]\nprovider = "openai"\nmodel_id = "x"\n'
    path = write_file(tmp_path, "understudy.toml", content)
    with pytest.raises(ConfigError, match="invalid"):
        load_config(path)


def test_misspelled_key_raises(tmp_path: Path) -> None:
    content = '[models.bad]\nprovider = "gemini"\nmodle_id = "x"\n'
    path = write_file(tmp_path, "understudy.toml", content)
    with pytest.raises(ConfigError, match="invalid"):
        load_config(path)


def test_unknown_model_name_lists_known_names() -> None:
    config = load_config(REPO_CONFIG_PATH)
    with pytest.raises(ConfigError, match="Known models: gemini, qwen-2b, qwen-9b"):
        config.get_model("gpt-5")


def test_secret_read_from_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SECRET_NAME, raising=False)
    env_path = write_file(tmp_path, ".env", f"{SECRET_NAME}=from-file\n")
    assert get_secret(SECRET_NAME, env_path) == "from-file"


def test_real_environment_wins_over_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SECRET_NAME, "from-environment")
    env_path = write_file(tmp_path, ".env", f"{SECRET_NAME}=from-file\n")
    assert get_secret(SECRET_NAME, env_path) == "from-environment"


def test_missing_secret_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SECRET_NAME, raising=False)
    with pytest.raises(ConfigError, match=f"{SECRET_NAME} is not set"):
        get_secret(SECRET_NAME, tmp_path / "missing.env")


def test_mining_embeds_locally_and_names_with_the_teacher() -> None:
    config = load_config(REPO_CONFIG_PATH)
    assert config.mining.embedding_url.startswith("http://localhost:11434")
    assert config.mining.namer == ""
    assert config.mining.max_clusters >= 2
