"""The error that stops the agent. evaluation_manager.py catches it and saves its message."""


class AgentStopped(Exception):
    """The agent can't go on. The message tells a person what happened. They can press Continue."""
