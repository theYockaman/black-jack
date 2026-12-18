"""The MCP tools (mcp_server.py), through a real server and a real MCP client, on a throwaway database.
Run from the repo root: python -m pytest tests"""
import asyncio
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("tool_kit", reason="the MCP tools need: pip install -r requirements-mcp.txt (Python 3.11+)")

TEST_DB = (Path(tempfile.mkdtemp()) / "test.db").as_posix()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"  # never the real casino.db
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from tool_kit import connect  # noqa: E402
from tool_kit.mcp.client.import_tools import import_tools  # noqa: E402
from tool_kit.registry.execution import ToolExecutor  # noqa: E402
from tool_kit.testing.mcp_check import check_server  # noqa: E402

import mcp_server  # noqa: E402
from app import User, app, db  # noqa: E402

if TEST_DB not in app.config["SQLALCHEMY_DATABASE_URI"]:  # an app.py that doesn't read DATABASE_URL yet
    db._app_engines[app][None] = create_engine(f"sqlite:///{TEST_DB}")


@pytest.fixture
def players(tmp_path, monkeypatch):
    """Fresh tables with two players, and a token file of the test's own."""
    monkeypatch.setenv("BLACKJACK_MCP_TOKENS", str(tmp_path / "mcp-tokens.json"))
    with app.app_context():
        db.drop_all()
        db.create_all()
        for name, chips in (("alex", 2500.0), ("sam", 60000.0)):
            user = User(username=name, balance=chips)
            user.set_password("password")
            db.session.add(user)
        db.session.commit()
        return {u.username: u.id for u in User.query.all()}


@pytest.fixture
def server(players, monkeypatch, request):
    """The MCP server on a free port (on, or as ``request.param`` says), with alex's tokens."""
    monkeypatch.setenv("MCP_ENABLED", "true" if getattr(request, "param", True) else "false")
    api = uvicorn.Server(uvicorn.Config(mcp_server.http_app(mcp_server.make_mcp()), port=0, log_level="warning"))
    thread = threading.Thread(target=api.run, daemon=True)
    thread.start()
    while not api.started:
        assert thread.is_alive(), "the MCP server did not start"
        time.sleep(0.05)
    tokens = mcp_server.token_file()
    read, _ = tokens.create("reader", user_id=players["alex"])
    write, _ = tokens.create("writer", user_id=players["alex"], write=True)
    old, row = tokens.create("old", user_id=players["alex"])
    tokens.revoke(row.id)
    yield {"url": f"http://127.0.0.1:{api.servers[0].sockets[0].getsockname()[1]}/mcp", "read": read, "write": write,
           "old": old}
    api.should_exit = True
    thread.join(10)


def bearer(token):
    """The sign-in header."""
    return {"Authorization": f"Bearer {token}"}


def test_the_shared_rules(server):
    """Sign-in, refusals, names and approval for changes: the check every app passes."""
    checks = asyncio.run(check_server(server["url"], server["read"], write_token=server["write"],
                                      revoked_token=server["old"]))
    assert [c for c in checks if not c.ok] == []


@pytest.mark.parametrize("server", [False], indirect=True)
def test_off_by_default(server):
    """Without MCP_ENABLED there is nothing at /mcp, even for a good token."""
    assert httpx.post(server["url"], json={}, headers=bearer(server["write"])).status_code == 404


def test_chips_advice_and_reset(server, players):
    """A token sees only its own player's chips; advice follows Basic Strategy; a reset waits for approval."""
    async def check():
        async with connect(server["url"], headers=bearer(server["write"])) as session:
            tools = await import_tools(session, confirm="writes")
            nobody = ToolExecutor(tools)
            mine = (await nobody.call("get_my_chips", {})).structured_content
            assert mine == {"player": "alex", "chips": 2500.0, "tier": "Bronze"}
            advice = await nobody.call("get_strategy_advice", {"my_total": 11, "dealer_card": 6})
            assert advice.structured_content == {"play": "Double Down"}
            assert (await nobody.call("get_strategy_advice", {"my_total": 16, "dealer_card": 10,
                                                              "first_two_cards": False})).structured_content["play"] == "Hit"
            assert (await nobody.call("reset_my_chips", {})).pending_approval
            person = ToolExecutor(tools, authorize=lambda tool, arguments, context: True)
            assert (await person.call("reset_my_chips", {})).structured_content["chips"] == 10000.0
            names = {t.name for t in (await session.list_tools()).tools}
            assert not any(word in name for name in names for word in ("bet", "hit", "stand", "deal", "play_"))
    asyncio.run(check())
    with app.app_context():
        assert db.session.get(User, players["sam"]).balance == 60000.0  # the other player is untouched


def test_deleted_player_loses_access(server, players):
    """A token stops working once its player is gone."""
    with app.app_context():
        db.session.delete(db.session.get(User, players["alex"]))
        db.session.commit()
    assert httpx.post(server["url"], json={}, headers=bearer(server["read"])).status_code == 401


def test_token_command(players, capsys):
    """``create --user`` prints a token once (hash stored), ``revoke`` stops it; unknown players are refused."""
    assert mcp_server.main(["create", "Winston", "--user", "alex"]) == 0
    token = next(word for word in capsys.readouterr().out.split() if word.startswith("mcp_"))
    tokens = mcp_server.token_file()
    assert tokens.authenticate(token).access == "read"
    assert mcp_server.main(["create", "x", "--user", "nobody"]) == 1
    assert mcp_server.main(["revoke", tokens.tokens()[0].id]) == 0
    assert tokens.authenticate(token) is None
