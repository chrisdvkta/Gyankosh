import asyncpg
import pytest

from learnlib.db.session import DB_ERRORS, connection_problem


@pytest.mark.parametrize(
    ("error", "words"),
    [
        (asyncpg.InvalidPasswordError("no"), "user name or password"),
        (asyncpg.InvalidCatalogNameError("no"), "does not exist"),
        (ConnectionRefusedError(), "not answering"),
    ],
)
def test_connection_problem(error, words):
    assert isinstance(error, DB_ERRORS)
    assert words in connection_problem(error)
