"""The older API (src/serving), without a model."""

import pytest
from fastapi.testclient import TestClient

from src.serving.api import app
from src.serving.debate_service import SAMPLE_REPLY, debate_service

DEBATE = {
    "topicTitle": "Should schools use AI tutors?",
    "stance": "pro",
    "mode": "human-vs-ai",
    "difficulty": "easy",
    "participants": [{"name": "Player", "type": "human"}, {"name": "AI", "type": "ai"}],
}
client = TestClient(app)


@pytest.fixture
def sample_replies(monkeypatch):
    monkeypatch.setattr(debate_service, "sample_replies", True)


def test_no_model_is_an_error_not_a_made_up_reply():
    response = client.post("/debates", json=DEBATE)
    assert response.status_code == 503
    assert "not loaded" in response.json()["detail"]


def test_sample_replies_say_so_and_scores_never_change(sample_replies):
    debate_id = client.post("/debates", json=DEBATE).json()["debateId"]
    turn = {"debateId": debate_id, "role": "Player", "message": "Research shows AI tutors help, because they adapt."}
    answers = [client.post(f"/debates/{debate_id}/turns", json=turn).json() for _ in range(5)]
    assert {answer["aiMessage"] for answer in answers} == {SAMPLE_REPLY}
    assert all(answer["updatedScores"] == answers[0]["updatedScores"] for answer in answers)


def test_a_turn_without_reply_can_be_sent_again(sample_replies, monkeypatch):
    debate_id = client.post("/debates", json=DEBATE).json()["debateId"]
    monkeypatch.setattr(debate_service, "sample_replies", False)
    turn = {"debateId": debate_id, "role": "Player", "message": "Hello"}
    assert client.post(f"/debates/{debate_id}/turns", json=turn).status_code == 503
    assert debate_service.get_session(debate_id).messages == []
