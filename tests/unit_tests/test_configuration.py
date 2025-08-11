from langgraph.pregel import Pregel

from agent.graph import app


def test_placeholder() -> None:
    # TODO: You can add actual unit tests
    # for your graph and other logic here.
    assert isinstance(app, Pregel)
