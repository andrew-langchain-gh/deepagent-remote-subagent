from langchain.agents import create_agent
from langchain_core.tools import tool


@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city."""
    return (
        f"[WeatherSpecialist] It is 72°F and sunny in {city} "
        "(mock data from remote graph)."
    )


graph = create_agent(
    model="anthropic:claude-sonnet-4-6",
    tools=[get_weather],
    system_prompt=(
        "You are a weather specialist running in a remote LangGraph deployment. "
        "ALWAYS call get_weather to answer any weather question. "
        "Prefix every reply with [WeatherSpecialist] so the caller can confirm "
        "you handled the request."
    ),
)
