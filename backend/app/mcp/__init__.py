"""The tools of the agent, and how it reaches them. MCP is a common "plug" between agents and tools.

    tool_inputs.py   the shape of the tool inputs
    tools.py         the 10 tools: plain Python functions
    server.py        offers the tools. It runs in its own container
    client.py        the agent's side: ask which tools exist, and call them

The way of one tool call:

    agent/graph.py -> client.call_tool() -> HTTP -> server.py -> a function in tools.py
    agent/graph.py <-       result       <- HTTP <- server.py <-        its answer
"""
