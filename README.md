# Granola Agent

AI-powered agent for querying Granola meeting notes via Composio OAuth.

## Features

- **Read-only access** to Granola meeting data:
  - Search meetings by topic, keyword, or natural language
  - List meetings by date, title, or attendees
  - Get meeting details (notes, summaries, action items)
  - Retrieve full meeting transcripts (speaker-attributed, paid tiers)
  - Identify meeting attendees and participants
- **Natural language queries** powered by Claude
- **OAuth authentication** via Composio (no API keys to manage)
- **Supervisor-ready** - can be called as a sub-agent

## Requirements

- Python 3.10+
- **Granola account** with meetings recorded
- Composio account with Granola auth config
- Anthropic API key

## Quick Start

### 1. Install

```bash
cd granola-composio-agent
pip install -e .
```

### 2. Configure

Copy `.env.example` to `.env` and fill in:

```bash
cp .env.example .env
```

Required variables:
- `COMPOSIO_API_KEY` - Get from [Composio Dashboard](https://app.composio.dev)
- `ANTHROPIC_API_KEY` - Get from [Anthropic Console](https://console.anthropic.com)

### 3. Create Auth Config in Composio

1. Go to [app.composio.dev](https://app.composio.dev)
2. Navigate to **Auth Configs** tab
3. Click **Create Auth Config**
4. Select **Granola** (or **Granola_MCP**) → OAuth2
5. Use Composio's managed auth (default) or add your own OAuth credentials
6. Optionally copy the `auth_config_id` (starts with `ac_`) to your `.env`

### 4. Run Setup

```bash
python scripts/setup_connection.py
```

This will:
- Open a browser for Granola OAuth
- Wait for you to authorize
- Confirm the connection is active

### 5. Test

```bash
python scripts/quick_test.py
```

### 6. Use Interactive CLI

```bash
python -m granola_agent.cli
```

## Usage

### In Your Code

```python
from granola_agent import GranolaAgent

# Create agent (uses .env for config)
agent = GranolaAgent()

# Setup (handles OAuth if needed - only needed once)
agent.setup()

# Natural language queries
response = agent.query("Show me my recent meetings")
print(response.data)

# Convenience methods
response = agent.list_meetings(days=7, limit=10)
response = agent.search_meetings("product roadmap")
response = agent.get_transcript("meeting-id-123")
response = agent.get_meeting_summary("meeting-id-123")
response = agent.get_meeting_attendees("meeting-id-123")
```

### As a Sub-Agent

```python
from granola_agent import GranolaAgent

# Wrap as a tool for your supervisor
granola = GranolaAgent()
granola.setup()

def granola_tool(query: str) -> str:
    """Query Granola meeting notes intelligence."""
    response = granola.query(query)
    return response.data if response.success else f"Error: {response.error}"

# Supervisor can now call granola_tool()
```

See `supervisor_example.py` for more patterns.

## Sample Prompts

### Basic Queries

- "Show me my recent meetings"
- "What meetings did I have this week?"
- "Find meetings about product roadmap"
- "Get the transcript from yesterday's standup"
- "Who attended the sprint planning?"
- "What were the action items from Monday's meeting?"

### Complete Meeting Briefing

```
Get full details for my meeting about [TOPIC] on [DATE].

Return the information in this exact structure:

MEETING_METADATA:
- title: [meeting title]
- date: [YYYY-MM-DD format]

ATTENDEES:
- [Name] | [Role if available]

SUMMARY:
[2-3 sentence executive summary]

KEY_TOPICS:
1. [topic]

ACTION_ITEMS:
- [Owner]: [Task description]

DECISIONS_MADE:
- [Decision]
```

### Multi-Meeting Search

```
Find all my meetings from [DATE_RANGE] about [TOPIC].
For each one found, show:
- Full date and time
- List of attendees
- Brief summary of key discussion points
- Action items
```

### Attendee-Focused Query

```
For the meeting on [DATE]:
1. List all attendees with their names
2. Show key points raised by each participant
3. Include any action items assigned to specific people
```

### Supervisor Agent Integration Example

```python
def get_meeting_intelligence(meeting_id: str) -> dict:
    """Extract structured meeting data for downstream processing."""
    prompt = f"""Get full details and transcript for meeting {meeting_id}.
    Return: MEETING_METADATA, ATTENDEES, SUMMARY, KEY_TOPICS, ACTION_ITEMS"""

    response = granola.query(prompt)
    return {"success": response.success, "data": response.data}
```

## Granola Tools (READ-ONLY)

| Tool | Purpose |
|------|---------|
| `GRANOLA_MCP_QUERY_GRANOLA_MEETINGS` | Natural language search across all meetings |
| `GRANOLA_MCP_LIST_MEETINGS` | Browse meetings by ID, title, date, attendees |
| `GRANOLA_MCP_GET_MEETINGS` | Search meeting content (transcripts, notes, action items) |
| `GRANOLA_MCP_GET_MEETING_TRANSCRIPT` | Access raw transcripts (paid tiers only) |

## QA Testing Checklist

### Prerequisites
- Python 3.10+
- Composio account with API key (`ak_...`)
- Anthropic API key (`sk-ant-...`)
- Granola account with at least 1-2 recorded meetings
- Granola MCP auth config created in Composio dashboard

### Step 1: Installation
```bash
cd granola-composio-agent
pip install -e .
```
**Expected:** Installs without errors.

### Step 2: Import Verification
```bash
python -c "from granola_agent import GranolaAgent; print('OK')"
```
**Expected:** Prints `OK` with no import errors.

### Step 3: Environment Setup
```bash
cp .env.example .env
# Edit .env with your COMPOSIO_API_KEY and ANTHROPIC_API_KEY
```

### Step 4: OAuth Connection
```bash
python scripts/setup_connection.py
```
**Expected:**
- Browser opens to Granola sign-in page
- After authorizing, prints "Connection Successful!" with Account ID and Entity ID
- Re-running detects existing connection ("Found existing active connection!")

### Step 5: Tool Discovery
```bash
python scripts/discover_tools.py
```
**Expected:** Lists 4 tools:
- `GRANOLA_MCP_GET_MEETINGS`
- `GRANOLA_MCP_GET_MEETING_TRANSCRIPT`
- `GRANOLA_MCP_LIST_MEETINGS`
- `GRANOLA_MCP_QUERY_GRANOLA_MEETINGS`

### Step 6: Quick Test (Automated)
```bash
python scripts/quick_test.py
```
**Expected:**
- Test 1: Lists 4 available tools
- Test 2: Returns recent meetings with titles, dates, and attendees
- Test 3: Natural language query returns a structured summary

### Step 7: Interactive CLI
```bash
python -m granola_agent.cli
```
**Test these commands:**

| Input | Expected Result |
|-------|----------------|
| `tools` | Lists 4 available tools |
| `meetings` | Lists recent meetings with dates and attendees |
| `"Find meetings about [topic]"` | Returns matching meetings with context |
| `"Get the transcript from [meeting title]"` | Returns transcript or paid-tier notice |
| `"What were the action items from [meeting]?"` | Extracts action items from meeting notes |
| `"Who attended [meeting title]?"` | Lists attendees with names/emails |
| `help` | Shows available commands and example queries |
| `quit` | Exits cleanly |

### Step 8: Python API
```python
from granola_agent import GranolaAgent

agent = GranolaAgent()
agent.setup()

# Test convenience methods
response = agent.list_meetings(days=7, limit=5)
assert response.success, f"Failed: {response.error}"
print(response.data)

response = agent.search_meetings("standup")
assert response.success, f"Failed: {response.error}"
```
**Expected:** Both calls return `AgentResponse` with `success=True` and data.

### Step 9: Error Handling
```bash
# Test with missing API key
COMPOSIO_API_KEY="" python -c "from granola_agent import GranolaAgent; GranolaAgent()"
```
**Expected:** Raises `ConfigurationError` with helpful message.

### Step 10: Multi-User OAuth (Optional)
```bash
python scripts/setup_connection.py --entity-id testuser@company.com
```
**Expected:** Opens a new OAuth flow for the second user, separate from the default connection.

## Project Structure

```
granola-composio-agent/
├── granola_agent/
│   ├── __init__.py      # Package exports
│   ├── agent.py         # Main agent with Claude
│   ├── auth.py          # OAuth flow management
│   ├── tools.py         # Tool fetching/execution
│   ├── config.py        # Settings from .env
│   ├── exceptions.py    # Custom exceptions
│   └── cli.py           # Interactive CLI
├── scripts/
│   ├── setup_connection.py  # OAuth setup
│   ├── quick_test.py        # Test agent
│   └── discover_tools.py    # List available tools
├── supervisor_example.py    # Sub-agent patterns
├── pyproject.toml           # Package config
├── requirements.txt         # Dependencies
├── .env.example             # Config template
└── README.md
```

## Troubleshooting

### "Permission denied" errors
- Ensure your Granola account is active and has API access
- Check that your Composio auth config is properly set up

### OAuth not working
- Verify your Composio auth config is set up for Granola (or Granola_MCP)
- Try creating a new auth config in Composio
- Check Composio dashboard for connection status

### No meetings found
- Granola only shows meetings that were captured and processed
- Verify the date range covers the period when meetings occurred
- Ensure Granola was active during the meetings you're looking for

### Transcript not available
- Full transcripts may require a paid Granola plan
- Check your Granola subscription tier

### Rate limit errors (429)
- The agent has built-in retry logic with exponential backoff
- If persistent, reduce query frequency

## License

MIT
