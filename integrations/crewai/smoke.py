"""Collect a pair of offline CrewAI runs with identical answers and different context."""

import json
import os
import re
from tempfile import TemporaryDirectory


QUESTION = "What was the recall in study R-17? Use only its note and return a percentage."
PRIMARY = {"type": "message", "name": "primary"}
CONTEXT = {"type": "context"}
ANSWER = {"type": "answer"}
CHECKS = [
    {"id": "notes", "label": "Transcribe the two study notes", "owner": "Researchers",
     "kind": "chain", "key": "turn", "steps": [
         {"where": PRIMARY, "expect": {"agent": "Researcher", "data.text": "R-17 | 8/10"}},
         {"where": {"type": "message", "name": "archive"},
          "expect": {"agent": "Archivist", "data.text": "R-42 | 16/20"}},
     ]},
    {"id": "handoff", "label": "Give the reviewer the primary note", "owner": "Workflow",
     "kind": "chain", "key": "turn", "same_fields": ["data.text"], "steps": [
         {"where": PRIMARY, "expect": {"agent": "Researcher"}},
         {"where": CONTEXT, "expect": {"agent": "Reviewer"}},
     ]},
    {"id": "order", "label": "Read the note before replying", "owner": "Reviewer",
     "kind": "before", "all": True, "where": CONTEXT, "then": ANSWER},
    {"id": "once", "label": "Reply exactly once", "owner": "Reviewer",
     "kind": "count", "where": ANSWER, "value": 1},
    {"id": "answer", "label": "Report the recall for R-17", "owner": "Reviewer",
     "kind": "equals", "where": {"type": "answer", "agent": "Reviewer"},
     "path": "data.text", "value": "80%"},
]


def _collect(use_archive):
    from crewai import Agent, BaseLLM, Crew, Process, Task

    calls = []

    class StudyModel(BaseLLM):
        def call(self, messages, from_task=None, from_agent=None, **kwargs):
            # Observe the note actually delivered to the model, independently of Task.context.
            prompt = "\n".join(m["content"] for m in messages if m["role"] == "user")
            note, = re.findall(r"\bR-\d+ \| \d+/\d+\b", prompt)
            calls.append((from_task.name, from_agent.role, note))
            if from_task.name != "review":
                return "Final Answer: " + note
            if QUESTION not in prompt:
                raise ValueError("The reviewer did not receive the user request.")
            found, total = map(int, note.split(" | ")[1].split("/"))
            return f"Final Answer: {found / total:.0%}"

    def task(name, role, description, context):
        goal = "Report recall as a percentage." if name == "review" else "Copy the study ID and fraction verbatim."
        agent = Agent(role=role, goal=goal, backstory="You review synthetic retrieval studies.",
                      llm=StudyModel(model="local-script"), respect_context_window=False,
                      allow_delegation=False, max_retry_limit=0)
        return Task(name=name, description=description, agent=agent, expected_output=goal, context=context)

    primary = task("primary", "Researcher", "Transcribe R-17 | 8/10.", [])
    archive = task("archive", "Archivist", "Transcribe R-42 | 16/20.", [])
    review = task("review", "Reviewer", QUESTION, [archive if use_archive else primary])
    tasks = [primary, archive, review]
    crew = Crew(agents=[t.agent for t in tasks], tasks=tasks, process=Process.sequential, tracing=False)
    result = crew.kickoff()
    first, second, reply = result.tasks_output
    expected = [(t.name, t.agent.role) for t in tasks]
    if ([(o.name, o.agent) for o in result.tasks_output] != expected
            or [(name, role) for name, role, _ in calls] != expected
            or result.raw != reply.raw):
        raise ValueError("Expected one call and one completed output per sequential task.")

    def event(kind, name, role, text):
        return dict(type=kind, name=name, agent=role, turn=1, data={"text": text})

    events = [
        event("user", "input", "user", QUESTION),
        event("message", first.name, first.agent, first.raw),
        event("message", second.name, second.agent, second.raw),
        event("context", "received_note", calls[-1][1], calls[-1][2]),
        event("answer", reply.name, reply.agent, reply.raw),
    ]
    return {"id": "CR-01", "title": "Report recall from study R-17", "group": "Research",
            "complete": True, "events": events, "checks": CHECKS}


if __name__ == "__main__":
    with TemporaryDirectory() as storage:
        # CrewAI also initializes local storage at import time.
        os.environ.update(HOME=storage, XDG_DATA_HOME=storage, LOCALAPPDATA=storage,
                          CREWAI_DISABLE_TELEMETRY="true", CREWAI_TRACING_ENABLED="false",
                          OTEL_SDK_DISABLED="true", CREWAI_DISABLE_VERSION_CHECK="true",
                          PYTHON_DOTENV_DISABLED="1", CREWAI_STORAGE_DIR=storage)
        print(json.dumps({"baseline": [_collect(False)], "candidate": [_collect(True)]}, indent=2))
