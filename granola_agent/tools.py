"""Tool fetching and execution for Granola via Composio."""

import json
import logging
from typing import Any

from composio import Composio
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .exceptions import (
    ComposioConnectionError,
    GranolaAPIError,
    RateLimitError,
)

logger = logging.getLogger(__name__)

GRANOLA_APP_NAME = "granola_mcp"
GRANOLA_TOOLKIT_VERSION = "20260206_00"

# Fallback app names to try if primary doesn't work
_APP_NAME_VARIANTS = ["granola_mcp", "granola"]

# Expected Granola tools from the Composio Granola_MCP toolkit
EXPECTED_GRANOLA_TOOLS = [
    "GRANOLA_MCP_QUERY_GRANOLA_MEETINGS",
    "GRANOLA_MCP_LIST_MEETINGS",
    "GRANOLA_MCP_GET_MEETINGS",
    "GRANOLA_MCP_GET_MEETING_TRANSCRIPT",
]


def _get_v3_client():
    """Get the composio_client (v3 SDK) if available."""
    try:
        from composio_client import Composio as ComposioV3
        return ComposioV3
    except ImportError:
        return None


def _extract_tool_list(tools: Any) -> list:
    """Extract tool list from various response formats."""
    if hasattr(tools, "items"):
        return tools.items
    elif hasattr(tools, "data"):
        return tools.data
    elif isinstance(tools, list):
        return tools
    else:
        return list(tools) if hasattr(tools, "__iter__") else []


def _get_tool_name(tool: Any) -> str:
    """Extract tool name from various formats."""
    if isinstance(tool, dict):
        # Prefer slug (e.g. GRANOLA_MCP_LIST_MEETINGS) over display name
        slug = tool.get("slug", "")
        if slug:
            return slug
        if "function" in tool and isinstance(tool["function"], dict):
            return tool["function"].get("name", "")
        return tool.get("name", "")
    elif hasattr(tool, "slug") and tool.slug:
        return tool.slug
    elif hasattr(tool, "name"):
        return tool.name
    return str(tool)


def _tool_to_anthropic(tool: Any) -> dict[str, Any]:
    """Convert a single tool to Anthropic format."""
    if isinstance(tool, dict):
        if "function" in tool and isinstance(tool["function"], dict):
            func = tool["function"]
            return {
                "name": func.get("name", "unknown"),
                "description": func.get("description", ""),
                "input_schema": func.get("parameters", {"type": "object", "properties": {}}),
            }
        return _convert_to_anthropic_format(tool)
    elif hasattr(tool, "model_dump"):
        return _convert_to_anthropic_format(tool.model_dump())
    elif hasattr(tool, "to_dict"):
        return _convert_to_anthropic_format(tool.to_dict())
    elif hasattr(tool, "__dict__"):
        return _convert_to_anthropic_format(tool.__dict__)
    else:
        return {"name": str(tool), "description": "", "input_schema": {"type": "object", "properties": {}}}


def _convert_to_anthropic_format(tool: dict[str, Any]) -> dict[str, Any]:
    """Convert a Composio tool to Anthropic format."""
    # For Anthropic, the tool name must be the slug (used for execution)
    name = tool.get("slug") or tool.get("name") or tool.get("action") or "unknown"
    description = tool.get("description") or tool.get("desc") or ""
    input_schema = tool.get("input_schema") or tool.get("inputSchema") or tool.get("parameters") or {}

    if not isinstance(input_schema, dict):
        input_schema = {"type": "object", "properties": {}}
    if "type" not in input_schema:
        input_schema["type"] = "object"
    if "properties" not in input_schema:
        input_schema["properties"] = {}

    return {
        "name": name,
        "description": description,
        "input_schema": input_schema,
    }


def _fetch_tools_v3(api_key: str) -> list[dict[str, Any]]:
    """Fetch Granola tools using the composio_client (v3) SDK.

    MCP toolkits require specifying toolkit_versions to discover tools.
    """
    ComposioV3 = _get_v3_client()
    if not ComposioV3:
        return []

    try:
        client = ComposioV3(api_key=api_key)
        result = client.tools.list(
            toolkit_slug=GRANOLA_APP_NAME,
            toolkit_versions={GRANOLA_APP_NAME: GRANOLA_TOOLKIT_VERSION},
            limit=50,
        )
        items = result.items if hasattr(result, 'items') else result
        if not items:
            return []

        tools = []
        for item in items:
            if hasattr(item, 'model_dump'):
                tools.append(item.model_dump())
            elif hasattr(item, '__dict__'):
                tools.append(item.__dict__)
            elif isinstance(item, dict):
                tools.append(item)
        return tools

    except Exception as e:
        logger.debug(f"v3 SDK tool fetch failed: {e}")
        return []


