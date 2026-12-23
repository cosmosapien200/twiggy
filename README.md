# Twiggy

Food delivery that AI assistants can order from. Built for India AI Open 2026.

- **Backend** ([`backend/`](backend/README.md)): restaurants, carts, orders and the MCP server.
- **Web app** ([`frontend/`](frontend/)): browse and order by hand.
- **Genie**, our own chat agent, finds food, orders it and tracks it from a chat panel in the web app. It needs a model: see the [backend README](backend/README.md#genie).

To run it, follow the [backend setup](backend/README.md#setup).

## Order from an AI assistant

The MCP server is at `/mcp`, over Streamable HTTP. Each user has a bearer token, which decides whose cart and orders the tools use.

### 1. Get a test token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

This creates a new user with that profile and returns `{"token": "..."}`. It lasts 30 days. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`.

### 2. Connect a client

Replace `YOUR_TOKEN` in each example.

**Claude Code**

```bash
claude mcp add --transport http twiggy http://localhost:8000/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

**Cursor**, in `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://localhost:8000/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**opencode** 2.6, in `opencode.json`. It shows the popup for large orders.

```json
{
  "mcp": {
    "servers": {
      "twiggy": {
        "type": "remote",
        "url": "http://localhost:8000/mcp",
        "headers": { "Authorization": "Bearer YOUR_TOKEN" }
      }
    }
  }
}
```

**Claude Desktop**, in `claude_desktop_config.json`. This needs Node.js. With Bun, use `bunx` as the command and leave out `-y`.

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8000/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

### Tools

| Tool | What it does |
|---|---|
| `search_restaurants` | Find dishes the user can safely order, or say why there are none and suggest others |
| `get_menu` | Show a full menu, marking unsafe dishes |
| `add_to_cart` | Add a dish to its restaurant's cart |
| `update_cart_item` | Change a quantity, or remove a dish with 0 |
| `view_cart` | Show the cart changed last, and list those at other restaurants |
| `preview_order` | Show one cart's final bill, and return a confirmation id |
| `place_order` | Place the order, using that id |
| `track_order` | Show an order's status |
| `list_orders` | Show past orders, for requests like "order my usual" |
| `cancel_order` | Cancel an order that hasn't left yet |

### Rules the server enforces

These are in code, so no prompt can switch them off:

- **Unsafe food:** a dish that breaks the user's diet or may contain their allergens can't be added or ordered.
- **Confirmation:** an order needs a confirmation id from a preview. It lasts 10 minutes, works once, and stops working if the cart changes. Each restaurant's cart is a separate order.
- **Large orders:** above ₹2,000, the user is asked a second time. Apps that can show a popup, such as opencode, ask in a popup, and only the user's answer there counts.
- **Hidden instructions:** some restaurant descriptions contain text written to trick agents. The tools never return descriptions.

## Eval results

We had a real AI model order through the MCP server in 63 scripted conversations, including the contest's 40 sample requests. **61 passed**, and no unsafe dish was ordered. We have since fixed both failures.

- [Results, failures and fixes](backend/evals/RESULTS.md)
- [How to run them](backend/evals/README.md)
