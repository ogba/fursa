"""The error that stops the agent.

graph.py and openai_model.py raise it. evaluation_manager.py catches it and saves its message.
"""


class AgentStopped(Exception):
    """The agent can't go on. The message is for a person: it says what happened and what to do.

    The evaluation gets the status "stopped", the screen shows the message, and the person can press Continue.
    """
