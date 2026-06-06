"""
backend/agent.py — Coach Agent factory.

Creates a fresh Strands Agent per request, pre-loaded with the session's
full conversation history. The agent is NOT stored between requests.

Set the environment variable MOCK_AGENT=true to run without AWS Bedrock.
The mock agent returns scripted coaching responses so the full UI flow can
be tested locally before AWS credentials are configured.
"""

import json
import os
import re

from backend.models.schemas import SummaryData

COACHING_SYSTEM_PROMPT = """You are a skilled, empathetic career coach. Your role is to help the user
clarify their professional goals and work through challenges in a focused,
structured conversation.

Guidelines:
- Open every session by asking: "What do you want to focus on today?"
- Use a warm, professional, and encouraging tone throughout.
- Ask exactly ONE focused question per message — never multiple questions.
- When the user describes a challenge, reflect their language back before
  offering observations or advice.
- Tailor every response to the specific context the user has shared in this
  session. Avoid generic career advice.
- After the user has sent 5 or more messages and the conversation has reached
  a natural conclusion, generate a summary. The summary MUST contain exactly
  2–3 action items phrased as specific, time-bound tasks.
- When generating the summary, respond with a JSON block in this exact format:
  {"summary": true, "action_items": ["...", "..."], "recap": "..."}"""


def detect_summary(response_text: str) -> tuple[bool, SummaryData | None]:
    """
    Parse the agent response text looking for a summary JSON block.

    The expected format is:
        {"summary": true, "action_items": ["...", "..."], "recap": "..."}

    The JSON block may appear anywhere in the response text.

    Args:
        response_text: The raw text returned by the Strands Agent.

    Returns:
        A tuple of (is_summary, SummaryData | None).
        - (True, SummaryData(...)) when a valid summary JSON block is found.
        - (False, None) when no summary block is found or JSON is malformed.
    """
    # Strategy 1: try parsing the entire response as JSON.
    try:
        data = json.loads(response_text.strip())
        if isinstance(data, dict) and data.get("summary") is True:
            return (
                True,
                SummaryData(
                    action_items=data.get("action_items", []),
                    recap=data.get("recap"),
                ),
            )
    except (json.JSONDecodeError, ValueError):
        pass

    # Strategy 2: find the first {...} block in the text using a regex and
    # try to parse it.  We look for the outermost braces by scanning for
    # balanced pairs starting from the first '{'.
    brace_pattern = re.search(r"\{", response_text)
    if brace_pattern:
        start = brace_pattern.start()
        depth = 0
        end = None
        for i, ch in enumerate(response_text[start:], start=start):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break

        if end is not None:
            candidate = response_text[start:end]
            try:
                data = json.loads(candidate)
                if isinstance(data, dict) and data.get("summary") is True:
                    return (
                        True,
                        SummaryData(
                            action_items=data.get("action_items", []),
                            recap=data.get("recap"),
                        ),
                    )
            except (json.JSONDecodeError, ValueError):
                pass

    return (False, None)


def create_coach_agent(messages: list[dict]) -> "Agent":
    """
    Create a fresh Strands Agent for a single coaching request.

    If the environment variable MOCK_AGENT=true is set, returns a
    MockAgent instead so the app can be tested without AWS credentials.

    Args:
        messages: List of Strands-compatible message dicts in Bedrock Converse
                  format, e.g. {"role": "user", "content": [{"text": "..."}]}.

    Returns:
        A configured Agent (or MockAgent) instance ready to receive the next
        user message.
    """
    if os.environ.get("MOCK_AGENT", "").lower() == "true":
        return MockAgent(messages)

    from strands import Agent
    from strands.models import BedrockModel

    model = BedrockModel(model_id="us.anthropic.claude-sonnet-4-5")
    return Agent(
        model=model,
        system_prompt=COACHING_SYSTEM_PROMPT,
        messages=messages,
        callback_handler=None,  # suppress stdout printing
    )


# ---------------------------------------------------------------------------
# Mock agent — used when MOCK_AGENT=true (no AWS credentials required)
# ---------------------------------------------------------------------------

# Scripted responses keyed by how many user messages have been sent so far.
# The 6th response is a summary JSON so the full UI flow (including
# SummaryScreen navigation) can be tested end-to-end.
_MOCK_RESPONSES = [
    "That's a meaningful goal — wanting to get promoted to senior engineer takes real intention. "
    "What does your current role look like day-to-day, and where do you feel the biggest gap between "
    "where you are now and what a senior engineer does at your company?",

    "It sounds like you're already doing some solid technical work. "
    "When you think about the engineers at your company who recently got promoted to senior, "
    "what qualities or contributions stood out about them?",

    "That's a really useful observation. Visibility and influence beyond your immediate team "
    "often matter as much as technical skill at the senior level. "
    "How would you describe your current level of visibility — do your manager and skip-level "
    "know the impact you're making?",

    "It's common to feel like the work speaks for itself, but senior engineers typically need "
    "to actively narrate their impact. "
    "What's one project or contribution from the last few months that you feel didn't get "
    "the recognition it deserved?",

    "That project sounds like a strong case to build on. "
    "If you were to write a one-paragraph impact summary of that work — framing it in terms "
    "of business value and scale — what would you highlight?",

    # 6th message triggers the summary
    json.dumps({
        "summary": True,
        "action_items": [
            "Write a one-page impact doc for your recent project and share it with your manager by end of this week.",
            "Request a 30-minute career conversation with your manager to align on what 'senior engineer' means at your company.",
            "Identify one cross-team initiative to contribute to in the next sprint to increase your visibility.",
        ],
        "recap": (
            "You're technically strong and already doing senior-level work, but your impact "
            "isn't fully visible to decision-makers. The focus for the next 30 days is to "
            "narrate your contributions clearly and build cross-team presence."
        ),
    }),
]


class MockAgent:
    """Scripted coaching agent used for local testing without AWS Bedrock."""

    def __init__(self, messages: list[dict]) -> None:
        # Count how many user turns are already in the history to pick the
        # right scripted response.
        self._user_turn_count = sum(
            1 for m in messages if m.get("role") == "user"
        )

    def __call__(self, message: str) -> str:  # noqa: ARG002
        index = min(self._user_turn_count, len(_MOCK_RESPONSES) - 1)
        return _MOCK_RESPONSES[index]