def _fetch_tools_http(api_key: str) -> list[dict[str, Any]]:
    """Fetch Granola tools using direct HTTP API call as fallback."""
    try:
        import requests
        headers = {'x-api-key': api_key}
        resp = requests.get(
            'https://backend.composio.dev/api/v3/tools',
            params={
                'toolkit_slug': GRANOLA_APP_NAME,
                'toolkit_versions': json.dumps({GRANOLA_APP_NAME: GRANOLA_TOOLKIT_VERSION}),
                'limit': 50,
            },
            headers=headers,
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            return data.get('items', [])
    except Exception as e:
        logger.debug(f"HTTP tool fetch failed: {e}")
    return []


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(ComposioConnectionError),
    reraise=True,
)
def get_granola_tools(
    composio: Composio,
    entity_id: str,
) -> list[dict[str, Any]]:
    """Fetch Granola tools from Composio.

    Uses the composio_client v3 SDK with toolkit_versions (required for MCP toolkits),
    falling back to direct HTTP if the v3 SDK is unavailable.

    Args:
        composio: Initialized Composio client (used for API key).
        entity_id: Entity ID for tool context.

    Returns:
        List of tool definitions in Anthropic-compatible format.

    Raises:
        ComposioConnectionError: If fetching tools fails.
    """
    try:
        logger.info(f"Fetching Granola tools for entity: {entity_id}")
        api_key = composio.api_key

        # Try v3 SDK first (requires toolkit_versions for MCP toolkits)
        raw_tools = _fetch_tools_v3(api_key)

        # Fallback to HTTP
        if not raw_tools:
            logger.info("v3 SDK returned no tools, trying HTTP fallback")
            raw_tools = _fetch_tools_http(api_key)

        if not raw_tools:
            raise ComposioConnectionError(
                "No Granola tools found. Ensure the Granola MCP auth config "
                "is set up at https://app.composio.dev"
            )

        anthropic_tools = []
        tool_names = []
        for tool in raw_tools:
            name = _get_tool_name(tool)
            if name:
                tool_names.append(name)
            anthropic_tools.append(_tool_to_anthropic(tool))

        logger.info(f"Discovered {len(tool_names)} Granola tools: {tool_names}")
        return anthropic_tools

    except ComposioConnectionError:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch Granola tools: {e}")
        raise ComposioConnectionError(
            f"Failed to fetch Granola tools: {e}",
            cause=e,
        )


def list_available_tools(tools: list[dict[str, Any]]) -> list[dict[str, str]]:
    """List available tools with names and descriptions."""
    result = []
    for tool in tools:
        name = tool.get("name", "unknown")
        description = tool.get("description", "No description")
        if len(description) > 100:
            description = description[:97] + "..."
        result.append({"name": name, "description": description})
    return result


