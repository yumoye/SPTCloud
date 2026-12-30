from types import SimpleNamespace

import pytest
from django.db.backends.mysql import base

from sptcloud.mysql.base import DatabaseWrapper, credentials

SETTINGS = {
    "NAME": "sptcloud",
    "HOST": "db.test",
    "PORT": "3306",
    "USER": "",
    "PASSWORD": "",
    "OPTIONS": {},
    "SECRET_ID": "database",
}


@pytest.fixture
def server(monkeypatch):
    """A database server and a secret, with passwords that can change."""
    state = {"password": "one", "secret": "one", "reads": 0}

    def read_secret(name):
        state["reads"] += 1
        return {"username": "admin", "password": state["secret"]}

    def connect(**params):
        if params["password"] != state["password"]:
            raise base.Database.OperationalError(1045, "Access denied")
        return SimpleNamespace(encoders={}, **params)

    monkeypatch.setattr("sptcloud.secrets.read_secret", read_secret)
    monkeypatch.setattr(base.Database, "connect", connect)
    credentials.cache_clear()
    yield state
    credentials.cache_clear()


def connect():
    wrapper = DatabaseWrapper(SETTINGS)
    return wrapper.get_new_connection(wrapper.get_connection_params())


def test_password_comes_from_the_secret_and_may_change(server):
    assert connect().user == "admin"
    connect()
    assert server["reads"] == 1

    server["password"] = server["secret"] = "two"
    assert connect().password == "two"


def test_wrong_secret_is_an_error(server):
    server["password"] = "other"
    with pytest.raises(base.Database.OperationalError):
        connect()
