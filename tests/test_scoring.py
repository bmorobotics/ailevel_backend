import base64
import json

import pytest

from app.services.recommendation import decode_cursor, encode_cursor


def test_encode_decode_cursor_roundtrip():
    score = 0.876543
    article_id = "550e8400-e29b-41d4-a716-446655440000"
    cursor = encode_cursor(score, article_id)
    assert isinstance(cursor, str)
    decoded_score, decoded_id = decode_cursor(cursor)
    assert abs(decoded_score - score) < 1e-6
    assert decoded_id == article_id


def test_decode_invalid_cursor_returns_none():
    score, aid = decode_cursor("not-valid-base64!!!")
    assert score is None
    assert aid is None


def test_decode_empty_cursor():
    score, aid = decode_cursor("")
    assert score is None


def test_cursor_is_base64_json():
    cursor = encode_cursor(0.5, "test-id")
    payload = json.loads(base64.b64decode(cursor).decode())
    assert "score" in payload
    assert "id" in payload
    assert payload["score"] == 0.5
    assert payload["id"] == "test-id"
