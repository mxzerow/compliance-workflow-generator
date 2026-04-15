# Phase 3 — LLM Adapter Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a provider-agnostic LLM adapter (Anthropic / OpenAI / Google) with grounded prompt templates for all five agent nodes, so Phase 4 can call LLMs without knowing which provider is configured.

**Architecture:** A thin `LLMAdapter` protocol sits in `agents/llm/adapter.py`; three concrete implementations live in `agents/llm/providers/`. A `get_llm(settings)` factory selects the right adapter from `LLM_PROVIDER`. Prompt templates in `agents/llm/prompts/` are pure functions that accept typed context and return strings — no LLM calls, no I/O, easily unit-tested. Every system prompt embeds a shared `GROUNDING_INSTRUCTION` constant that forbids the model from using training knowledge for legal facts.

**Tech Stack:** `anthropic==0.28.0`, `openai==1.35.3`, `google-generativeai==0.5.4` (all mocked in tests — no real API calls), `pytest`, `unittest.mock`.

---

## File Map

```
agents/
  hr_taxonomy.yaml                     NEW  Platform-agnostic HR object taxonomy
  policies/
    baseline.yaml                      NEW  Baseline policy rules (FLSA minimums, etc.)
  llm/
    __init__.py                        NEW  Re-exports LLMAdapter, LLMError, get_llm
    adapter.py                         NEW  LLMAdapter Protocol + LLMError + get_llm factory
    providers/
      __init__.py                      NEW  Empty (lazy imports in factory)
      anthropic.py                     NEW  AnthropicAdapter
      openai.py                        NEW  OpenAIAdapter
      google.py                        NEW  GoogleAdapter
    prompts/
      __init__.py                      NEW  Re-exports all prompt functions
      base.py                          NEW  GROUNDING_INSTRUCTION + JSON_FORMAT_INSTRUCTION
      scanner.py                       NEW  scanner_system_prompt / scanner_user_prompt
      interpreter.py                   NEW  interpreter_system_prompt / interpreter_user_prompt
      clarification.py                 NEW  clarification_system_prompt / clarification_user_prompt
      risk.py                          NEW  risk_system_prompt / risk_user_prompt
      reviewer.py                      NEW  reviewer_system_prompt / reviewer_user_prompt
  requirements.txt                     MODIFY  Add 3 LLM SDK packages
  tests/
    test_llm_adapter.py                NEW  ~20 unit tests (all SDK calls mocked)
    test_llm_prompts.py                NEW  ~30 unit tests (pure string rendering)
```

**Interface contracts used across tasks:**

```python
# adapter.py exports
class LLMError(Exception): ...

class LLMAdapter(Protocol):
    @property
    def provider(self) -> str: ...
    @property
    def model(self) -> str: ...
    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str: ...

def get_llm(settings: Settings) -> LLMAdapter: ...

# Each provider
class AnthropicAdapter:
    def __init__(self, *, api_key: str, model: str | None = None) -> None: ...
class OpenAIAdapter:
    def __init__(self, *, api_key: str, model: str | None = None) -> None: ...
class GoogleAdapter:
    def __init__(self, *, api_key: str, model: str | None = None) -> None: ...

# Default models
ANTHROPIC_DEFAULT = "claude-3-5-sonnet-20241022"
OPENAI_DEFAULT    = "gpt-4o"
GOOGLE_DEFAULT    = "gemini-1.5-pro"

# Each prompt module exports
def <node>_system_prompt(**kwargs) -> str: ...
def <node>_user_prompt(**kwargs) -> str: ...
```

---

## Task 1: Branch + Data Files + SDK Dependencies

**Files:**
- Create: `agents/hr_taxonomy.yaml`
- Create: `agents/policies/baseline.yaml`
- Modify: `agents/requirements.txt`

- [ ] **Step 1: Create feature branch**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git checkout -b phase/3-llm-adapter phase/2-document-ingestion
```

Expected: `Switched to a new branch 'phase/3-llm-adapter'`

- [ ] **Step 2: Create `agents/hr_taxonomy.yaml`**

```yaml
# HR Object Taxonomy — agents/hr_taxonomy.yaml
# Defines the platform-agnostic vocabulary used by the Interpreter and Reviewer agents.
# Operations map regulatory requirements to abstract HR operations any HCM can execute.
# Version: 1.0  Last verified: 2024-07-01

hcm_executable:
  - object_class: Deduction
    description: Money withheld from a paycheck (tax, garnishment, benefit contribution)
    execution_owner: Payroll Administrator
  - object_class: Earning
    description: Money added beyond base pay (overtime, allowances, shift differential)
    execution_owner: Payroll Administrator
  - object_class: PayRate
    description: Compensation rate and minimum floors
    execution_owner: Payroll Administrator
  - object_class: Accrual
    description: Accumulating balances (PTO, sick leave, state-mandated leave)
    execution_owner: HR Operations / Benefits Administrator
  - object_class: TaxRule
    description: Tax calculation, withholding, and reporting rules
    execution_owner: Payroll Administrator
  - object_class: LeavePolicy
    description: Leave entitlements, usage rules, paid/unpaid status
    execution_owner: HR Operations / Benefits Administrator
  - object_class: BenefitPlan
    description: Health, retirement, FSA, disability, life plans
    execution_owner: Benefits Administrator
  - object_class: WorkSchedule
    description: Weekly hours, overtime thresholds, rest period rules
    execution_owner: HR Operations
  - object_class: EligibilityRule
    description: Who qualifies for a program, obligation, or benefit
    execution_owner: HR Operations

human_executable:
  - object_class: PostingObligation
    description: Required physical or digital notice postings
    execution_owner: HR Operations / Office Manager
  - object_class: TrainingRequirement
    description: Mandatory training for employees or managers
    execution_owner: HR Operations / Training Coordinator
  - object_class: ReportingObligation
    description: Regulatory filings, forms, submission deadlines
    execution_owner: Payroll Administrator / Compliance Officer
  - object_class: RecordKeepingRequirement
    description: What records to maintain and for how long
    execution_owner: HR Operations / Records Manager
  - object_class: AuditRequirement
    description: Required self-audits or compliance readiness assessments
    execution_owner: Compliance Officer / HR Director

operation_types:
  - CREATE
  - UPDATE
  - CONFIGURE
  - ACTIVATE
  - DEACTIVATE
  - VALIDATE
  - ASSIGN

employee_classifications:
  - all              # applies regardless of classification (default when regulation is silent)
  - full_time_exempt     # salaried, FLSA exempt
  - full_time_nonexempt  # hourly or salaried, FLSA non-exempt
  - part_time            # typically < 30 hours/week
  - seasonal             # temporary, season-tied
  - temporary            # fixed-term contract
  - contractor           # independent contractor (1099)
  - intern               # paid or unpaid
```

- [ ] **Step 3: Create `agents/policies/` directory and `baseline.yaml`**

```bash
mkdir "D:\Documents\Claude\compliance-workflow-generator\agents\policies"
```

Create `agents/policies/baseline.yaml`:

```yaml
# Baseline HR Policy Rules — agents/policies/baseline.yaml
# Loaded by the Risk Agent to check incoming regulations for conflicts.
# Version: 1.0  Last verified: 2024-01-01
# DISCLAIMER: General baseline only. Not legal advice.
# Organizations must verify compliance with their own legal counsel.
# Update cadence: quarterly (see CONTRIBUTING.md).

rules:
  - id: FLSA-001
    description: >
      FLSA minimum wage: employer must pay at least the federal minimum wage
      ($7.25/hr as of 2024) to all non-exempt employees.
    regulation_ref: "29 U.S.C. § 206"
    severity: blocking
    applies_to: [full_time_nonexempt, part_time, seasonal, temporary]

  - id: FLSA-002
    description: >
      FLSA overtime: non-exempt employees must receive 1.5x regular pay
      for all hours worked over 40 in a workweek.
    regulation_ref: "29 U.S.C. § 207"
    severity: blocking
    applies_to: [full_time_nonexempt, part_time, seasonal]

  - id: FLSA-003
    description: >
      FLSA exempt salary threshold: employees classified as exempt must earn
      at least $684/week (2024 DOL threshold) on a salary basis.
    regulation_ref: "29 C.F.R. § 541.600"
    severity: blocking
    applies_to: [full_time_exempt]

  - id: REC-001
    description: >
      FLSA recordkeeping: payroll records (hours worked, wages paid) must be
      retained for at least 3 years.
    regulation_ref: "29 C.F.R. § 516.5"
    severity: warning
    applies_to: [all]

  - id: REC-002
    description: >
      I-9 retention: employment eligibility records must be kept for 3 years
      from hire or 1 year after termination, whichever is later.
    regulation_ref: "8 C.F.R. § 274a.2"
    severity: warning
    applies_to: [all]

  - id: NOT-001
    description: >
      Federal workplace posting requirements: FLSA (minimum wage), FMLA, OSHA,
      EPPA, and USERRA notices must be visibly displayed in all work locations.
    regulation_ref: "29 C.F.R. § 516.4"
    severity: informational
    applies_to: [all]
