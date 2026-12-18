"""The casino's tools for AI clients, over MCP (Model Context Protocol): a player's chip balance and Basic Strategy
advice. No tool places a bet or plays a hand.

Off unless MCP_ENABLED=true. It runs as its own small server on 127.0.0.1 (MCP_PORT, 5076), beside the game, so only
this computer can reach it. Every client signs in with a token made here, which acts as one player (only its hash is
kept, in instance/mcp-tokens.json):

    python mcp_server.py create Winston --user alex            # reads only
    python mcp_server.py create Winston --user alex --write    # may also reset alex's chips to 10,000
    python mcp_server.py list
    python mcp_server.py revoke <id>
    python mcp_server.py serve                                 # the server, at http://127.0.0.1:5076/mcp
    python mcp_server.py stdio                                 # for a client that starts this itself (BLACKJACK_MCP_TOKEN)
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Annotated, Any, Optional

from pydantic import Field
from tool_kit import McpApp, TokenFile, ToolContext, ToolError, caller_of, tool
from tool_kit.mcp.server.tokens import tokens_command

from app import User, app, db, get_basic_strategy_recommendation

logger = logging.getLogger("blackjack.mcp")

PATH = "/mcp"
START = 10000.0  # what /reset_balance gives back


def player(ctx: ToolContext) -> User:
    """The token's player, read now."""
    found = db.session.get(User, int(caller_of(ctx).principal))
    if found is None:
        raise ToolError("This player no longer exists.")
    return found


@tool(read_only=True)
def get_my_chips(ctx: ToolContext) -> dict:
    """The player's chip balance (play money, not real) and their tier: Bronze, Silver, Gold or Platinum."""
    with app.app_context():
        me = player(ctx)
        return {"player": me.username, "chips": me.balance, "tier": me.get_tier()["name"]}


@tool(read_only=True)
def get_strategy_advice(
    ctx: ToolContext,
    my_total: Annotated[int, Field(ge=4, le=21, description="The total of the player's cards")],
    dealer_card: Annotated[int, Field(ge=2, le=11, description="The dealer's face-up card: 2 to 10, or 11 for an "
                                                                "ace")],
    soft_hand: Annotated[bool, Field(description="True when the player holds an ace counted as 11")] = False,
    first_two_cards: Annotated[bool, Field(description="True when the player still has only their first two cards "
                                                       "(doubling down is allowed then)")] = True,
) -> dict:
    """The Basic Strategy play for a blackjack hand: hit, stand or double down."""
    return {"play": get_basic_strategy_recommendation(my_total, dealer_card, soft_hand, first_two_cards)}


@tool(destructive=True)
def reset_my_chips(ctx: ToolContext) -> dict:
    """Set the player's chips back to the starting 10,000, as the casino page's reset button does."""
    with app.app_context():
        me = player(ctx)
        before = me.balance
        me.balance = START
        db.session.commit()
        logger.info("mcp.reset_chips user=%s", me.id)
        return {"player": me.username, "chips_before": before, "chips": me.balance}


TOOLS = [get_my_chips, get_strategy_advice, reset_my_chips]


def find_player(user_id: str) -> Optional[str]:
    """The player's id while they exist."""
    with app.app_context():
        return user_id if user_id.isdigit() and db.session.get(User, int(user_id)) else None


def token_file() -> TokenFile:
    """The clients' tokens (hashes only), beside the game's database. A deleted player's tokens stop working."""
    where = os.environ.get("BLACKJACK_MCP_TOKENS") or Path(app.instance_path) / "mcp-tokens.json"
    return TokenFile(Path(where), find_player)


def enabled() -> bool:
    """Whether MCP_ENABLED is on."""
    return os.environ.get("MCP_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}


def log_call(record: Any) -> None:
    """Log which tool was called, for which player, and how it went; never its arguments or result."""
    logger.info("mcp.call tool=%s user=%s outcome=%s ms=%d", record.tool, record.user_id, record.outcome,
                round(record.duration_ms))


def make_mcp() -> McpApp:
    """The MCP server over TOOLS."""
    origins = [o.strip() for o in os.environ.get("MCP_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    return McpApp("blackjack", TOOLS, authenticate=token_file().authenticate, enabled=enabled(),
                  allowed_origins=origins, path=PATH, on_call=log_call,
                  instructions="A play-money blackjack casino: a player's chips and Basic Strategy advice.")


def http_app(mcp: McpApp) -> Any:
    """``mcp`` as a web app of its own, with nothing else on its port."""
    from starlette.applications import Starlette
    from starlette.routing import Route

    return Starlette(routes=[Route(mcp.path, mcp, methods=["GET", "POST", "DELETE"])], lifespan=lambda _: mcp.lifespan())


def main(argv: list[str]) -> int:
    """The command line: see the top of this file."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", stream=sys.stderr)
    with app.app_context():
        db.create_all()
    if argv == ["stdio"]:
        make_mcp().serve_stdio(os.environ.get("BLACKJACK_MCP_TOKEN"))
        return 0
    if argv == ["serve"]:
        if not enabled():
            print("MCP is off: set MCP_ENABLED=true to switch it on.")
            return 1
        import uvicorn

        uvicorn.run(http_app(make_mcp()), host="127.0.0.1", port=int(os.environ.get("MCP_PORT", "5076")),
                    log_level="warning", access_log=False)
        return 0

    def user_id(name: str) -> Optional[int]:
        """The id of the player with this username."""
        with app.app_context():
            found = User.query.filter_by(username=name).first()
            return found.id if found else None

    return tokens_command(token_file(), argv, prog="mcp_server.py", user_id=user_id)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
