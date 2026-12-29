"""Run two sequential roles in one optional SDK. The caller supplies local inference."""
import os
from collections.abc import Callable
from typing import TypedDict

Completion = Callable[[list[dict[str, str]]], str]
GOAL = "Follow the requested format. Answer in one line without explanation."


def run(framework: str, analyst_prompt: str, reviewer_prompt: str,
        complete: Completion) -> tuple[str, str]:
    """Return the two task outputs. Reject a retry before it can call the model."""
    calls = []

    def ask(role, messages):
        if len(calls) >= 2 or role != ("Analyst", "Reviewer")[len(calls)]:
            raise RuntimeError("Expected one analyst call followed by one reviewer call")
        calls.append(role)
        return complete([{"role": m["role"], "content": m["content"]} for m in messages])

    if framework == "langgraph":
        os.environ.update(LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
        outputs = _graph(analyst_prompt, reviewer_prompt, ask)
    elif framework == "crewai":
        os.environ.update(CREWAI_DISABLE_TELEMETRY="true", CREWAI_TRACING_ENABLED="false",
                          OTEL_SDK_DISABLED="true", CREWAI_DISABLE_VERSION_CHECK="true",
                          PYTHON_DOTENV_DISABLED="1")
        outputs = _crew(analyst_prompt, reviewer_prompt, ask)
    else:
        raise ValueError("Expected langgraph or crewai")
    if len(calls) != 2:
        raise RuntimeError("Both roles must call the model")
    return outputs


def _graph(analyst_prompt, reviewer_prompt, ask):
    from langgraph.graph import END, START, StateGraph

    class State(TypedDict, total=False):
        draft: str
        answer: str

    def respond(role, prompt):
        return ask(role, [{"role": "system", "content": f"You are the {role}. {GOAL}"},
                          {"role": "user", "content": prompt}])

    def analyst(state):
        return {"draft": respond("Analyst", analyst_prompt)}

    def reviewer(state):
        prompt = reviewer_prompt + "\n\nAnalyst draft:\n" + state["draft"]
        return {"answer": respond("Reviewer", prompt)}

    graph = StateGraph(State)
    graph.add_node("analyst", analyst)
    graph.add_node("reviewer", reviewer)
    graph.add_edge(START, "analyst")
    graph.add_edge("analyst", "reviewer")
    graph.add_edge("reviewer", END)
    result = graph.compile().invoke({})
    return result["draft"], result["answer"]


def _crew(analyst_prompt, reviewer_prompt, ask):
    from crewai import Agent, BaseLLM, Crew, Process, Task

    class LocalModel(BaseLLM):
        def call(self, messages, from_agent=None, **kwargs):
            return ask(from_agent.role, messages)

    def task(role, prompt, context):
        agent = Agent(role=role, goal=GOAL, backstory="You verify records using the supplied evidence.",
                      llm=LocalModel(model="local"), respect_context_window=False,
                      allow_delegation=False, max_retry_limit=0, max_iter=1)
        return Task(name=role, description=prompt, expected_output=GOAL,
                    agent=agent, context=context)

    first = task("Analyst", analyst_prompt, [])
    second = task("Reviewer", reviewer_prompt, [first])
    crew = Crew(agents=[first.agent, second.agent], tasks=[first, second],
                process=Process.sequential, tracing=False, memory=False, cache=False)
    draft, answer = crew.kickoff().tasks_output
    return draft.raw, answer.raw