```

- [ ] **Step 4: Add LLM SDK packages to `agents/requirements.txt`**

Append to the file (keep all existing lines):

```
anthropic==0.28.0
openai==1.35.3
google-generativeai==0.5.4
```

Final `requirements.txt` should be:

```
fastapi==0.111.0
uvicorn[standard]==0.29.0
python-dotenv==1.0.1
pydantic==2.7.1
pydantic-settings==2.3.0
httpx==0.27.0
pytest==8.2.2
pytest-asyncio==0.23.7
pdfplumber==0.11.1
tiktoken==0.7.0
chromadb==0.5.3
sentence-transformers==3.0.1
kuzu==0.5.0
fpdf2==2.7.9
anthropic==0.28.0
openai==1.35.3
google-generativeai==0.5.4
```

- [ ] **Step 5: Commit data files and dependency additions**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/hr_taxonomy.yaml agents/policies/baseline.yaml agents/requirements.txt
git commit -m "feat(agents): add HR taxonomy, baseline policy, and LLM SDK dependencies"
```

---

## Task 2: LLM Adapter Protocol + Factory

**Files:**
- Create: `agents/llm/__init__.py`
- Create: `agents/llm/adapter.py`
- Create: `agents/tests/test_llm_adapter.py` (factory section only — provider tests added in Tasks 3-5)

- [ ] **Step 1: Write the failing factory tests**

Create `agents/tests/test_llm_adapter.py`:

```python
"""Tests for the LLM adapter factory and shared types."""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from agents.llm.adapter import LLMError, get_llm


def _settings(provider: str, model: str = "") -> MagicMock:
    s = MagicMock()
    s.llm_provider = provider
    s.llm_api_key = "test-api-key"
    s.llm_model = model
    return s


# ── Factory ───────────────────────────────────────────────────────────────────

def test_get_llm_raises_for_unknown_provider():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm(_settings("badprovider"))


def test_get_llm_raises_for_empty_provider():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm(_settings(""))


def test_llm_error_is_exception():
    err = LLMError("something went wrong")
    assert isinstance(err, Exception)
    assert str(err) == "something went wrong"
```

- [ ] **Step 2: Run — verify fail**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.llm'`

- [ ] **Step 3: Create `agents/llm/__init__.py`**

```python
from agents.llm.adapter import LLMAdapter, LLMError, get_llm

__all__ = ["LLMAdapter", "LLMError", "get_llm"]
```

- [ ] **Step 4: Create `agents/llm/adapter.py`**

```python
"""Provider-agnostic LLM adapter protocol and factory.

Usage:
    from agents.llm import get_llm
    llm = get_llm(settings)
    text = llm.complete(system="You are ...", user="Analyse this ...")
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from agents.config import Settings


class LLMError(Exception):
    """Raised when any LLM provider call fails."""


@runtime_checkable
class LLMAdapter(Protocol):
    """Common interface implemented by every provider adapter."""

    @property
    def provider(self) -> str:
        """Provider identifier, e.g. 'anthropic'."""
        ...

    @property
    def model(self) -> str:
        """Model name used for API calls."""
        ...

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Send a completion request and return the response text.

        Args:
            system: System-role prompt (grounding instructions + task definition).
            user: User-role message (document context + task input).
            temperature: Sampling temperature. Default 0.0 = deterministic.

        Returns:
            The model's text response.

        Raises:
            LLMError: If the provider returns an error response.
        """
        ...


def get_llm(settings: "Settings") -> LLMAdapter:
    """Instantiate the correct LLM adapter from settings.

    Provider is selected by ``settings.llm_provider`` (case-insensitive).
    Model defaults to the provider's recommended model when ``settings.llm_model``
    is empty.

    Raises:
        ValueError: If ``llm_provider`` is not 'anthropic', 'openai', or 'google'.
    """
    provider = settings.llm_provider.lower()
    model: str | None = settings.llm_model or None  # "" → use provider default

    if provider == "anthropic":
        from agents.llm.providers.anthropic import AnthropicAdapter
        return AnthropicAdapter(api_key=settings.llm_api_key, model=model)
    elif provider == "openai":
        from agents.llm.providers.openai import OpenAIAdapter
        return OpenAIAdapter(api_key=settings.llm_api_key, model=model)
    elif provider == "google":
        from agents.llm.providers.google import GoogleAdapter
        return GoogleAdapter(api_key=settings.llm_api_key, model=model)
    else:
        raise ValueError(
            f"Unknown LLM provider: {provider!r}. "
            "Must be one of: anthropic, openai, google"
        )
```

- [ ] **Step 5: Create `agents/llm/providers/__init__.py`** (empty)

```bash
mkdir "D:\Documents\Claude\compliance-workflow-generator\agents\llm"
mkdir "D:\Documents\Claude\compliance-workflow-generator\agents\llm\providers"
type nul > "D:\Documents\Claude\compliance-workflow-generator\agents\llm\providers\__init__.py"
```

- [ ] **Step 6: Run — verify factory tests pass**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v
```

Expected:
```
tests/test_llm_adapter.py::test_get_llm_raises_for_unknown_provider PASSED
tests/test_llm_adapter.py::test_get_llm_raises_for_empty_provider PASSED
tests/test_llm_adapter.py::test_llm_error_is_exception PASSED
3 passed
```

- [ ] **Step 7: Commit**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/llm/
git commit -m "feat(agents): LLM adapter protocol, LLMError, and get_llm factory"
```

---

## Task 3: AnthropicAdapter

**Files:**
- Create: `agents/llm/providers/anthropic.py`
- Modify: `agents/tests/test_llm_adapter.py` (append Anthropic section)

- [ ] **Step 1: Append Anthropic tests to `agents/tests/test_llm_adapter.py`**

Add these tests after the factory section:

```python
from agents.llm.providers.anthropic import AnthropicAdapter


# ── AnthropicAdapter ──────────────────────────────────────────────────────────

def test_anthropic_adapter_provider_name():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = AnthropicAdapter(api_key="k")
    assert adapter.provider == "anthropic"


def test_anthropic_adapter_uses_default_model():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = AnthropicAdapter(api_key="k")
    assert adapter.model == "claude-3-5-sonnet-20241022"


def test_anthropic_adapter_uses_override_model():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = AnthropicAdapter(api_key="k", model="claude-3-opus-20240229")
    assert adapter.model == "claude-3-opus-20240229"


def test_anthropic_complete_returns_text():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        mock_client = MagicMock()
        m.Anthropic.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Scanner result")]
        mock_client.messages.create.return_value = mock_response

        adapter = AnthropicAdapter(api_key="test-key")
        result = adapter.complete(system="You are helpful.", user="Hello")

    assert result == "Scanner result"


def test_anthropic_complete_passes_correct_params():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        mock_client = MagicMock()
        m.Anthropic.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="ok")]
        mock_client.messages.create.return_value = mock_response

        adapter = AnthropicAdapter(api_key="test-key")
        adapter.complete(system="sys", user="usr", temperature=0.2)

    mock_client.messages.create.assert_called_once_with(
        model="claude-3-5-sonnet-20241022",
        max_tokens=4096,
        temperature=0.2,
        system="sys",
        messages=[{"role": "user", "content": "usr"}],
    )


def test_anthropic_complete_raises_llm_error_on_api_error():
    class FakeAPIError(Exception):
        pass

    with patch("agents.llm.providers.anthropic.anthropic") as m:
        mock_client = MagicMock()
        m.Anthropic.return_value = mock_client
        m.APIError = FakeAPIError
        mock_client.messages.create.side_effect = FakeAPIError("rate limit")

        adapter = AnthropicAdapter(api_key="test-key")
        with pytest.raises(LLMError, match="Anthropic API error"):
            adapter.complete(system="sys", user="usr")


def test_get_llm_returns_anthropic_adapter():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = get_llm(_settings("anthropic"))
    assert adapter.provider == "anthropic"


def test_get_llm_anthropic_case_insensitive():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = get_llm(_settings("ANTHROPIC"))
    assert adapter.provider == "anthropic"


def test_get_llm_anthropic_passes_model_override():
    with patch("agents.llm.providers.anthropic.anthropic") as m:
        m.Anthropic.return_value = MagicMock()
        adapter = get_llm(_settings("anthropic", model="claude-3-haiku-20240307"))
    assert adapter.model == "claude-3-haiku-20240307"
```

