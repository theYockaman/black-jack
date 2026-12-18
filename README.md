# BlackJack
Black Jack Game

## MCP tools

AI clients such as Winston or Claude Desktop can look at a player's chips and give Basic Strategy advice through
[MCP](https://modelcontextprotocol.io). No tool places a bet or plays a hand. It is off until you switch it on, and
every client signs in with its own token, which acts as one player.

| Tool | What it does | Asks first |
| --- | --- | --- |
| `get_my_chips` | The player's chips (play money) and tier | no |
| `get_strategy_advice` | Hit, stand or double down, by Basic Strategy | no |
| `reset_my_chips` | Set the player's chips back to 10,000, like the reset button | yes |

1. Install it (Python 3.11 or newer), from this folder: `pip install -r requirements-mcp.txt`.
2. Make a token for one client: `python mcp_server.py create Winston --user <player>`. It is shown once and only
   reads. Add `--write` for a client that asks you before resetting the chips.
3. Start it beside the game: `MCP_ENABLED=true python mcp_server.py serve`. Give the client the address
   `http://127.0.0.1:5076/mcp` and the header `Authorization: Bearer <token>`.

It answers only on this computer, and web pages from other sites are refused (`MCP_ALLOWED_ORIGINS` lists any you
trust). `python mcp_server.py list` shows the tokens and `revoke <id>` stops one at once; a deleted player's tokens
stop too. Only their hashes are stored, in `instance/mcp-tokens.json`. Calls are logged without their contents. A
client that starts programs itself can run `python mcp_server.py stdio` with the token in `BLACKJACK_MCP_TOKEN`.

