"""Passwords need 8 characters and nothing else. Run from the repo root: python -m pytest tests"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

os.environ["DATABASE_URL"] = f"sqlite:///{(Path(tempfile.mkdtemp()) / 'test.db').as_posix()}"  # never the real casino.db
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import User, app, db  # noqa: E402


@pytest.fixture(autouse=True)
def tables():
    with app.app_context():
        db.drop_all()
        db.create_all()


def register(username, password):
    page = app.test_client().post("/register", data={"username": username, "password": password}, follow_redirects=True)
    return page.get_data(as_text=True)


def signs_in(username, password):
    response = app.test_client().post("/login", data={"username": username, "password": password})
    return response.status_code == 302 and response.location == "/casino"


def test_seven_characters_are_refused_and_eight_plain_letters_accepted():
    for password in ("", "sevenca", "x" * 257):
        assert "Password must be 8 to 256 characters." in register("pat", password)
        assert not signs_in("pat", password)
    assert "Registration successful" in register("pat", "password")
    assert signs_in("pat", "password")


def test_the_page_shows_the_minimum():
    page = app.test_client().get("/register").get_data(as_text=True)
    assert "Password (8 characters or more)" in page and 'minlength="8"' in page


@pytest.mark.parametrize("password", ["correct horse battery", "fives"])
def test_existing_passwords_still_work(password):
    with app.app_context():
        user = User(username="old")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
    assert signs_in("old", password)
