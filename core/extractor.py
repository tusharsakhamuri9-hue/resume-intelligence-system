"""
Extracts raw text plus structural/formatting signals from a resume file.
Supports .docx and .pdf. Structural signals (tables, images, fonts,
headers/footers, multi-column layout, scanned-PDF detection) matter a lot
for ATS-friendliness and can only be detected by looking at the file
itself, not just the extracted text.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import List

import docx
import pdfplumber


@dataclass
class ExtractionResult:
    text: str = ""
    file_type: str = ""
    page_or_section_count: int = 0
    has_tables: bool = False
    table_count: int = 0
    has_images: bool = False
    image_count: int = 0
    has_header_footer_content: bool = False
    distinct_fonts: List[str] = field(default_factory=list)
    distinct_font_sizes: List[float] = field(default_factory=list)
    likely_multi_column: bool = False
    likely_scanned: bool = False
    warnings: List[str] = field(default_factory=list)


def extract(file_path: str) -> ExtractionResult:
    ext = Path(file_path).suffix.lower()
    if ext == ".docx":
        return _extract_docx(file_path)
    elif ext == ".pdf":
        return _extract_pdf(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}. Use .docx or .pdf")


def _extract_docx(file_path: str) -> ExtractionResult:
    d = docx.Document(file_path)
    result = ExtractionResult(file_type="docx")

    paragraphs = [p.text for p in d.paragraphs]
    result.text = "\n".join(paragraphs)

    # Tables
    result.table_count = len(d.tables)
    result.has_tables = result.table_count > 0
    if result.has_tables:
        # Tables often hold text ATS parsers read out of order or miss entirely
        for t in d.tables:
            for row in t.rows:
                for cell in row.cells:
                    result.text += "\n" + cell.text

    # Images (inline shapes)
    result.image_count = len(d.inline_shapes)
    result.has_images = result.image_count > 0

    # Fonts used across runs
    fonts = set()
    sizes = set()
    for p in d.paragraphs:
        for run in p.runs:
            if run.font.name:
                fonts.add(run.font.name)
            if run.font.size:
                sizes.add(round(run.font.size.pt, 1))
    result.distinct_fonts = sorted(fonts)
    result.distinct_font_sizes = sorted(sizes)

    # Header / footer content (contact info hidden here is often missed by ATS)
    header_footer_text = []
    for section in d.sections:
        if section.header and any(p.text.strip() for p in section.header.paragraphs):
            header_footer_text.append("header")
        if section.footer and any(p.text.strip() for p in section.footer.paragraphs):
            header_footer_text.append("footer")
    result.has_header_footer_content = len(header_footer_text) > 0
    result.page_or_section_count = len(d.sections)

    if not result.text.strip():
        result.warnings.append(
            "No extractable text found in the .docx file — it may be empty or "
            "built entirely from images/text boxes, which ATS systems cannot read."
        )

    return result


def _largest_internal_gap(row):
    """Given a bool list of occupied bins, find the longest run of empty
    bins strictly between the first and last occupied bin. Returns
    (start, end, length) or None if no content / no internal gap."""
    occupied_idx = [i for i, v in enumerate(row) if v]
    if len(occupied_idx) < 2:
        return None
    first, last = occupied_idx[0], occupied_idx[-1]
    best = None
    run_start = None
    for i in range(first, last + 1):
        if not row[i]:
            if run_start is None:
                run_start = i
        else:
            if run_start is not None:
                length = i - run_start
                if best is None or length > best[2]:
                    best = (run_start, i, length)
                run_start = None
    if run_start is not None:
        length = (last + 1) - run_start
        if best is None or length > best[2]:
            best = (run_start, last + 1, length)
    return best


def _page_is_multi_column(page) -> bool:
    """Detects a genuine 2-column layout: most content-bearing horizontal
    strips of the page share a wide internal gap (no characters) at
    roughly the same x-position, with real content on both sides. Ordinary
    single-column paragraphs don't leave a gap of consistent width AND
    consistent position down most of the page, so this avoids false
    positives on normal ragged/justified text."""
    chars = page.chars
    if len(chars) < 200:
        return False

    width = page.width
    height = page.height
    n_bins = 40
    bin_w = width / n_bins
    n_strips = 14
    strip_h = height / n_strips
    min_gap_bins = max(3, int(n_bins * 0.12))  # gap must span >=12% of width

    occupied = [[False] * n_bins for _ in range(n_strips)]
    for ch in chars:
        b = min(int(ch["x0"] / bin_w), n_bins - 1)
        s = min(int(ch["top"] / strip_h), n_strips - 1)
        occupied[s][b] = True

    gap_positions = []
    strips_with_content = 0
    for row in occupied:
        if not any(row):
            continue
        strips_with_content += 1
        gap = _largest_internal_gap(row)
        if gap and gap[2] >= min_gap_bins:
            gap_positions.append(gap)

    if strips_with_content < 4 or not gap_positions:
        return False

    # Require most content strips to have a qualifying gap
    if len(gap_positions) / strips_with_content < 0.6:
        return False

    # Require the gap to sit in roughly the same place across strips
    # (median start position, tolerance of ~2 bins)
    starts = sorted(g[0] for g in gap_positions)
    median_start = starts[len(starts) // 2]
    consistent = sum(1 for g in gap_positions if abs(g[0] - median_start) <= 2)
    return (consistent / len(gap_positions)) >= 0.7


def _extract_pdf(file_path: str) -> ExtractionResult:
    result = ExtractionResult(file_type="pdf")
    full_text_parts = []
    total_chars_extracted = 0
    total_images = 0
    column_flag_votes = 0

    with pdfplumber.open(file_path) as pdf:
        result.page_or_section_count = len(pdf.pages)
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            full_text_parts.append(page_text)
            total_chars_extracted += len(page_text.strip())
            total_images += len(page.images)

            if _page_is_multi_column(page):
                column_flag_votes += 1

    result.text = "\n".join(full_text_parts)
    result.image_count = total_images
    result.has_images = total_images > 0
    result.has_tables = False  # pdfplumber table detection is unreliable for resumes; skip
    result.table_count = 0

    pages = max(result.page_or_section_count, 1)
    result.likely_multi_column = column_flag_votes >= max(1, pages // 2)

    # Scanned/image-based PDF heuristic: very little text relative to page count
    avg_chars_per_page = total_chars_extracted / pages
    result.likely_scanned = avg_chars_per_page < 40

    if result.likely_scanned:
        result.warnings.append(
            "Very little text could be extracted from this PDF. It may be a "
            "scanned image or a design-heavy file, which most ATS systems "
            "cannot read at all."
        )

    return result
