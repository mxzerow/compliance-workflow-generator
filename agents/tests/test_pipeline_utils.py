"""Tests for parse_llm_json — strips markdown fences and parses JSON."""
import json
import pytest
from agents.pipeline.utils import parse_llm_json


def test_parses_plain_json():
    text = '{"key": "value", "n": 42}'
    result = parse_llm_json(text)
    assert result == {"key": "value", "n": 42}


def test_strips_json_code_fence():
    text = '```json\n{"mappings": []}\n```'
    assert parse_llm_json(text) == {"mappings": []}


def test_strips_bare_code_fence():
    text = '```\n{"conflicts": []}\n```'
    assert parse_llm_json(text) == {"conflicts": []}


def test_strips_leading_trailing_whitespace():
    text = '  \n  {"a": 1}  \n  '
    assert parse_llm_json(text) == {"a": 1}


def test_raises_on_malformed_json():
    with pytest.raises(json.JSONDecodeError):
        parse_llm_json('{"unclosed": ')


def test_raises_on_empty_string():
    with pytest.raises((json.JSONDecodeError, ValueError)):
        parse_llm_json("")


def test_parses_nested_object():
    payload = {
        "task_steps": [
            {"step_number": 1, "title": "Create Deduction", "evals": []}
        ]
    }
    text = json.dumps(payload)
    assert parse_llm_json(text) == payload
