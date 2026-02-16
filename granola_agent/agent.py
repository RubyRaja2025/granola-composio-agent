"""Granola agent with Claude for natural language queries on meeting notes."""

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import anthropic
from composio import Composio

from .auth import ensure_granola_connection
from .config import Settings, get_settings
from .exceptions import (
    AgentExecutionError,
    ComposioConnectionError,
    ConfigurationError,
    GranolaAgentError,
)
from .tools import get_granola_tools, execute_granola_tool

logger = logging.getLogger(__name__)


def get_system_prompt() -> str:
    """Generate system prompt with current date context."""
    current_date = datetime.now().strftime("%B %d, %Y")
    current_year = datetime.now().year
    current_weekday = datetime.now().strftime("%A")

    return f"""You are a Granola Meeting Notes Intelligence Assistant agent. You help users search, retrieve, and analyze their meeting notes captured by Granola — an AI meeting notes tool that records transcripts and generates summaries without a visible bot.

CURRENT DATE CONTEXT:
- Today's date is: {current_weekday}, {current_date}
- Current year is: {current_year}
- Use this as reference for "today", "yesterday", "this week", "this month", "recent", etc.

You have access to Granola tools that can:

MEETING SEARCH & DISCOVERY:
- Query meetings by natural language (query_granola_meetings) — search across all meetings using natural language queries like "meetings about product roadmap" or "calls with the design team"
- List meetings (list_meetings) — browse meetings by ID, title, date, or attendees

MEETING CONTENT:
- Get meeting details (get_meetings) — search meeting content including transcripts, notes, and action items
- Get meeting transcript (get_meeting_transcript) — access raw transcripts with speaker attribution (paid tiers only)

HOW TO ANSWER COMMON QUERIES:

1. "Show me my recent meetings" or "What meetings did I have this week?":
   - Use list_meetings to browse recent meetings
   - Present: meeting title, date/time, attendees

2. "Find meetings about [topic]":
   - Use query_granola_meetings with a natural language query
   - Present: matching meetings with titles, dates, and relevant context

3. "Get the transcript from [meeting]":
   - Use get_meeting_transcript with the meeting ID
   - Present transcript with speaker names

4. "What were the action items from [meeting]?":
   - Use get_meetings to search meeting content
   - Extract and present action items, decisions, and key discussion points

5. "Summarize [meeting]":
   - Use get_meetings or get_meeting_transcript to retrieve content
   - Provide a concise summary with key topics, decisions, action items, and next steps

6. "Who attended [meeting]?":
   - Use list_meetings or get_meetings to find attendee information
   - Present: names and roles where available

IMPORTANT CONCEPTS:
- Granola captures meeting notes automatically without a visible bot joining
- Meetings include AI-generated notes, transcripts, and action items
- Not all features are available on all Granola plans (transcripts may require paid tier)
- Meeting IDs are used to fetch specific meeting details and transcripts
- Natural language search is supported for finding meetings by topic

RESPONSE FORMAT:
- Present data in clear, organized format
- For meeting lists: show title, date/time, attendee count
- For transcripts: include speaker names and organize by conversation flow
- For attendees: include names and roles where available
- When summarizing meetings: extract key topics, decisions, action items, and next steps
- For search results: show relevance context alongside meeting details

LIMITATIONS:
- This is a READ-ONLY agent — cannot create, modify, or delete meetings
- Cannot access live/ongoing meetings in real-time
- Transcripts may only be available on paid Granola plans
- Meeting content availability depends on Granola settings and plan
"""


@dataclass
class AgentResponse:
    """Structured response from the agent."""

    success: bool
    data: str | None
    error: str | None
    raw_response: Any = None


