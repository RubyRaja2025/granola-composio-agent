"""Granola Agent - AI agent for querying Granola meeting notes via Composio.

This agent provides READ-ONLY access to:
- Meeting notes and summaries
- Meeting transcripts (speaker-attributed, paid tiers)
- Attendee/participant details
- Natural language meeting search
- Action items, decisions, and key discussion points

Requires Granola account with Composio OAuth configured.
"""

from .agent import GranolaAgent, AgentResponse
from .auth import GranolaAuthManager, ensure_granola_connection
from .tools import get_granola_tools, execute_granola_tool
from .config import Settings, get_settings
from .exceptions import (
    GranolaAgentError,
    ConfigurationError,
    AuthConfigNotFoundError,
    OAuthTimeoutError,
    ConnectionExpiredError,
    ComposioConnectionError,
    GranolaAPIError,
    RateLimitError,
    NoMeetingsFoundError,
    AgentExecutionError,
)

__all__ = [
    # Agent
    "GranolaAgent",
    "AgentResponse",
    # Auth
    "GranolaAuthManager",
    "ensure_granola_connection",
    # Tools
    "get_granola_tools",
    "execute_granola_tool",
    # Config
    "Settings",
    "get_settings",
    # Exceptions
    "GranolaAgentError",
    "ConfigurationError",
    "AuthConfigNotFoundError",
    "OAuthTimeoutError",
    "ConnectionExpiredError",
    "ComposioConnectionError",
    "GranolaAPIError",
    "RateLimitError",
    "NoMeetingsFoundError",
    "AgentExecutionError",
]

__version__ = "0.1.0"