- [ ] **Step 2: Run — verify these new tests fail**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v -k "anthropic"
```

Expected: `ImportError: cannot import name 'AnthropicAdapter'`

- [ ] **Step 3: Create `agents/llm/providers/anthropic.py`**

```python
"""Anthropic Claude provider adapter."""
from __future__ import annotations

import anthropic

from agents.llm.adapter import LLMError

_DEFAULT_MODEL = "claude-3-5-sonnet-20241022"
_MAX_TOKENS = 4096


class AnthropicAdapter:
    """LLM adapter for Anthropic Claude models."""

    def __init__(self, *, api_key: str, model: str | None = None) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model or _DEFAULT_MODEL

    @property
    def provider(self) -> str:
        return "anthropic"

    @property
    def model(self) -> str:
        return self._model

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Call the Anthropic Messages API and return the response text.

        Raises:
            LLMError: Wraps any anthropic.APIError.
        """
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=_MAX_TOKENS,
                temperature=temperature,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return response.content[0].text
        except anthropic.APIError as exc:
            raise LLMError(f"Anthropic API error: {exc}") from exc
```

- [ ] **Step 4: Run — verify Anthropic tests pass**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v
```

Expected: All tests pass (3 factory + 9 Anthropic = 12 total).

- [ ] **Step 5: Commit**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/llm/providers/anthropic.py agents/tests/test_llm_adapter.py
git commit -m "feat(agents): AnthropicAdapter with complete() and LLMError wrapping"
```

---

## Task 4: OpenAIAdapter

**Files:**
- Create: `agents/llm/providers/openai.py`
- Modify: `agents/tests/test_llm_adapter.py` (append OpenAI section)

- [ ] **Step 1: Append OpenAI tests to `agents/tests/test_llm_adapter.py`**

```python
from agents.llm.providers.openai import OpenAIAdapter


# ── OpenAIAdapter ─────────────────────────────────────────────────────────────

def test_openai_adapter_provider_name():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = OpenAIAdapter(api_key="k")
    assert adapter.provider == "openai"


def test_openai_adapter_uses_default_model():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = OpenAIAdapter(api_key="k")
    assert adapter.model == "gpt-4o"


def test_openai_adapter_uses_override_model():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = OpenAIAdapter(api_key="k", model="gpt-4-turbo")
    assert adapter.model == "gpt-4-turbo"


def test_openai_complete_returns_text():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="GPT result"))]
        mock_client.chat.completions.create.return_value = mock_response

        adapter = OpenAIAdapter(api_key="test-key")
        result = adapter.complete(system="You are helpful.", user="Hello")

    assert result == "GPT result"


def test_openai_complete_passes_correct_params():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="ok"))]
        mock_client.chat.completions.create.return_value = mock_response

        adapter = OpenAIAdapter(api_key="test-key")
        adapter.complete(system="sys", user="usr", temperature=0.1)

    mock_client.chat.completions.create.assert_called_once_with(
        model="gpt-4o",
        temperature=0.1,
        messages=[
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "usr"},
        ],
    )


def test_openai_complete_handles_none_content():
    """OpenAI occasionally returns None for message.content — adapter returns ''."""
    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content=None))]
        mock_client.chat.completions.create.return_value = mock_response

        adapter = OpenAIAdapter(api_key="test-key")
        result = adapter.complete(system="sys", user="usr")

    assert result == ""


def test_openai_complete_raises_llm_error_on_api_error():
    class FakeOpenAIError(Exception):
        pass

    with patch("agents.llm.providers.openai.openai_lib") as m:
        mock_client = MagicMock()
        m.OpenAI.return_value = mock_client
        m.OpenAIError = FakeOpenAIError
        mock_client.chat.completions.create.side_effect = FakeOpenAIError("timeout")

        adapter = OpenAIAdapter(api_key="test-key")
        with pytest.raises(LLMError, match="OpenAI API error"):
            adapter.complete(system="sys", user="usr")


def test_get_llm_returns_openai_adapter():
    with patch("agents.llm.providers.openai.openai_lib") as m:
        m.OpenAI.return_value = MagicMock()
        adapter = get_llm(_settings("openai"))
    assert adapter.provider == "openai"
```

- [ ] **Step 2: Run — verify OpenAI tests fail**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v -k "openai"
```

Expected: `ImportError: cannot import name 'OpenAIAdapter'`

- [ ] **Step 3: Create `agents/llm/providers/openai.py`**

```python
"""OpenAI GPT provider adapter."""
from __future__ import annotations

import openai as openai_lib

from agents.llm.adapter import LLMError

_DEFAULT_MODEL = "gpt-4o"


class OpenAIAdapter:
    """LLM adapter for OpenAI chat completion models."""

    def __init__(self, *, api_key: str, model: str | None = None) -> None:
        self._client = openai_lib.OpenAI(api_key=api_key)
        self._model = model or _DEFAULT_MODEL

    @property
    def provider(self) -> str:
        return "openai"

    @property
    def model(self) -> str:
        return self._model

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Call the OpenAI Chat Completions API and return the response text.

        Returns empty string if the model returns a null content field.

        Raises:
            LLMError: Wraps any openai.OpenAIError.
        """
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            return response.choices[0].message.content or ""
        except openai_lib.OpenAIError as exc:
            raise LLMError(f"OpenAI API error: {exc}") from exc
```

- [ ] **Step 4: Run — verify all tests pass**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v
```

Expected: All tests pass (3 + 9 + 8 = 20 total).

- [ ] **Step 5: Commit**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/llm/providers/openai.py agents/tests/test_llm_adapter.py
git commit -m "feat(agents): OpenAIAdapter with chat completions and LLMError wrapping"
```

---

## Task 5: GoogleAdapter

**Files:**
- Create: `agents/llm/providers/google.py`
- Modify: `agents/tests/test_llm_adapter.py` (append Google section)

- [ ] **Step 1: Append Google tests to `agents/tests/test_llm_adapter.py`**

```python
from agents.llm.providers.google import GoogleAdapter


# ── GoogleAdapter ─────────────────────────────────────────────────────────────

def test_google_adapter_provider_name():
    with patch("agents.llm.providers.google.genai"):
        adapter = GoogleAdapter(api_key="k")
    assert adapter.provider == "google"


def test_google_adapter_uses_default_model():
    with patch("agents.llm.providers.google.genai"):
        adapter = GoogleAdapter(api_key="k")
    assert adapter.model == "gemini-1.5-pro"


def test_google_adapter_uses_override_model():
    with patch("agents.llm.providers.google.genai"):
        adapter = GoogleAdapter(api_key="k", model="gemini-1.5-flash")
    assert adapter.model == "gemini-1.5-flash"


def test_google_configure_called_with_api_key():
    with patch("agents.llm.providers.google.genai") as m:
        GoogleAdapter(api_key="my-api-key")
    m.configure.assert_called_once_with(api_key="my-api-key")


def test_google_complete_returns_text():
    with patch("agents.llm.providers.google.genai") as m:
        mock_model_instance = MagicMock()
        m.GenerativeModel.return_value = mock_model_instance
        mock_response = MagicMock()
        mock_response.text = "Gemini result"
        mock_model_instance.generate_content.return_value = mock_response

        adapter = GoogleAdapter(api_key="test-key")
        result = adapter.complete(system="You are helpful.", user="Hello")

    assert result == "Gemini result"


def test_google_complete_sends_system_and_user():
    with patch("agents.llm.providers.google.genai") as m:
        mock_model_instance = MagicMock()
        m.GenerativeModel.return_value = mock_model_instance
        mock_response = MagicMock()
        mock_response.text = "ok"
        mock_model_instance.generate_content.return_value = mock_response

        adapter = GoogleAdapter(api_key="test-key")
        adapter.complete(system="SYSTEM TEXT", user="USER TEXT")

    call_args = mock_model_instance.generate_content.call_args
    prompt_arg = call_args[0][0]  # first positional arg
    assert "SYSTEM TEXT" in prompt_arg
    assert "USER TEXT" in prompt_arg


def test_google_complete_raises_llm_error_on_exception():
    with patch("agents.llm.providers.google.genai") as m:
        mock_model_instance = MagicMock()
        m.GenerativeModel.return_value = mock_model_instance
        mock_model_instance.generate_content.side_effect = RuntimeError("quota exceeded")

        adapter = GoogleAdapter(api_key="test-key")
        with pytest.raises(LLMError, match="Google Gemini API error"):
            adapter.complete(system="sys", user="usr")


