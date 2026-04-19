"""Tests for PipelineState TypedDict and initial_state() factory."""
from agents.pipeline.state import PipelineState, initial_state


def test_initial_state_has_required_keys():
    state = initial_state(
        job_id="job-1",
        source_identifier="test.pdf",
        chunk_ids=["job-1-0001", "job-1-0002"],
    )
    assert state["job_id"] == "job-1"
    assert state["source_identifier"] == "test.pdf"
    assert state["chunk_ids"] == ["job-1-0001", "job-1-0002"]


def test_initial_state_defaults_are_empty():
    state = initial_state(job_id="x", source_identifier="x.pdf", chunk_ids=[])
    assert state["document_metadata"] == {}
    assert state["mappings"] == []
    assert state["unknowns"] == []
    assert state["clarification_questions"] == []
    assert state["clarifications"] == []
    assert state["conflicts"] == []
    assert state["canonical_output"] == {}
    assert state["errors"] == []


def test_initial_state_status_is_running():
    state = initial_state(job_id="x", source_identifier="x.pdf", chunk_ids=[])
    assert state["status"] == "running"


def test_pipeline_state_is_dict_subclass():
    state = initial_state(job_id="x", source_identifier="x.pdf", chunk_ids=[])
    # TypedDict instances are plain dicts — serialisable as-is
    assert isinstance(state, dict)
    assert "job_id" in state
