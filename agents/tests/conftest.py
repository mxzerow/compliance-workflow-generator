"""
Shared pytest fixtures for agents test suite.

Provides:
  - sample_pdf_path:  a minimal valid PDF (2 pages) built with fpdf2
  - sample_txt_path:  a plain text regulation snippet (2 "pages" separated by form feed)
  - tmp_data_dir:     a temporary directory mimicking /data (uploads + graph subdirs)
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# PDF fixture — built with fpdf2 so the test suite has no binary blobs
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def sample_pdf_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return path to a 2-page PDF containing sample regulation text."""
    from fpdf import FPDF  # type: ignore[import]

    pdf = FPDF()
    pdf.set_auto_page_break(auto=False)

    # Page 1 — section heading + body
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "§1. Employment Provisions", ln=True)
    pdf.set_font("Helvetica", size=11)
    body_p1 = (
        "Employers shall establish a separate deduction code for the Minnesota "
        "Payroll Tax effective January 1, 2026. The rate is 0.8% of gross wages "
        "with an annual wage cap of $200,000. All full-time non-exempt and "
        "part-time employees are covered under this provision."
    )
    pdf.multi_cell(0, 7, body_p1)

    # Page 2 — posting obligation
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "§8. Notice Requirements", ln=True)
    pdf.set_font("Helvetica", size=11)
    body_p2 = (
        "Employers shall post notice of this tax in all work locations no later "
        "than 15 days before the effective date. Failure to post by the deadline "
        "exposes the employer to a $500 per-location penalty under §9.2."
    )
    pdf.multi_cell(0, 7, body_p2)

    out_dir = tmp_path_factory.mktemp("pdfs")
    pdf_path = out_dir / "sample_regulation.pdf"
    pdf.output(str(pdf_path))
    return pdf_path


# ---------------------------------------------------------------------------
# Plain-text fixture — form-feed (\f) separates logical "pages"
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def sample_txt_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return path to a plain-text regulation file with two sections."""
    content = (
        "§1. Employment Provisions\n\n"
        "Employers shall establish a separate deduction code for the Minnesota "
        "Payroll Tax effective January 1, 2026. The rate is 0.8% of gross wages.\n"
        "\f"  # form-feed acts as a page break signal
        "§8. Notice Requirements\n\n"
        "Employers shall post notice of this tax in all work locations no later "
        "than 15 days before the effective date.\n"
    )
    out_dir = tmp_path_factory.mktemp("txts")
    txt_path = out_dir / "sample_regulation.txt"
    txt_path.write_text(content, encoding="utf-8")
    return txt_path


# ---------------------------------------------------------------------------
# Temporary data directory fixture — fresh for each test
# ---------------------------------------------------------------------------

@pytest.fixture()
def tmp_data_dir(tmp_path: Path) -> Path:
    """Return a temporary /data-like directory with uploads/ and graph/ subdirs."""
    (tmp_path / "uploads").mkdir()
    (tmp_path / "graph").mkdir()
    return tmp_path
