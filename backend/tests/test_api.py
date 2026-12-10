"""The game loop over HTTP, against a local store, with no network access."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

PID = "2020-01-01"


@pytest.fixture()
def client(monkeypatch):
    # Any attempt to reach OpenAI while judging a guess is a bug.
    async def no_network(*args, **kwargs):
        raise AssertionError("guess matching must not call an external API")

    monkeypatch.setattr("app.services.embedding.EmbeddingService.embed", no_network)
    monkeypatch.setattr("app.services.llm.LLMService.check_guess_match", no_network)
    with TestClient(app) as c:
        yield c


def play(client, player, guess):
    return client.post(f"/api/puzzle/{PID}/guess", json={"guess": guess}, headers={"X-Player-ID": player}).json()


def test_puzzle_is_served_without_the_answer(client):
    body = client.get("/api/puzzle").json()   # nothing is scheduled today: falls back to the latest puzzle
    assert body["id"] == PID and body["number"] == 1
    assert body["map"]["basemap"] == "us-states"
    assert body["hintsAvailable"] == 2
    text = str(body).lower()
    assert "obesity" not in text and "answervariants" not in text and "relatedterms" not in text


def test_wrong_then_right(client):
    miss = play(client, "p_one", "overweight people")
    assert miss["correct"] is False and miss["answer"] is None
    assert miss["guidedHint"] == "Think of the clinical category."
    assert miss["similarity"] < 0.85 and miss["remainingGuesses"] == 5

    hit = play(client, "p_one", "obesity rate")
    assert hit["correct"] is True and hit["gameOver"] is True
    assert hit["answer"] == "Adult obesity rate" and hit["period"] == "2024"
    assert hit["similarity"] >= 0.85

    state = client.get(f"/api/puzzle/{PID}/attempts", headers={"X-Player-ID": "p_one"}).json()
    assert [a["correct"] for a in state["attempts"]] == [False, True]
    assert state["attempts"][0]["nudge"] == "Think of the clinical category."  # survives a reload
    assert state["answer"] == "Adult obesity rate"


def test_out_of_guesses_reveals_the_answer(client):
    for i in range(5):
        assert play(client, "p_two", f"volcano {i}")["gameOver"] is False
    last = play(client, "p_two", "earthquakes")
    assert last["gameOver"] is True and last["correct"] is False and last["answer"] == "Adult obesity rate"


def test_hints_cost_a_guess(client):
    hint = client.get(f"/api/puzzle/{PID}/hint", headers={"X-Player-ID": "p_three"}).json()
    assert hint["hintText"] == "Category: Health" and hint["remainingGuesses"] == 5


def test_stats_survive(client):
    stats = client.get("/api/player/stats", headers={"X-Player-ID": "p_one"}).json()
    assert stats["totalSolved"] == 1 and stats["guessDistribution"] == {"2": 1}


def test_images_come_from_the_database_and_answers_do_not(client):
    body = client.get("/api/puzzle").json()
    assert body["imageUrl"] == "http://testserver/puzzle-assets/puzzles/images/2020-01-01.png"
    image = client.get("/puzzle-assets/puzzles/images/2020-01-01.png")
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    # The puzzle document (which holds the answer) and the index are stored the same way but never served.
    assert client.get("/puzzle-assets/puzzles/2020-01-01.json").status_code == 404
    assert client.get("/puzzle-assets/puzzles/index.json").status_code == 404


def test_seeding_twice_adds_nothing(client):
    from app.config import get_settings
    from app.services.s3 import get_s3_service
    from app.services.seed import seed_puzzles

    assert seed_puzzles(get_s3_service(), get_settings().seed_dir) == []
    assert len(get_s3_service().get_puzzle_index().puzzles) == 1
