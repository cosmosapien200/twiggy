from mcp import Client


class Refused(Exception):
    """A tool answered with an error. The text is what the agent sees."""


class Agent:
    """Calls the tools like a real MCP client, over HTTP with a token."""

    def __init__(self, client: Client) -> None:
        self.client = client

    async def __call__(self, tool: str, **arguments) -> dict:
        result = await self.client.call_tool(tool, arguments)
        if result.is_error:
            raise Refused(result.content[0].text)
        return result.structured_content