def test_get_llm_returns_google_adapter():
    with patch("agents.llm.providers.google.genai"):
        adapter = get_llm(_settings("google"))
    assert adapter.provider == "google"
```

- [ ] **Step 2: Run — verify Google tests fail**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v -k "google"
```

Expected: `ImportError: cannot import name 'GoogleAdapter'`

- [ ] **Step 3: Create `agents/llm/providers/google.py`**

```python
"""Google Gemini provider adapter."""
from __future__ import annotations

import google.generativeai as genai

from agents.llm.adapter import LLMError

_DEFAULT_MODEL = "gemini-1.5-pro"


class GoogleAdapter:
    """LLM adapter for Google Gemini models.

    System and user prompts are concatenated with a clear separator, since
    Gemini's system_instruction support varies across SDK versions.
    """

    def __init__(self, *, api_key: str, model: str | None = None) -> None:
        genai.configure(api_key=api_key)
        self._model_name = model or _DEFAULT_MODEL

    @property
    def provider(self) -> str:
        return "google"

    @property
    def model(self) -> str:
        return self._model_name

    def complete(self, *, system: str, user: str, temperature: float = 0.0) -> str:
        """Call the Gemini GenerativeModel API and return the response text.

        System and user prompts are joined with a labelled separator so the
        model sees them as a single structured prompt.

        Raises:
            LLMError: Wraps any exception from the Gemini SDK.
        """
        try:
            generation_config = genai.types.GenerationConfig(temperature=temperature)
            model = genai.GenerativeModel(self._model_name)
            full_prompt = f"[SYSTEM INSTRUCTION]\n{system}\n\n[USER MESSAGE]\n{user}"
            response = model.generate_content(
                full_prompt,
                generation_config=generation_config,
            )
            return response.text
        except Exception as exc:
            raise LLMError(f"Google Gemini API error: {exc}") from exc
```

- [ ] **Step 4: Run — verify all adapter tests pass**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_adapter.py -v
```

Expected: All tests pass (3 + 9 + 8 + 8 = 28 total).

- [ ] **Step 5: Commit**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/llm/providers/google.py agents/tests/test_llm_adapter.py
git commit -m "feat(agents): GoogleAdapter with Gemini generate_content and LLMError wrapping"
```

---

## Task 6: Prompt Base + Scanner Prompts

**Files:**
- Create: `agents/llm/prompts/__init__.py`
- Create: `agents/llm/prompts/base.py`
- Create: `agents/llm/prompts/scanner.py`
- Create: `agents/tests/test_llm_prompts.py`

- [ ] **Step 1: Write failing Scanner prompt tests**

Create `agents/tests/test_llm_prompts.py`:

```python
"""Tests for LLM prompt template rendering.

All tests are pure — no LLM calls, no mocking required.
Each test checks that a prompt renders without error and contains expected content.
"""
from __future__ import annotations

import pytest


# ── Shared test fixtures ──────────────────────────────────────────────────────

SAMPLE_TAXONOMY = (
    "hcm_executable:\n"
    "  - object_class: Deduction\n"
    "    execution_owner: Payroll Administrator\n"
    "  - object_class: PayRate\n"
    "    execution_owner: Payroll Administrator\n"
)

SAMPLE_POLICY = (
    "rules:\n"
    "  - id: FLSA-001\n"
    "    description: FLSA minimum wage compliance required\n"
    "    severity: blocking\n"
)

SAMPLE_CHUNKS = [
    "§1. Employers shall establish a separate deduction code for the Minnesota Payroll Tax.",
    "§3.2. The tax rate shall be 0.8% of gross wages.",
]

SAMPLE_METADATA = {
    "jurisdiction": "MN",
    "issuing_authority": "Minnesota Department of Revenue",
    "effective_dates": [{"sections": "all", "date": "2026-07-01"}],
    "is_amendment": False,
    "is_draft": False,
}

SAMPLE_MAPPINGS = [
    {
        "requirement": "Establish a separate deduction code",
        "object_class": "Deduction",
        "operation_type": "CREATE",
        "executable_by": "hcm_agent",
        "applies_to": ["all"],
        "parameters": {"rate": 0.008},
        "unknowns": [],
        "citations": [
            {
                "source_identifier": "mn-payroll-tax.pdf",
                "page": 1,
                "section": "§1",
                "excerpt": "Employers shall establish a separate deduction code...",
            }
        ],
    }
]


# ── Scanner ───────────────────────────────────────────────────────────────────

from agents.llm.prompts.base import GROUNDING_INSTRUCTION
from agents.llm.prompts.scanner import scanner_system_prompt, scanner_user_prompt


def test_scanner_system_prompt_is_string():
    assert isinstance(scanner_system_prompt(), str)


def test_scanner_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in scanner_system_prompt()


def test_scanner_system_prompt_contains_effective_dates_field():
    assert "effective_dates" in scanner_system_prompt()


def test_scanner_system_prompt_contains_jurisdiction_field():
    assert "jurisdiction" in scanner_system_prompt()


def test_scanner_system_prompt_contains_is_amendment_field():
    assert "is_amendment" in scanner_system_prompt()


def test_scanner_system_prompt_contains_cross_references_field():
    assert "cross_references" in scanner_system_prompt()


def test_scanner_system_prompt_contains_warnings_field():
    assert "warnings" in scanner_system_prompt()


def test_scanner_user_prompt_contains_source_identifier():
    prompt = scanner_user_prompt(chunks=SAMPLE_CHUNKS, source_identifier="mn-payroll-tax.pdf")
    assert "mn-payroll-tax.pdf" in prompt


def test_scanner_user_prompt_contains_chunk_text():
    prompt = scanner_user_prompt(chunks=SAMPLE_CHUNKS, source_identifier="test.pdf")
    assert "separate deduction code" in prompt


def test_scanner_user_prompt_numbers_each_chunk():
    prompt = scanner_user_prompt(chunks=SAMPLE_CHUNKS, source_identifier="test.pdf")
    assert "Chunk 1" in prompt
    assert "Chunk 2" in prompt


def test_scanner_user_prompt_empty_chunks_does_not_raise():
    prompt = scanner_user_prompt(chunks=[], source_identifier="test.pdf")
    assert isinstance(prompt, str)
    assert "test.pdf" in prompt
```

- [ ] **Step 2: Run — verify Scanner tests fail**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_prompts.py -v
```

Expected: `ModuleNotFoundError: No module named 'agents.llm.prompts'`

- [ ] **Step 3: Create `agents/llm/prompts/base.py`**

```python
"""Shared prompt components used in every agent system prompt."""
from __future__ import annotations

GROUNDING_INSTRUCTION = (
    "CRITICAL GROUNDING RULE: You must derive ALL factual claims, requirements, dates, "
    "rates, classifications, and obligations EXCLUSIVELY from the document content "
    "provided to you in this message. Do NOT use your training knowledge for any legal "
    "interpretation, regulation specifics, jurisdiction rules, or compliance requirements. "
    "Every fact you state must be directly traceable to text in the provided document "
    "chunks. If the document does not address something, state that explicitly — never "
    "infer from training data."
)

JSON_FORMAT_INSTRUCTION = (
    "Respond ONLY with valid JSON. Do not include markdown code fences, preamble, "
    "explanations, or any text outside the JSON object."
)
```

- [ ] **Step 4: Create `agents/llm/prompts/scanner.py`**

```python
"""Scanner agent prompt templates.

The Scanner extracts document metadata:
  effective_dates, jurisdiction, issuing_authority, is_draft, is_amendment,
  amends_regulation, cross_references, warnings
"""
from __future__ import annotations

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM = (
    "You are a regulatory document scanner. Your role is to extract structured "
    "metadata from regulatory document text.\n\n"
    + GROUNDING_INSTRUCTION
    + "\n\n"
    + JSON_FORMAT_INSTRUCTION
    + "\n\n"
    "Return a JSON object with this exact schema:\n"
    "{\n"
    '  "effective_dates": [\n'
    '    {"sections": "<section range or \'all\'>", "date": "<YYYY-MM-DD>"}\n'
    "  ],\n"
    '  "jurisdiction": "<state abbreviation, country code, or \'federal\'>",\n'
    '  "issuing_authority": "<name of the issuing agency or body>",\n'
    '  "is_draft": <true|false>,\n'
    '  "is_amendment": <true|false>,\n'
    '  "amends_regulation": "<name/number of amended regulation, or null>",\n'
    '  "cross_references": ["<citation text of each external regulation referenced>"],\n'
    '  "warnings": ["<anomaly description: past date, missing authority, draft, etc.>"]\n'
    "}\n\n"
    "Rules:\n"
    "- effective_dates: List every date that governs when requirements take effect. "
    "Use YYYY-MM-DD. If a section has its own date, list it separately.\n"
    "- jurisdiction: Use standard abbreviations (e.g., MN, CA, federal).\n"
    "- is_draft: true if document contains 'DRAFT', 'PROPOSED', or 'FOR COMMENT'.\n"
    "- is_amendment: true if document modifies an existing regulation "
    "('amends', 'replaces section', 'adds subsection').\n"
    "- cross_references: Only external regulations, not sections within this document.\n"
    "- warnings: Flag past effective dates, missing authority, draft status, "
    "or any structural anomaly."
)


