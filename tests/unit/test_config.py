import pytest
from pydantic import ValidationError

from learnlib.api.guard import _bracketed, _without_port
from learnlib.config import DatabaseConfig, EmbeddingConfig, Settings, config_file, is_loopback
from learnlib.providers import make_embedder
from learnlib.sources import available, load_sources


def test_environment_overrides_the_file(monkeypatch):
    monkeypatch.setenv("LEARNLIB_CHAT__MODEL", "other")
    monkeypatch.setenv("LEARNLIB_SERVER__ADMIN_TOKEN", "a long secret")
    settings = Settings()
    assert settings.chat.model == "other"
    assert settings.app.name == "Test Library"
    assert "a long secret" not in repr(settings)


def test_typing_mistakes_are_reported(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    path.write_text("chat: {modle: x}")
    monkeypatch.setenv("LEARNLIB_CONFIG", str(path))
    with pytest.raises(ValidationError, match="modle"):
        Settings()
    monkeypatch.setenv("LEARNLIB_CONFIG", str(tmp_path / "missing.yaml"))
    with pytest.raises(FileNotFoundError):
        Settings()


def test_the_shipped_configuration_is_valid(monkeypatch):
    monkeypatch.setenv("LEARNLIB_CONFIG", str(config_file().parents[1] / "config.yaml"))
    settings = Settings()
    assert settings.server.is_loopback
    assert settings.server.admin_token is None
    load_sources(settings.sources)


@pytest.mark.parametrize(
    ("host", "expected"),
    [("127.0.0.1", True), ("127.8.8.8", True), ("localhost", True), ("::1", True), ("::ffff:127.0.0.1", True),
     ("0.0.0.0", False), ("::", False), ("192.168.1.5", False), ("example.org", False), ("", False)],
)  # fmt: skip
def test_loopback(host, expected):
    assert is_loopback(host) is expected


def test_bad_values_are_refused():
    for section, value in [
        ("server", {"admin_token": "short"}),
        ("ingest", {"chunk_tokens": 100, "overlap_tokens": 90}),
        ("embedding", {"query_template": "no placeholder"}),
        ("chat", {"context_tokens": 1024, "max_answer_tokens": 1000}),
        ("languages", []),
    ]:
        with pytest.raises(ValidationError):
            Settings(**{section: value})
    assert Settings(server={"admin_token": ""}).server.admin_token is None


def test_database_url():
    assert DatabaseConfig(url="postgres://a:b@h/d").async_url == "postgresql+asyncpg://a:b@h/d"
    with pytest.raises(ValueError, match="postgresql"):
        _ = DatabaseConfig(url="mysql://x").async_url


def test_sources_are_found_by_themselves():
    assert {"folder", "arxiv"} <= set(available())
    with pytest.raises(ValueError, match="unknown source"):
        load_sources({"nonsense": {}})
    with pytest.raises(ValueError, match="wrong settings"):
        load_sources({"arxiv": {"colour": "red"}})
    assert set(load_sources({"folder": None})) == {"folder"}


def test_the_vector_space_key_changes_with_what_matters():
    def key(**values):
        return make_embedder(EmbeddingConfig(**values)).key

    assert key(model="a") == key(model="a", timeout_seconds=5)
    assert (
        len({key(model="a"), key(model="b"), key(model="a", dimensions=64), key(model="a", query_template="q {text}")})
        == 4
    )


def test_host_names():
    assert _without_port("[::1]:8000") == "[::1]"
    assert _without_port("localhost:8000") == "localhost"
    assert _bracketed("::1") == "[::1]"