def get_connected_account_id(
    composio: Composio,
    entity_id: str,
) -> str | None:
    """Get the connected account ID for Granola.

    Tries the v3 SDK first (returns ca_ format IDs), then falls back to legacy.

    Args:
        composio: Initialized Composio client.
        entity_id: Entity ID to look up.

    Returns:
        The connected account ID or None.
    """
    # Try v3 SDK first (required for MCP toolkits)
    ComposioV3 = _get_v3_client()
    if ComposioV3:
        try:
            client = ComposioV3(api_key=composio.api_key)
            result = client.connected_accounts.list(user_ids=entity_id)
            items = result.items if hasattr(result, 'items') else result
            for acc in items:
                d = acc.model_dump() if hasattr(acc, 'model_dump') else acc.__dict__
                toolkit = d.get('toolkit', {})
                slug = toolkit.get('slug', '') if isinstance(toolkit, dict) else ''
                status = d.get('status', '')
                if slug.lower() in [v.lower() for v in _APP_NAME_VARIANTS] and status == 'ACTIVE':
                    return d.get('id')
        except Exception as e:
            logger.debug(f"v3 connected account lookup failed: {e}")

    # Fallback to legacy SDK
    try:
        accounts = None

        try:
            result = composio.connected_accounts.list(
                user_ids=[entity_id],
                statuses=["ACTIVE"],
            )
            accounts = result.items if hasattr(result, 'items') else result
        except (TypeError, AttributeError):
            accounts = composio.connected_accounts.get(entity_ids=[entity_id], active=True)

        if not accounts:
            return None

        if not isinstance(accounts, list):
            accounts = [accounts]

        def get_app_name(acc):
            if hasattr(acc, "toolkit") and hasattr(acc.toolkit, "slug"):
                return acc.toolkit.slug
            return getattr(acc, "appName", "") or getattr(acc, "app_name", "")

        for acc in accounts:
            if get_app_name(acc).lower() in [v.lower() for v in _APP_NAME_VARIANTS]:
                return acc.id

        return accounts[0].id if accounts else None

    except Exception as e:
        logger.error(f"Error getting connected account: {e}")
        return None


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((ComposioConnectionError, RateLimitError)),
    reraise=True,
)
def execute_granola_tool(
    composio: Composio,
    entity_id: str,
    tool_slug: str,
    arguments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a Granola tool via Composio.

    Uses the composio_client v3 SDK for execution, falling back to the
    legacy composio SDK if v3 is unavailable.

    Args:
        composio: Initialized Composio client.
        entity_id: Entity ID for execution context.
        tool_slug: Tool name/slug (e.g., "GRANOLA_MCP_LIST_MEETINGS").
        arguments: Tool arguments.

    Returns:
        Tool execution result.

    Raises:
        GranolaAPIError: If tool execution fails.
        RateLimitError: If rate limited.
    """
    try:
        logger.debug(f"Executing tool: {tool_slug} with args: {arguments}")

        connected_account_id = get_connected_account_id(composio, entity_id)
        if not connected_account_id:
            raise GranolaAPIError(
                "No active Granola connection found. Please run setup first.",
                status_code=401,
            )

        result = None

        # Try v3 SDK first
        ComposioV3 = _get_v3_client()
        if ComposioV3:
            try:
                client = ComposioV3(api_key=composio.api_key)
                resp = client.tools.execute(
                    tool_slug,
                    user_id=entity_id,
                    arguments=arguments or {},
                    connected_account_id=connected_account_id,
                    version=GRANOLA_TOOLKIT_VERSION,
                )
                # composio_client returns a response object
                if hasattr(resp, 'model_dump'):
                    result = resp.model_dump()
                elif hasattr(resp, '__dict__'):
                    result = resp.__dict__
                else:
                    result = resp
            except Exception as e:
                logger.debug(f"v3 execute failed, trying legacy: {e}")

        # Fallback to legacy SDK
        if result is None:
            try:
                from composio.client.enums import Action
                try:
                    action = getattr(Action, tool_slug)
                except AttributeError:
                    action = Action(tool_slug)

                result = composio.actions.execute(
                    action=action,
                    entity_id=entity_id,
                    connected_account=connected_account_id,
                    params=arguments or {},
                )
            except Exception as e:
                logger.debug(f"Legacy execute also failed: {e}")
                raise

        if isinstance(result, dict):
            data = result.get("data", result)
            error = result.get("error")
            if error:
                raise GranolaAPIError(f"API Error: {error}")
            return {"success": True, "data": data}
        else:
            return {"success": True, "data": str(result)}

    except GranolaAPIError:
        raise
    except Exception as e:
        error_msg = str(e).lower()

        if "429" in error_msg or "rate limit" in error_msg:
            raise RateLimitError(cause=e)

        if "403" in error_msg or "permission" in error_msg or "forbidden" in error_msg:
            raise GranolaAPIError(
                "Permission denied. Ensure your Granola account has API access enabled.",
                status_code=403,
                cause=e,
            )

        if "404" in error_msg or "not found" in error_msg:
            raise GranolaAPIError(
                f"Resource not found: {tool_slug}",
                status_code=404,
                cause=e,
            )

        if "401" in error_msg or "unauthorized" in error_msg:
            raise GranolaAPIError(
                "Authentication failed. Your Granola connection may have expired. Please reconnect.",
                status_code=401,
                cause=e,
            )

        logger.error(f"Tool execution failed: {e}")
        raise GranolaAPIError(
            f"Failed to execute {tool_slug}: {e}",
            cause=e,
        )