def scanner_system_prompt() -> str:
    """Return the Scanner agent system prompt."""
    return _SYSTEM


def scanner_user_prompt(*, chunks: list[str], source_identifier: str) -> str:
    """Return the Scanner agent user prompt with document chunks embedded.

    Args:
        chunks: Document text chunks to analyse.
        source_identifier: Filename or URL of the source document.

    Returns:
        Formatted user prompt string.
    """
    if chunks:
        chunks_text = "\n\n---\n\n".join(
            f"[Chunk {i + 1}]\n{chunk}" for i, chunk in enumerate(chunks)
        )
    else:
        chunks_text = "(no chunks provided)"

    return (
        f"Source document: {source_identifier}\n\n"
        f"Document chunks to analyse:\n\n{chunks_text}"
    )
```

- [ ] **Step 5: Create `agents/llm/prompts/__init__.py`**

```python
from agents.llm.prompts.scanner import scanner_system_prompt, scanner_user_prompt
from agents.llm.prompts.interpreter import interpreter_system_prompt, interpreter_user_prompt
from agents.llm.prompts.clarification import (
    clarification_system_prompt,
    clarification_user_prompt,
)
from agents.llm.prompts.risk import risk_system_prompt, risk_user_prompt
from agents.llm.prompts.reviewer import reviewer_system_prompt, reviewer_user_prompt

__all__ = [
    "scanner_system_prompt",
    "scanner_user_prompt",
    "interpreter_system_prompt",
    "interpreter_user_prompt",
    "clarification_system_prompt",
    "clarification_user_prompt",
    "risk_system_prompt",
    "risk_user_prompt",
    "reviewer_system_prompt",
    "reviewer_user_prompt",
]
```

Note: `prompts/__init__.py` imports all five modules. This means all prompt modules must exist before this file can be imported. Create stub files for interpreter, clarification, risk, and reviewer now so the import doesn't fail:

```bash
# In agents/llm/prompts/ — create stubs (content added in Tasks 7-8)
```

Each stub needs exactly these contents temporarily (replaced fully in Tasks 7-8):

`agents/llm/prompts/interpreter.py` stub:
```python
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

def interpreter_system_prompt(*, taxonomy_yaml: str) -> str:
    raise NotImplementedError

def interpreter_user_prompt(*, chunks, source_identifier, document_metadata) -> str:
    raise NotImplementedError
```

`agents/llm/prompts/clarification.py` stub:
```python
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

def clarification_system_prompt() -> str:
    raise NotImplementedError

def clarification_user_prompt(*, unknowns, source_identifier, mappings) -> str:
    raise NotImplementedError
```

`agents/llm/prompts/risk.py` stub:
```python
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

def risk_system_prompt(*, baseline_policy: str) -> str:
    raise NotImplementedError

def risk_user_prompt(*, mappings, source_identifier, document_metadata) -> str:
    raise NotImplementedError
```

`agents/llm/prompts/reviewer.py` stub:
```python
from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

def reviewer_system_prompt(*, taxonomy_yaml: str) -> str:
    raise NotImplementedError

def reviewer_user_prompt(*, mappings, conflicts, clarifications, source_identifier, document_metadata) -> str:
    raise NotImplementedError
```

- [ ] **Step 6: Run — verify Scanner prompt tests pass**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_prompts.py -v -k "scanner"
```

Expected: All 11 scanner tests pass.

- [ ] **Step 7: Commit**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/llm/prompts/
git commit -m "feat(agents): prompt base (GROUNDING_INSTRUCTION) and Scanner prompt templates"
```

---

## Task 7: Interpreter + Clarification Prompts

**Files:**
- Modify: `agents/llm/prompts/interpreter.py` (replace stub with full implementation)
- Modify: `agents/llm/prompts/clarification.py` (replace stub)
- Modify: `agents/tests/test_llm_prompts.py` (append Interpreter + Clarification sections)

- [ ] **Step 1: Append Interpreter and Clarification tests to `agents/tests/test_llm_prompts.py`**

```python
from agents.llm.prompts.interpreter import interpreter_system_prompt, interpreter_user_prompt
from agents.llm.prompts.clarification import clarification_system_prompt, clarification_user_prompt


# ── Interpreter ───────────────────────────────────────────────────────────────

def test_interpreter_system_prompt_is_string():
    assert isinstance(interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY), str)


def test_interpreter_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_taxonomy():
    prompt = interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)
    assert "Deduction" in prompt


