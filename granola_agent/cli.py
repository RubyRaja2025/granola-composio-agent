"""Interactive CLI for the Granola agent."""

import sys

from dotenv import load_dotenv

try:
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.panel import Panel

    console = Console()
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False


def print_styled(text: str, style: str = "default") -> None:
    """Print with optional styling."""
    if RICH_AVAILABLE:
        if style == "header":
            console.print(Panel(text, style="bold cyan"))
        elif style == "success":
            console.print(f"[green]{text}[/green]")
        elif style == "error":
            console.print(f"[red]{text}[/red]")
        elif style == "info":
            console.print(f"[blue]{text}[/blue]")
        elif style == "warning":
            console.print(f"[yellow]{text}[/yellow]")
        elif style == "markdown":
            console.print(Markdown(text))
        else:
            console.print(text)
    else:
        print(text)


def print_help() -> None:
    """Print help information."""
    help_text = """
Commands:
  help           - Show this help message
  tools          - List available Granola tools
  meetings       - List recent meetings
  quit/exit/q    - Exit the CLI

Example queries:
  "Show me my recent meetings"
  "Find meetings about product roadmap"
  "Get the transcript from yesterday's standup"
  "What were the action items from Monday's meeting?"
  "Summarize the design review meeting"
  "Who attended the sprint planning?"
"""
    print_styled(help_text, "info")


def print_welcome() -> None:
    """Print welcome message."""
    welcome = """
Granola Meeting Notes Assistant
=================================
Query your Granola meeting notes, transcripts,
and summaries using natural language.

Type 'help' for commands, 'quit' to exit.
"""
    print_styled(welcome, "header")


def main() -> None:
    """Interactive CLI entry point."""
    load_dotenv()

    from .agent import GranolaAgent
    from .exceptions import ConfigurationError, GranolaAgentError

    print_welcome()

    try:
        print_styled("Initializing agent...", "info")
        agent = GranolaAgent()
    except ConfigurationError as e:
        print_styled(f"Configuration Error: {e}", "error")
        print_styled("\nPlease check your .env file has:", "info")
        print_styled("  COMPOSIO_API_KEY=...", "info")
        print_styled("  ANTHROPIC_API_KEY=...", "info")
        sys.exit(1)

    try:
        agent.setup()
        print_styled("\nAgent ready! You can now query your Granola data.\n", "success")
    except GranolaAgentError as e:
        print_styled(f"Setup Error: {e}", "error")
        sys.exit(1)

    while True:
        try:
            if RICH_AVAILABLE:
                query = console.input("[bold cyan]You:[/bold cyan] ").strip()
            else:
                query = input("You: ").strip()

            if not query:
                continue

            if query.lower() in ("quit", "exit", "q"):
                print_styled("Goodbye!", "info")
                break

            if query.lower() == "help":
                print_help()
                continue

            if query.lower() == "tools":
                tools = agent.list_available_tools()
                if tools:
                    print_styled(f"\nAvailable Tools ({len(tools)}):", "info")
                    for tool in tools:
                        print_styled(f"  - {tool['name']}: {tool['description']}", "default")
                else:
                    print_styled("No tools available.", "warning")
                print()
                continue

            if query.lower() == "meetings":
                query = "List my recent meetings"

            print_styled("Thinking...", "info")
            response = agent.query(query)

            print()
            if response.success:
                print_styled("Assistant:", "success")
                if response.data:
                    print_styled(response.data, "markdown" if RICH_AVAILABLE else "default")
                else:
                    print_styled("No data returned.", "warning")
            else:
                print_styled(f"Error: {response.error}", "error")
            print()

        except KeyboardInterrupt:
            print_styled("\nGoodbye!", "info")
            break
        except EOFError:
            print_styled("\nGoodbye!", "info")
            break
        except Exception as e:
            print_styled(f"Error: {e}", "error")
            print()


if __name__ == "__main__":
    main()
