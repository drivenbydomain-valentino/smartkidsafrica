# cbt/graph.py
import os
from typing import TypedDict
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph


class DiagnosticState(TypedDict):
    exam_body: str
    subject: str
    score: int
    total_questions: int
    missed_topics: dict[str, int]
    study_plan: str


def _build_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.3,
        api_key=os.environ.get("OPENAI_API_KEY"),
    )


def analyze_gaps_node(state: DiagnosticState) -> dict:
    topics_text = (
        ", ".join(f"{topic} ({count} missed)" for topic, count in state["missed_topics"].items())
        if state["missed_topics"]
        else "No major topic gaps—strong overall accuracy."
    )
    prompt = (
        f"You are a concise {state['exam_body']} tutor in Nigeria for {state['subject']}.\n"
        f"Student score: {state['score']}/{state['total_questions']}.\n"
        f"Missed topics: {topics_text}.\n"
        "Create a compact, actionable 7-day study plan (Days 1-7) in plain HTML list items (<li>...</li> only, no markdown fences). "
        "Keep each day under 20 words and focus on high-yield exam drills."
    )
    response = _build_llm().invoke(prompt)
    content = response.content if isinstance(response.content, str) else str(response.content)
    return {"study_plan": content.strip()}


workflow = StateGraph(DiagnosticState)
workflow.add_node("analyze_gaps", analyze_gaps_node)
workflow.add_edge(START, "analyze_gaps")
workflow.add_edge("analyze_gaps", END)
diagnostic_graph = workflow.compile()