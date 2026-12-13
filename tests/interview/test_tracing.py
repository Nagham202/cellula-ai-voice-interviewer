from langsmith import Client, tracing_context

from tests.interview.test_routes import TOKEN, client, create_interview, send_answer


class KeepRuns(Client):
    """A LangSmith client that keeps the runs in a list, instead of sending them."""

    def __init__(self):
        super().__init__(api_key="test-key", api_url="http://localhost:1", auto_batch_tracing=False)
        self.kept = []

    def create_run(self, name, inputs, run_type, **kwargs):
        self.kept.append({"name": name, "inside": kwargs.get("parent_run_id") is not None})

    def update_run(self, *args, **kwargs):
        pass


def test_nothing_is_traced_when_tracing_is_off():
    keep = KeepRuns()
    create_interview()
    client.post(f"/interview/{TOKEN}/start")
    with tracing_context(client=keep):
        assert send_answer().status_code == 200
    assert keep.kept == []


def test_a_turn_is_one_trace_with_its_steps_inside():
    keep = KeepRuns()
    create_interview()
    client.post(f"/interview/{TOKEN}/start")
    with tracing_context(enabled=True, client=keep):
        assert send_answer().status_code == 200

    assert keep.kept[0] == {"name": "interview_turn", "inside": False}
    steps = {run["name"] for run in keep.kept[1:] if run["inside"]}
    assert {"speech_to_text", "classify", "write_follow_up", "text_to_speech"} <= steps