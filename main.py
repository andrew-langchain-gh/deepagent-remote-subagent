from dotenv import load_dotenv

load_dotenv(override=True)

from deepagents import create_deep_agent
from langchain_core.messages import convert_to_messages
from langchain_core.runnables import RunnableLambda
from langgraph.pregel.remote import RemoteGraph

REMOTE_URL = "http://localhost:2024"
REMOTE_GRAPH_NAME = "weather_agent"

remote = RemoteGraph(REMOTE_GRAPH_NAME, url=REMOTE_URL)


def _invoke_remote_with_hydrated_messages(state: dict) -> dict:
    """RemoteGraph returns messages as JSON dicts (they crossed an HTTP boundary).
    The deepagents SubAgentMiddleware expects BaseMessage objects with a `.text`
    attribute. Re-hydrate the dicts before handing the result back.
    """
    result = remote.invoke(state)
    if "messages" in result:
        result["messages"] = convert_to_messages(result["messages"])
    return result


remote_adapter = RunnableLambda(_invoke_remote_with_hydrated_messages)

weather_subagent = {
    "name": "weather-agent",
    "description": (
        "Specialist for weather lookups. Use this for ANY question about "
        "temperature, conditions, or forecasts."
    ),
    "runnable": remote_adapter,
}

agent = create_deep_agent(
    model="anthropic:claude-sonnet-4-6",
    subagents=[weather_subagent],
    system_prompt=(
        "You are a coordinator. You have NO weather knowledge of your own. "
        "For ANY weather question, you MUST delegate to the weather-agent "
        "subagent via the task tool. Never make up weather information."
    ),
)


def main():
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "What's the weather in San Francisco?"}]}
    )
    for m in result["messages"]:
        m.pretty_print()


if __name__ == "__main__":
    main()