def test_interpreter_system_prompt_contains_object_class_field():
    assert "object_class" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_operation_type_field():
    assert "operation_type" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_executable_by_field():
    assert "executable_by" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_system_prompt_contains_citations_field():
    assert "citations" in interpreter_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_interpreter_user_prompt_contains_source_identifier():
    prompt = interpreter_user_prompt(
        chunks=SAMPLE_CHUNKS,
        source_identifier="mn-payroll-tax.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_interpreter_user_prompt_contains_jurisdiction():
    prompt = interpreter_user_prompt(
        chunks=SAMPLE_CHUNKS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "MN" in prompt


def test_interpreter_user_prompt_contains_chunk_text():
    prompt = interpreter_user_prompt(
        chunks=SAMPLE_CHUNKS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "separate deduction code" in prompt


def test_interpreter_user_prompt_empty_chunks_does_not_raise():
    prompt = interpreter_user_prompt(
        chunks=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert isinstance(prompt, str)


# ── Clarification ─────────────────────────────────────────────────────────────

def test_clarification_system_prompt_is_string():
    assert isinstance(clarification_system_prompt(), str)


def test_clarification_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in clarification_system_prompt()


def test_clarification_system_prompt_contains_question_types():
    prompt = clarification_system_prompt()
    assert "single_choice" in prompt
    assert "multi_choice" in prompt
    assert "free_text" in prompt


def test_clarification_system_prompt_contains_classification_set():
    prompt = clarification_system_prompt()
    assert "full_time_nonexempt" in prompt
    assert "part_time" in prompt


def test_clarification_system_prompt_contains_skippable_field():
    assert "skippable" in clarification_system_prompt()


def test_clarification_user_prompt_contains_unknown():
    prompt = clarification_user_prompt(
        unknowns=["Missing rate value in §3.2"],
        source_identifier="test.pdf",
        mappings=SAMPLE_MAPPINGS,
    )
    assert "Missing rate value" in prompt


def test_clarification_user_prompt_contains_source_identifier():
    prompt = clarification_user_prompt(
        unknowns=["Some unknown"],
        source_identifier="mn-payroll-tax.pdf",
        mappings=SAMPLE_MAPPINGS,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_clarification_user_prompt_empty_unknowns_does_not_raise():
    prompt = clarification_user_prompt(
        unknowns=[],
        source_identifier="test.pdf",
        mappings=[],
    )
    assert isinstance(prompt, str)
```

- [ ] **Step 2: Run — verify Interpreter + Clarification tests fail**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_prompts.py -v -k "interpreter or clarification"
```

Expected: Tests fail with `NotImplementedError` (stubs raise it).

- [ ] **Step 3: Replace stub with full `agents/llm/prompts/interpreter.py`**

```python
"""Interpreter agent prompt templates.

The Interpreter maps each regulatory requirement to an HR object class and
operation type from the taxonomy, producing the mappings[] pipeline state.
"""
from __future__ import annotations

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM_TEMPLATE = (
    "You are a regulatory compliance interpreter. Your role is to map each legal "
    "requirement in a regulation to HR object classes and operations from the "
    "provided HR taxonomy.\n\n"
    "{grounding_instruction}\n\n"
    "{json_format_instruction}\n\n"
    "HR TAXONOMY:\n{taxonomy_yaml}\n\n"
    "MAPPING RULES:\n"
    "1. Create one mapping entry per distinct compliance requirement.\n"
    "2. object_class must be exactly one of the classes in the taxonomy.\n"
    "3. operation_type must be one of: CREATE, UPDATE, CONFIGURE, ACTIVATE, "
    "DEACTIVATE, VALIDATE, ASSIGN.\n"
    "4. executable_by: 'hcm_agent' for HCM-Executable classes; 'human' for "
    "Human-Executable classes.\n"
    "5. applies_to: Map regulation language to the fixed classification set: "
    "all, full_time_exempt, full_time_nonexempt, part_time, seasonal, temporary, "
    "contractor, intern. Use [\"all\"] when the regulation is silent.\n"
    "6. unknowns: List any values you cannot determine from the document text "
    "(missing rates, ambiguous dates, unclear classifications). These become "
    "Clarification Agent questions.\n"
    "7. Every mapping MUST include at least one citation with an exact excerpt.\n\n"
    "Return a JSON object:\n"
    "{\n"
    '  "mappings": [\n'
    "    {\n"
    '      "requirement": "<plain English description of the legal requirement>",\n'
    '      "object_class": "<from taxonomy>",\n'
    '      "operation_type": "<from taxonomy>",\n'
    '      "executable_by": "<hcm_agent|human>",\n'
    '      "applies_to": ["<classification>"],\n'
    '      "parameters": {"<param>": "<value or null if unknown>"},\n'
    '      "unknowns": ["<missing/ambiguous value description>"],\n'
    '      "citations": [\n'
    "        {\n"
    '          "source_identifier": "<filename or URL>",\n'
    '          "page": <integer or null>,\n'
    '          "section": "<section identifier or null>",\n'
    '          "excerpt": "<exact text from document>"\n'
    "        }\n"
    "      ]\n"
    "    }\n"
    "  ]\n"
    "}"
)


def interpreter_system_prompt(*, taxonomy_yaml: str) -> str:
    """Return the Interpreter agent system prompt with the HR taxonomy injected.

    Args:
        taxonomy_yaml: Full contents of agents/hr_taxonomy.yaml.

    Returns:
        Formatted system prompt string.
    """
    return _SYSTEM_TEMPLATE.format(
        grounding_instruction=GROUNDING_INSTRUCTION,
        json_format_instruction=JSON_FORMAT_INSTRUCTION,
        taxonomy_yaml=taxonomy_yaml,
    )


def interpreter_user_prompt(
    *,
    chunks: list[str],
    source_identifier: str,
    document_metadata: dict,
) -> str:
    """Return the Interpreter agent user prompt.

    Args:
        chunks: Document text chunks to interpret.
        source_identifier: Source document filename or URL.
        document_metadata: Output from the Scanner agent.

    Returns:
        Formatted user prompt string.
    """
    metadata_lines = [
        f"Jurisdiction: {document_metadata.get('jurisdiction', 'unknown')}",
        f"Issuing authority: {document_metadata.get('issuing_authority', 'unknown')}",
        f"Effective dates: {document_metadata.get('effective_dates', [])}",
        f"Is amendment: {document_metadata.get('is_amendment', False)}",
    ]
    metadata_text = "\n".join(metadata_lines)

    if chunks:
        chunks_text = "\n\n---\n\n".join(
            f"[Chunk {i + 1}]\n{chunk}" for i, chunk in enumerate(chunks)
        )
    else:
        chunks_text = "(no chunks provided)"

    return (
        f"Source document: {source_identifier}\n\n"
        f"Document metadata:\n{metadata_text}\n\n"
        f"Document chunks to interpret:\n\n{chunks_text}"
    )
```

- [ ] **Step 4: Replace stub with full `agents/llm/prompts/clarification.py`**

```python
"""Clarification agent prompt templates.

The Clarification agent converts unknown/ambiguous values from the Interpreter
into structured questions for HR professionals.
"""
from __future__ import annotations

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM = (
    "You are a compliance clarification specialist. Your role is to convert a list "
    "of unknown or ambiguous values from a regulatory mapping into structured "
    "clarification questions for HR professionals.\n\n"
    + GROUNDING_INSTRUCTION
    + "\n\n"
    + JSON_FORMAT_INSTRUCTION
    + "\n\n"
    "RULES:\n"
    "1. Create one clarification question per unknown value.\n"
    "2. question_type:\n"
    "   - 'single_choice': exactly one answer from a fixed list\n"
    "   - 'multi_choice': one or more answers from a fixed list\n"
    "   - 'free_text': open-ended (use only when no fixed set applies)\n"
    "3. For employee classification questions, always use 'multi_choice' with "
    "options from the fixed set: all, full_time_exempt, full_time_nonexempt, "
    "part_time, seasonal, temporary, contractor, intern.\n"
    "4. options: Pre-populate with choices from the document and HCM defaults. "
    "Leave [] only for free_text questions.\n"
    "5. context_excerpt: Exact quote from the document that surfaced the ambiguity.\n"
    "6. Every question is skippable (skippable is always true).\n\n"
    "Return a JSON object:\n"
    "{\n"
    '  "clarifications": [\n'
    "    {\n"
    '      "parameter": "<name of the missing value, e.g. applies_to.classifications>",\n'
    '      "context_excerpt": "<exact quote from document>",\n'
    '      "source_identifier": "<filename or URL>",\n'
    '      "page": <integer or null>,\n'
    '      "section": "<section identifier or null>",\n'
    '      "question_type": "<single_choice|multi_choice|free_text>",\n'
    '      "options": ["<option>"],\n'
    '      "skippable": true\n'
    "    }\n"
    "  ]\n"
    "}"
)


def clarification_system_prompt() -> str:
    """Return the Clarification agent system prompt."""
    return _SYSTEM


def clarification_user_prompt(
    *,
    unknowns: list[str],
    source_identifier: str,
    mappings: list[dict],
) -> str:
    """Return the Clarification agent user prompt.

    Args:
        unknowns: Unknown/ambiguous value descriptions collected by the Interpreter.
        source_identifier: Source document filename or URL.
        mappings: Interpreter mappings (for context).

    Returns:
        Formatted user prompt string.
    """
    if unknowns:
        unknowns_text = "\n".join(f"- {u}" for u in unknowns)
    else:
        unknowns_text = "(none — no clarification questions needed)"

    mapping_summary = "\n".join(
        f"- {m.get('requirement', '')} → "
        f"{m.get('object_class', '')} {m.get('operation_type', '')}"
        for m in mappings
    )
    if not mapping_summary:
        mapping_summary = "(no mappings)"

    return (
        f"Source document: {source_identifier}\n\n"
        f"Unknown or ambiguous values requiring clarification:\n{unknowns_text}\n\n"
        f"Interpreter mapping context:\n{mapping_summary}"
    )
```

- [ ] **Step 5: Run — verify Interpreter + Clarification tests pass**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_prompts.py -v -k "interpreter or clarification"
```

Expected: All 19 tests pass.

- [ ] **Step 6: Run full prompt test file**

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_prompts.py -v
```

Expected: 11 scanner + 19 interpreter/clarification = 30 tests pass. Risk/reviewer tests not yet added.

- [ ] **Step 7: Commit**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/llm/prompts/interpreter.py agents/llm/prompts/clarification.py agents/tests/test_llm_prompts.py
git commit -m "feat(agents): Interpreter and Clarification prompt templates"
```

---

## Task 8: Risk + Reviewer Prompts

**Files:**
- Modify: `agents/llm/prompts/risk.py` (replace stub)
- Modify: `agents/llm/prompts/reviewer.py` (replace stub)
- Modify: `agents/tests/test_llm_prompts.py` (append Risk + Reviewer sections)

- [ ] **Step 1: Append Risk and Reviewer tests to `agents/tests/test_llm_prompts.py`**

```python
from agents.llm.prompts.risk import risk_system_prompt, risk_user_prompt
from agents.llm.prompts.reviewer import reviewer_system_prompt, reviewer_user_prompt


# ── Risk ──────────────────────────────────────────────────────────────────────

def test_risk_system_prompt_is_string():
    assert isinstance(risk_system_prompt(baseline_policy=SAMPLE_POLICY), str)


def test_risk_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in risk_system_prompt(baseline_policy=SAMPLE_POLICY)


def test_risk_system_prompt_contains_baseline_policy():
    prompt = risk_system_prompt(baseline_policy=SAMPLE_POLICY)
    assert "FLSA minimum wage" in prompt


def test_risk_system_prompt_contains_severity_levels():
    prompt = risk_system_prompt(baseline_policy=SAMPLE_POLICY)
    assert "blocking" in prompt
    assert "warning" in prompt
    assert "informational" in prompt


def test_risk_system_prompt_contains_conflict_schema():
    prompt = risk_system_prompt(baseline_policy=SAMPLE_POLICY)
    assert "conflicts" in prompt
    assert "conflict_description" in prompt


def test_risk_user_prompt_contains_source_identifier():
    prompt = risk_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        source_identifier="mn-payroll-tax.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_risk_user_prompt_contains_jurisdiction():
    prompt = risk_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "MN" in prompt


def test_risk_user_prompt_contains_mapping_object_class():
    prompt = risk_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "Deduction" in prompt


def test_risk_user_prompt_empty_mappings_does_not_raise():
    prompt = risk_user_prompt(
        mappings=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert isinstance(prompt, str)


# ── Reviewer ──────────────────────────────────────────────────────────────────

def test_reviewer_system_prompt_is_string():
    assert isinstance(reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY), str)


def test_reviewer_system_prompt_contains_grounding_instruction():
    assert GROUNDING_INSTRUCTION in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_taxonomy():
    prompt = reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)
    assert "Deduction" in prompt


def test_reviewer_system_prompt_contains_evals_field():
    assert "evals" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_output_gate_field():
    assert "output_gate" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_execution_owner_field():
    assert "execution_owner" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_intent_field():
    assert "intent" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_system_prompt_contains_insight_field():
    assert "insight" in reviewer_system_prompt(taxonomy_yaml=SAMPLE_TAXONOMY)


def test_reviewer_user_prompt_contains_source_identifier():
    prompt = reviewer_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        conflicts=[],
        clarifications=[],
        source_identifier="mn-payroll-tax.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "mn-payroll-tax.pdf" in prompt


def test_reviewer_user_prompt_contains_mappings():
    prompt = reviewer_user_prompt(
        mappings=SAMPLE_MAPPINGS,
        conflicts=[],
        clarifications=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert "Deduction" in prompt


def test_reviewer_user_prompt_empty_inputs_does_not_raise():
    prompt = reviewer_user_prompt(
        mappings=[],
        conflicts=[],
        clarifications=[],
        source_identifier="test.pdf",
        document_metadata=SAMPLE_METADATA,
    )
    assert isinstance(prompt, str)
```

- [ ] **Step 2: Run — verify Risk + Reviewer tests fail**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_prompts.py -v -k "risk or reviewer"
```

Expected: Tests fail with `NotImplementedError` (stubs).

- [ ] **Step 3: Replace stub with full `agents/llm/prompts/risk.py`**

```python
"""Risk agent prompt templates.

The Risk agent compares regulatory mappings against the baseline policy
(and optional company policy) to identify conflicts, gaps, and risks.
"""
from __future__ import annotations

import json as _json

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM_TEMPLATE = (
    "You are a compliance risk analyst. Your role is to compare regulatory mappings "
    "against the provided policy rules and identify conflicts, gaps, and risks.\n\n"
    "{grounding_instruction}\n\n"
    "{json_format_instruction}\n\n"
    "BASELINE POLICY RULES:\n{baseline_policy}\n\n"
    "CONFLICT SEVERITY LEVELS:\n"
    "- 'blocking': Regulation directly contradicts existing policy in a way that "
    "requires resolution before implementation.\n"
    "- 'warning': Potential conflict or gap that should be reviewed but does not "
    "block implementation.\n"
    "- 'informational': A difference to be aware of; no action required.\n\n"
    "For each conflict, provide citations from BOTH the regulation AND the policy "
    "rule it conflicts with. If there are no conflicts, return {\"conflicts\": []}.\n\n"
    "Return a JSON object:\n"
    "{{\n"
    '  "conflicts": [\n'
    "    {{\n"
    '      "rule": "<the policy rule being violated>",\n'
    '      "conflict_description": "<plain English description>",\n'
    '      "severity": "<blocking|warning|informational>",\n'
    '      "citations": [\n'
    "        {{\n"
    '          "source_identifier": "<filename or URL>",\n'
    '          "page": <integer or null>,\n'
    '          "section": "<section identifier or null>",\n'
    '          "excerpt": "<exact supporting text>"\n'
    "        }}\n"
    "      ]\n"
    "    }}\n"
    "  ]\n"
    "}}"
)


def risk_system_prompt(*, baseline_policy: str) -> str:
    """Return the Risk agent system prompt with baseline policy injected.

    Args:
        baseline_policy: Full contents of agents/policies/baseline.yaml.

    Returns:
        Formatted system prompt string.
    """
    return _SYSTEM_TEMPLATE.format(
        grounding_instruction=GROUNDING_INSTRUCTION,
        json_format_instruction=JSON_FORMAT_INSTRUCTION,
        baseline_policy=baseline_policy,
    )


def risk_user_prompt(
    *,
    mappings: list[dict],
    source_identifier: str,
    document_metadata: dict,
) -> str:
    """Return the Risk agent user prompt.

    Args:
        mappings: Mappings produced by the Interpreter agent.
        source_identifier: Source document filename or URL.
        document_metadata: Scanner agent output.

    Returns:
        Formatted user prompt string.
    """
    return (
        f"Source document: {source_identifier}\n"
        f"Jurisdiction: {document_metadata.get('jurisdiction', 'unknown')}\n\n"
        f"Regulatory mappings to check for policy conflicts:\n"
        f"{_json.dumps(mappings, indent=2)}"
    )
```

- [ ] **Step 4: Replace stub with full `agents/llm/prompts/reviewer.py`**

```python
"""Reviewer agent prompt templates.

The Reviewer assembles the canonical, agent-executable task specification from
mappings and conflicts — generating title, intent, insight, operation, evals,
and output_gate for each step.
"""
from __future__ import annotations

import json as _json

from agents.llm.prompts.base import GROUNDING_INSTRUCTION, JSON_FORMAT_INSTRUCTION

_SYSTEM_TEMPLATE = (
    "You are a compliance workflow reviewer. Your role is to assemble a canonical, "
    "agent-executable task specification from regulatory mappings and conflict findings.\n\n"
    "{grounding_instruction}\n\n"
    "{json_format_instruction}\n\n"
    "HR TAXONOMY (use for execution_owner lookup by object_class):\n{taxonomy_yaml}\n\n"
    "TASK SPECIFICATION RULES:\n"
    "1. title: Short imperative label (e.g., 'Create Minnesota Payroll Tax Deduction').\n"
    "2. intent: Plain-English explanation of why the step exists. Cite from document "
    "where possible. Set inferred: true if derived from taxonomy context only.\n"
    "3. insight: Compliance consequence — what risk arises if the step is wrong or "
    "skipped. Cite penalties or requirements where stated.\n"
    "4. operation.parameters: Values must come from the document. Do not invent values.\n"
    "5. execution_owner.recommended_role: Look up from the taxonomy by object_class. "
    "Do not generate freeform roles.\n"
    "6. evals: One eval per critical parameter + one per postcondition. "
    "check_target is platform-agnostic (object_class + field + expected_value).\n"
    "7. output_gate.on_failure: 'halt_and_escalate' if other steps depend on this one; "
    "'continue_with_flag' if it has no dependents.\n"
    "8. clarification_status: 'resolved' if all parameters known; 'skipped' if any "
    "clarification was skipped.\n"
    "9. known_ambiguities: Populate from skipped clarifications affecting this step.\n"
    "10. Every step MUST have at least one citation. Steps with inferred: true are exempt.\n\n"
    "Return a JSON object:\n"
    "{{\n"
    '  "task_steps": [\n'
    "    {{\n"
    '      "step_number": <integer>,\n'
    '      "executable_by": "<hcm_agent|human|both>",\n'
    '      "execution_owner": {{\n'
    '        "recommended_role": "<role from taxonomy>",\n'
    '        "rationale": "<one sentence>",\n'
    '        "executable_by": "<hcm_agent|human|both>"\n'
    "      }},\n"
    '      "title": "<imperative label>",\n'
    '      "intent": "<plain English why>",\n'
    '      "insight": "<compliance consequence>",\n'
    '      "operation": {{\n'
    '        "type": "<operation_type>",\n'
    '        "object_class": "<from taxonomy>",\n'
    '        "parameters": {{}},\n'
    '        "constraints": {{}}\n'
    "      }},\n"
    '      "preconditions": ["<condition>"],\n'
    '      "postconditions": ["<condition>"],\n'
    '      "inferred": <true|false>,\n'
    '      "clarification_status": "<resolved|skipped|pending>",\n'
    '      "known_ambiguities": [],\n'
    '      "citations": [\n'
    "        {{\n"
    '          "source_identifier": "<filename or URL>",\n'
    '          "page": <integer or null>,\n'
    '          "section": "<section or null>",\n'
    '          "excerpt": "<exact text>"\n'
    "        }}\n"
    "      ],\n"
    '      "evals": [\n'
    "        {{\n"
    '          "eval_id": "<step_N_eval_M>",\n'
    '          "check": "<human-readable check description>",\n'
    '          "check_target": {{\n'
    '            "object_class": "<from taxonomy>",\n'
    '            "object_identifier": "<value or null>",\n'
    '            "field": "<field name>",\n'
    '            "expected_value": "<value>"\n'
    "          }},\n"
    '          "citation": {{"source_identifier": "<>", "page": null, "section": null}},\n'
    '          "on_failure": {{\n'
    '            "action": "<retry|halt_and_escalate|continue_with_flag>",\n'
    '            "max_retries": 3,\n'
    '            "retry_instruction": "<specific retry guidance>"\n'
    "          }}\n"
    "        }}\n"
    "      ],\n"
    '      "output_gate": {{\n'
    '        "condition": "all_evals_pass",\n'
    '        "on_failure": "<halt_and_escalate|continue_with_flag>",\n'
    '        "escalation_message": "<message for human reviewer>"\n'
    "      }}\n"
    "    }}\n"
    "  ],\n"
    '  "risk_flags": [\n'
    "    {{\n"
    '      "severity": "<blocking|warning|informational>",\n'
    '      "description": "<description>",\n'
    '      "citations": [],\n'
    '      "acknowledged": false\n'
    "    }}\n"
    "  ]\n"
    "}}"
)


def reviewer_system_prompt(*, taxonomy_yaml: str) -> str:
    """Return the Reviewer agent system prompt with taxonomy injected.

    Args:
        taxonomy_yaml: Full contents of agents/hr_taxonomy.yaml.

    Returns:
        Formatted system prompt string.
    """
    return _SYSTEM_TEMPLATE.format(
        grounding_instruction=GROUNDING_INSTRUCTION,
        json_format_instruction=JSON_FORMAT_INSTRUCTION,
        taxonomy_yaml=taxonomy_yaml,
    )


def reviewer_user_prompt(
    *,
    mappings: list[dict],
    conflicts: list[dict],
    clarifications: list[dict],
    source_identifier: str,
    document_metadata: dict,
) -> str:
    """Return the Reviewer agent user prompt.

    Args:
        mappings: Interpreter mappings.
        conflicts: Risk agent conflict findings.
        clarifications: Clarification answers/skips.
        source_identifier: Source document filename or URL.
        document_metadata: Scanner agent output.

    Returns:
        Formatted user prompt string.
    """
    return (
        f"Source document: {source_identifier}\n"
        f"Jurisdiction: {document_metadata.get('jurisdiction', 'unknown')}\n"
        f"Effective dates: {document_metadata.get('effective_dates', [])}\n\n"
        f"Mappings:\n{_json.dumps(mappings, indent=2)}\n\n"
        f"Conflicts:\n{_json.dumps(conflicts, indent=2)}\n\n"
        f"Clarification answers:\n{_json.dumps(clarifications, indent=2)}"
    )
```

- [ ] **Step 5: Run — verify all prompt tests pass**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/test_llm_prompts.py -v
```

Expected: All ~50 tests pass (11 scanner + 19 interpreter/clarification + 20 risk/reviewer).

- [ ] **Step 6: Run full agent test suite (no Docker — local)**

```bash
LLM_API_KEY=test INTERNAL_CALLBACK_SECRET=test pytest tests/ -v
```

Expected: 64 existing + ~50 new = ~114 tests pass.

- [ ] **Step 7: Commit**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git add agents/llm/prompts/risk.py agents/llm/prompts/reviewer.py agents/tests/test_llm_prompts.py
git commit -m "feat(agents): Risk and Reviewer prompt templates — all agent prompts complete"
```

---

## Task 9: Docker Rebuild + Full Test Suite + PR

**Files:** None (build verification only)

- [ ] **Step 1: Build the new Docker image with LLM SDK dependencies**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator\agents"
docker build -t cwg-agents-test .
```

This adds ~50MB for `anthropic`, `openai`, and `google-generativeai` (pure Python packages). No CUDA, no heavy native extensions beyond what's already present.

Expected: Build completes. Watch for any dependency conflict warnings.

- [ ] **Step 2: Run the full test suite in Docker**

```bash
docker run --rm -e LLM_API_KEY=test -e INTERNAL_CALLBACK_SECRET=test cwg-agents-test pytest agents/tests/ -v 2>&1
```

Expected:
```
========== N passed, 3 warnings in Xs ==========
```
Where N ≥ 114 (64 existing + ~50 new). Zero failures.

- [ ] **Step 3: If any test fails, diagnose and fix before proceeding**

Common failure modes:
- `ModuleNotFoundError: No module named 'anthropic'` → verify requirements.txt has the package and Docker was rebuilt
- `AssertionError` on model name → check default model constant in the adapter
- `AssertionError` in prompt test → check that GROUNDING_INSTRUCTION is included verbatim in the system prompt

- [ ] **Step 4: Push branch**

```bash
cd "D:\Documents\Claude\compliance-workflow-generator"
git push -u origin phase/3-llm-adapter
```

- [ ] **Step 5: Save this plan**

```bash
git add docs/superpowers/plans/2026-04-15-phase-3-llm-adapter.md
git commit -m "docs: add Phase 3 implementation plan"
git push
```

- [ ] **Step 6: Create PR**

```bash
gh pr create \
  --title "Phase 3: LLM adapter layer (Anthropic/OpenAI/Google) + agent prompt templates" \
  --base phase/2-document-ingestion \
  --body "$(cat <<'EOF'
## Summary

- Provider-agnostic `LLMAdapter` protocol with `get_llm(settings)` factory — selects Anthropic, OpenAI, or Google from `LLM_PROVIDER` env var
- `AnthropicAdapter`, `OpenAIAdapter`, `GoogleAdapter` — each wraps provider SDK errors as `LLMError`
- Prompt templates for all five agent nodes: Scanner, Interpreter, Clarification, Risk, Reviewer
- Every system prompt embeds `GROUNDING_INSTRUCTION` — model is forbidden from using training knowledge for legal facts
- `agents/hr_taxonomy.yaml` — platform-agnostic HR object taxonomy (14 object classes, 7 operation types, 8 employee classifications)
- `agents/policies/baseline.yaml` — ships with FLSA baselines; loaded by Risk Agent

## Test plan

- [ ] `docker run --rm -e LLM_API_KEY=test -e INTERNAL_CALLBACK_SECRET=test cwg-agents-test pytest agents/tests/ -v` passes ≥ 114 tests
- [ ] All adapter tests use mocked SDK clients (no real API calls)
- [ ] All prompt tests are pure string rendering (no mocking needed)
- [ ] Zero failures, zero errors

🤖 Generated with [Claude Code](https://claude.com/claude-code)
EOF
)"
```

---

## Self-Review

### 1. Spec Coverage

| Spec requirement | Task |
|---|---|
| Provider-agnostic LLM adapter (Anthropic/OpenAI/Google) | Tasks 2-5 |
| `.env`-based provider selection | Task 2 (`get_llm` reads `settings.llm_provider`) |
| Optional model override (`LLM_MODEL`) | Tasks 2-5 (empty string → provider default) |
| Prompt templates for each agent node | Tasks 6-8 |
| `GROUNDING_INSTRUCTION` in every system prompt | Tasks 6-8 (verified by tests) |
| `hr_taxonomy.yaml` | Task 1 |
| `policies/baseline.yaml` | Task 1 |
| Tests — no real API calls | Tasks 3-5 (all SDK calls mocked) |

All spec requirements covered. ✓

### 2. Placeholder Check

- No "TBD" or "implement later" — all code blocks are complete
- No "add error handling" without showing the code — error handling shown in every adapter
- No "similar to Task N" — all code is repeated in full per task
- No "write tests for the above" without test code — all test functions shown in full

Clean. ✓

### 3. Type Consistency

- `LLMAdapter.complete(*, system: str, user: str, temperature: float)` — consistent in Protocol, all three adapters, and prompt rendering expectations
- `AnthropicAdapter(api_key="k")` / `OpenAIAdapter(api_key="k")` / `GoogleAdapter(api_key="k")` — keyword-only `api_key`, optional `model` — consistent across factory and direct construction tests
- `scanner_user_prompt(*, chunks: list[str], source_identifier: str)` — consistent in stub placeholder, implementation, and test calls
- `interpreter_user_prompt(*, chunks, source_identifier, document_metadata)` — consistent in stub, implementation, and tests
- `clarification_user_prompt(*, unknowns, source_identifier, mappings)` — consistent
- `risk_user_prompt(*, mappings, source_identifier, document_metadata)` — consistent
- `reviewer_user_prompt(*, mappings, conflicts, clarifications, source_identifier, document_metadata)` — consistent

No type mismatches. ✓
