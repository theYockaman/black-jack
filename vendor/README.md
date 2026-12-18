# vendor

Private packages the MCP tools need, as wheels, so they install without a GitHub token.

- `tool_kit-0.3.0-py3-none-any.whl` - [tool-kit](https://github.com/theYockaman/tool-kit), built from commit `6800e54`
  (https://github.com/theYockaman/tool-kit/pull/8). `mcp_server.py` uses it.
- `utilities_kit-0.2.0-py3-none-any.whl` - [utilities-kit](https://github.com/theYockaman/utilities-kit) at `6f0dffd`,
  which tool-kit needs.

`requirements-mcp.txt` installs both. To update one: run `uv build --wheel` in its checkout, replace the file here,
and change the commit above and the file name in `requirements-mcp.txt`.
