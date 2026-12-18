from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agent.prompt import build_system_prompt
from app.agent.tools import Clock, agent_from_config

AGENT_NODE = "agent"
TOOLS_NODE = "tools"


def build_graph(
    model: BaseChatModel, tools: Sequence[BaseTool], checkpointer: BaseCheckpointSaver[Any], clock: Clock
) -> CompiledStateGraph[Any]:
    """The agent loop, built by hand: the model answers or asks for a tool; tool results go back to the model.

        START -> agent --(tool calls?)--> tools -> agent
                     \\--(no)-----------> END

    One compiled graph serves every agent. The agent (its prompt and contact) travels in the run config, so a
    newly created agent works at once, and each session's history is kept by the checkpointer under its thread id.
    """
    model_with_tools = model.bind_tools(list(tools))

    async def call_model(state: MessagesState, config: RunnableConfig) -> dict[str, list[BaseMessage]]:
        agent = agent_from_config(config)
        system = SystemMessage(content=build_system_prompt(agent, clock()))
        reply = await model_with_tools.ainvoke([system, *state["messages"]], config)
        return {"messages": [reply]}

    graph = StateGraph(MessagesState)
    graph.add_node(AGENT_NODE, call_model)
    graph.add_node(TOOLS_NODE, ToolNode(list(tools)))
    graph.add_edge(START, AGENT_NODE)
    graph.add_conditional_edges(AGENT_NODE, tools_condition, {TOOLS_NODE: TOOLS_NODE, END: END})
    graph.add_edge(TOOLS_NODE, AGENT_NODE)
    return graph.compile(checkpointer=checkpointer)
