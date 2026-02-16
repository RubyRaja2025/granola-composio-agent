#!/usr/bin/env python3
"""Example: Using Granola Agent as a sub-agent.

This demonstrates how a supervisor agent (e.g. Ruby AI) can call the Granola agent
for meeting notes intelligence queries.

Usage:
    python supervisor_example.py
"""

import os
import sys

from dotenv import load_dotenv

load_dotenv()


def example_direct_calls():
    """Pattern 1: Direct function calls from supervisor."""
    from granola_agent import GranolaAgent

    print("=" * 60)
    print("Pattern 1: Direct Function Calls")
    print("=" * 60)

    # Create the Granola agent
    granola = GranolaAgent()

    # Setup (handles OAuth if needed)
    print("\nSetting up Granola agent...")
    granola.setup()
    print("Agent ready!\n")

    # Supervisor can now call the agent for meeting-related tasks
    queries = [
        "List my recent meetings",
        "What meetings did I have this week?",
    ]

    for query in queries:
        print(f"\n[Supervisor] Delegating query: '{query}'")
        print("-" * 40)

        response = granola.query(query)

        if response.success:
            print(f"[Granola Agent] {response.data}")
        else:
            print(f"[Granola Agent] Error: {response.error}")


def example_as_tool():
    """Pattern 2: Wrapping agent as a callable tool."""
    from granola_agent import GranolaAgent

    print("\n" + "=" * 60)
    print("Pattern 2: Agent as Tool Wrapper")
    print("=" * 60)

    # Create and setup agent
    granola = GranolaAgent()
    granola.setup()

    # Wrap as a tool function that supervisor can call
    def granola_tool(query: str) -> str:
        """Tool for querying Granola meeting notes intelligence.

        Args:
            query: Natural language query about meetings, transcripts, or attendees.

        Returns:
            String response with meeting intelligence data.
        """
        response = granola.query(query)
        if response.success:
            return response.data or "No data returned"
        else:
            return f"Error: {response.error}"

    # Supervisor can now use this as a tool
    print("\n[Supervisor] Using Granola tool...")

    result = granola_tool("Find meetings about product roadmap from this week")
    print(f"\n[Tool Result]\n{result}")


def example_convenience_methods():
    """Pattern 3: Using convenience methods for common operations."""
    from granola_agent import GranolaAgent

    print("\n" + "=" * 60)
    print("Pattern 3: Convenience Methods")
    print("=" * 60)

    # Create and setup agent
    granola = GranolaAgent()
    granola.setup()

    # Use convenience methods for common operations
    print("\n[Supervisor] Getting list of recent meetings...")
    response = granola.list_meetings(days=7, limit=5)

    if response.success:
        print(f"\n[Result]\n{response.data}")
    else:
        print(f"Error: {response.error}")

    # If you have a specific meeting ID, you can query it directly:
    # response = granola.search_meetings("product roadmap")
    # response = granola.get_transcript("meeting-id-123")
    # response = granola.get_meeting_summary("meeting-id-123")
    # response = granola.get_meeting_attendees("meeting-id-123")


def main():
    """Run all examples."""
    print("\n" + "#" * 60)
    print("# Granola Agent - Supervisor Integration Examples")
    print("#" * 60)

    try:
        # Pattern 1: Direct calls
        example_direct_calls()

        # Pattern 2: As tool
        example_as_tool()

        # Pattern 3: Convenience methods
        example_convenience_methods()

        print("\n" + "=" * 60)
        print("All examples completed!")
        print("=" * 60)

    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
