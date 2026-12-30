"""Errors of the agent."""


class AgentStopped(Exception):
    """The agent can't go on. The message is for a person: it says what happened and what to do.

    The evaluation gets the status "stopped", the screen shows the message, and the person can press Continue.
    """