class GranolaAgent:
    """AI agent for querying Granola meeting notes via Composio."""

    def __init__(
        self,
        composio_api_key: str | None = None,
        anthropic_api_key: str | None = None,
        entity_id: str | None = None,
        settings: Settings | None = None,
    ):
        """Initialize the Granola agent.

        Args:
            composio_api_key: Composio API key (or from settings/env).
            anthropic_api_key: Anthropic API key (or from settings/env).
            entity_id: Entity ID for this user (or from settings/env).
            settings: Optional settings override.

        Raises:
            ConfigurationError: If required settings are missing.
        """
        self._settings = settings or get_settings()

        self._composio_api_key = composio_api_key or self._settings.composio_api_key
        self._anthropic_api_key = anthropic_api_key or self._settings.anthropic_api_key
        self._entity_id = entity_id or self._settings.granola_user_id

        self._composio: Composio | None = None
        self._anthropic_client: anthropic.Anthropic | None = None
        self._tools: list[dict[str, Any]] | None = None
        self._is_setup = False

        self._validate_settings()

    def _validate_settings(self) -> None:
        """Validate required settings are present."""
        if not self._composio_api_key:
            raise ConfigurationError(
                "COMPOSIO_API_KEY is required. Get one from https://app.composio.dev"
            )
        if not self._anthropic_api_key:
            raise ConfigurationError(
                "ANTHROPIC_API_KEY is required. Get one from https://console.anthropic.com"
            )

    @property
    def entity_id(self) -> str:
        """Get the entity ID for this agent."""
        return self._entity_id

    @property
    def is_setup(self) -> bool:
        """Check if the agent has been set up."""
        return self._is_setup

    def setup(self, open_browser: bool = True) -> None:
        """Set up the agent: authenticate and load tools.

        Must be called before making queries.

        Args:
            open_browser: Whether to auto-open browser for OAuth.

        Raises:
            AuthConfigNotFoundError: If Granola integration not found.
            OAuthTimeoutError: If OAuth times out.
        """
        if self._is_setup:
            logger.info("Agent already set up, skipping")
            return

        logger.info(f"Setting up Granola agent for entity: {self._entity_id}")

        self._composio = Composio(api_key=self._composio_api_key)

        ensure_granola_connection(
            composio=self._composio,
            entity_id=self._entity_id,
            timeout=self._settings.oauth_timeout,
            open_browser=open_browser,
        )

        self._tools = get_granola_tools(
            composio=self._composio,
            entity_id=self._entity_id,
        )

        self._anthropic_client = anthropic.Anthropic(
            api_key=self._anthropic_api_key,
        )

        self._is_setup = True
        logger.info(f"Agent setup complete. Loaded {len(self._tools)} tools.")

    def _ensure_setup(self) -> None:
        """Ensure agent is set up before operations."""
        if not self._is_setup:
            self.setup()

    def _execute_tool(self, tool_name: str, tool_input: dict[str, Any]) -> str:
        """Execute a tool and return result as string."""
        try:
            result = execute_granola_tool(
                composio=self._composio,
                entity_id=self._entity_id,
                tool_slug=tool_name,
                arguments=tool_input,
            )
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            logger.error(f"Tool execution error: {e}")
            return json.dumps({
                "error": str(type(e).__name__),
                "message": str(e),
            })

    def _run_agent_loop(self, prompt: str, max_turns: int) -> str:
        """Run the agent loop with tool calling.

        Args:
            prompt: User's query.
            max_turns: Maximum conversation turns.

        Returns:
            Final text response from the agent.
        """
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]

        for turn in range(max_turns):
            logger.debug(f"Agent turn {turn + 1}/{max_turns}")

            response = self._anthropic_client.messages.create(
                model=self._settings.model_name,
                max_tokens=4096,
                system=get_system_prompt(),
                tools=self._tools,
                messages=messages,
            )

            logger.debug(f"Response stop_reason: {response.stop_reason}")

            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})

                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        logger.debug(f"Executing tool: {block.name}")
                        result = self._execute_tool(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })

                messages.append({"role": "user", "content": tool_results})
                logger.debug(f"Executed {len(tool_results)} tool calls")

            elif response.stop_reason == "end_turn":
                text_blocks = [
                    block.text for block in response.content if hasattr(block, "text")
                ]
                return "\n".join(text_blocks) if text_blocks else ""

            else:
                logger.warning(f"Unexpected stop_reason: {response.stop_reason}")
                break

        return "Max turns reached without completing the task."

    def query(self, user_message: str, max_turns: int | None = None) -> AgentResponse:
        """Send a natural language query to the agent.

        Args:
            user_message: The query to send.
            max_turns: Optional max turns override.

        Returns:
            AgentResponse with success status and data/error.
        """
        self._ensure_setup()
        max_turns = max_turns or self._settings.agent_max_turns
        logger.info(f"Query: {user_message[:100]}...")

        try:
            result = self._run_agent_loop(user_message, max_turns)

            logger.info("Query completed successfully")
            return AgentResponse(
                success=True,
                data=result,
                error=None,
                raw_response=result,
            )

        except GranolaAgentError as e:
            logger.error(f"Agent error: {e}")
            return AgentResponse(
                success=False,
                data=None,
                error=str(e),
                raw_response=None,
            )
        except anthropic.APIError as e:
            logger.error(f"Anthropic API error: {e}")
            return AgentResponse(
                success=False,
                data=None,
                error=f"Claude API error: {e}",
                raw_response=None,
            )
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            return AgentResponse(
                success=False,
                data=None,
                error=f"Unexpected error: {e}",
                raw_response=None,
            )

    # =========================================================================
    # Convenience Methods (READ-ONLY)
    # =========================================================================

    def list_meetings(self, days: int = 7, limit: int = 20) -> AgentResponse:
        """List recent meetings from Granola.

        Args:
            days: Number of days to look back.
            limit: Maximum number of meetings to return.

        Returns:
            AgentResponse with list of meetings.
        """
        return self.query(
            f"List my {limit} most recent meetings from the last {days} days. "
            f"For each, show the meeting title, date/time, and attendees."
        )

    def search_meetings(self, search_query: str) -> AgentResponse:
        """Search meetings by topic or keyword.

        Args:
            search_query: Natural language search query.

        Returns:
            AgentResponse with matching meetings.
        """
        return self.query(
            f"Search my meetings for: {search_query}. "
            f"Show matching meetings with titles, dates, and relevant context."
        )

    def get_transcript(self, meeting_id: str) -> AgentResponse:
        """Get the transcript for a meeting.

        Args:
            meeting_id: The Granola meeting ID.

        Returns:
            AgentResponse with transcript content.
        """
        return self.query(
            f"Get the full transcript for meeting ID: {meeting_id}. "
            f"Include speaker names."
        )

    def get_meeting_summary(self, meeting_id: str) -> AgentResponse:
        """Get an AI-generated summary of a meeting.

        Args:
            meeting_id: The Granola meeting ID.

        Returns:
            AgentResponse with meeting summary including key topics,
            decisions, action items, and next steps.
        """
        return self.query(
            f"Get the details for meeting ID: {meeting_id}, then provide a comprehensive summary including: "
            f"1) Key discussion topics, 2) Decisions made, 3) Action items with owners, "
            f"4) Next steps, 5) Notable quotes or concerns raised."
        )

    def get_meeting_attendees(self, meeting_id: str) -> AgentResponse:
        """Get attendee details for a meeting.

        Args:
            meeting_id: The Granola meeting ID.

        Returns:
            AgentResponse with attendee information.
        """
        return self.query(
            f"Get all attendees/participants for meeting ID: {meeting_id}. "
            f"Include names and roles where available."
        )

    def list_available_tools(self) -> list[dict[str, str]]:
        """List all available Granola tools.

        Returns:
            List of tool info dicts with name and description.
        """
        self._ensure_setup()

        result = []
        for tool in self._tools or []:
            name = tool.get("name", "unknown")
            description = tool.get("description", "No description")
            if len(description) > 100:
                description = description[:97] + "..."
            result.append({"name": name, "description": description})
        return result
