"""One small graph per stage. The nodes themselves live in each stage's folder."""

import logging

from langgraph.graph import END, START, StateGraph
from pydantic_core import to_jsonable_python

from app import store
from app.interview import nodes as interview
from app.review import nodes as review
from app.schemas import InterviewRecord
from app.setup import nodes as setup

log = logging.getLogger(__name__)

# anything else a node returns is ignored
OWNED_FIELDS = {
    "setup": {"questions", "cv_score"},
    "interview": {"questions", "answers", "status"},
    "review": {"scores", "report", "email", "status"},
}


def _chain(*nodes):
    graph = StateGraph(InterviewRecord)
    previous = START
    for node in nodes:
        graph.add_node(node.__name__, node)
        graph.add_edge(previous, node.__name__)
        previous = node.__name__
    graph.add_edge(previous, END)
    return graph.compile()


GRAPHS = {
    "setup": _chain(setup.question_agent, setup.cv_scorer),
    "interview": _chain(
        interview.speak_questions, interview.transcribe_answers, interview.interviewer_agent
    ),
    "review": _chain(review.evaluator_agent, review.report_writer, review.email_writer),
}


def run_stage(stage: str, interview_id: str) -> InterviewRecord:
    record = store.get(interview_id)
    if record is None:
        raise KeyError(f"No interview with id {interview_id}")
    log.info("Running %s graph for interview %s", stage, interview_id)
    before = record.model_dump(mode="json")
    result = to_jsonable_python(GRAPHS[stage].invoke(record))
    # skip fields the graph didn't touch, otherwise we'd write back our old copy
    # over something another stage saved while we were running
    changes = {
        field: result[field]
        for field in OWNED_FIELDS[stage]
        if result[field] != before[field]
    }
    return store.update_fields(interview_id, changes)


def run_full_interview(record: InterviewRecord) -> InterviewRecord:
    store.create(record)
    for stage in ("setup", "interview", "review"):
        run_stage(stage, record.id)
    return store.get(record.id)
