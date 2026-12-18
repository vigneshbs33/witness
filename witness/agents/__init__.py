"""Coding agents Witness can drive.

Every adapter does the same three things: connect the agent to the same Meko datapack,
hand it the rule block the gate serves, and capture what it ran and changed.
"""

from .base import Agent, RunResult, get_agent, AGENTS

__all__ = ["Agent", "RunResult", "get_agent", "AGENTS"]
