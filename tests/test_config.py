"""app.config: variables ausentes y ubicación del .env."""
import pytest

from app import config


def test_missing_variable_gives_clear_error(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / "no_existe.env")
    with pytest.raises(config.ConfigError, match="DATABASE_URL"):
        config.get_database_url("DATABASE_URL")


def test_unknown_name_rejected():
    with pytest.raises(ValueError):
        config.get_database_url("OTRA")


def test_env_file_found_regardless_of_cwd(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("TEST_DATABASE_URL=postgresql+psycopg://u:p@h/x_test\n", encoding="utf-8")
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    monkeypatch.setattr(config, "ENV_PATH", env)
    elsewhere = tmp_path / "otro"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert config.get_database_url("TEST_DATABASE_URL").endswith("/x_test")


def test_real_env_var_not_overridden(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("DATABASE_URL=postgresql+psycopg://u:p@h/del_archivo\n", encoding="utf-8")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/del_entorno")
    monkeypatch.setattr(config, "ENV_PATH", env)
    assert config.get_database_url("DATABASE_URL").endswith("/del_entorno")
