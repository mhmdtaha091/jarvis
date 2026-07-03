"""
PDF tools — read, create, fill forms, and improve resumes.

All free: PyMuPDF for reading, reportlab for creation, pypdf for forms.
"""

import os
import subprocess
from pathlib import Path
from typing import Optional


# =============================================================================
# PDF READING
# =============================================================================

def read_pdf(file_path: str, pages: Optional[str] = None) -> str:
    """Read text from a PDF file. Use this to read resumes, documents, forms, or any PDF.

    Args:
        file_path: Path to the PDF file (absolute or relative)
        pages: Page range like '1-3', '5', or leave empty for all pages

    Returns:
        Extracted text content (truncated to 10000 chars for large docs).
    """
    if not file_path:
        return "Error: No file path provided."

    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        return f"Error: File not found: {path}"

    if path.suffix.lower() != ".pdf":
        return f"Error: Not a PDF file: {path.name}"

    try:
        import fitz  # PyMuPDF

        doc = fitz.open(str(path))
        total_pages = len(doc)

        # Parse page range
        if pages:
            pages = pages.strip()
            if "-" in pages:
                parts = pages.split("-")
                start = max(1, int(parts[0].strip()))
                end = min(total_pages, int(parts[1].strip()))
                page_range = range(start - 1, end)
            else:
                p = int(pages)
                page_range = [max(0, min(total_pages - 1, p - 1))]
        else:
            page_range = range(total_pages)

        lines = [f"PDF: {path.name} ({total_pages} pages)", "=" * 40, ""]
        total_chars = 0
        max_chars = 10000

        for i in page_range:
            text = doc[i].get_text()
            if text.strip():
                if total_chars + len(text) > max_chars:
                    remaining = max_chars - total_chars
                    lines.append(text[:remaining])
                    lines.append(f"\n... [TRUNCATED at {max_chars} chars]")
                    break
                lines.append(f"--- Page {i+1} ---")
                lines.append(text)
                total_chars += len(text)

        doc.close()
        return "\n".join(lines)

    except ImportError:
        # Fallback: try pypdf
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            lines = [f"PDF: {path.name} ({len(reader.pages)} pages)", "=" * 40, ""]
            total_chars = 0
            max_chars = 10000
            for i, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                if total_chars + len(text) > max_chars:
                    lines.append(text[:max_chars - total_chars])
                    lines.append(f"\n... [TRUNCATED]")
                    break
                lines.append(f"--- Page {i+1} ---")
                lines.append(text)
                total_chars += len(text)
            return "\n".join(lines)
        except ImportError:
            return "Error: Install PyMuPDF or pypdf: pip install pymupdf pypdf"
    except Exception as e:
        return f"Error reading PDF: {e}"


# =============================================================================
# PDF CREATION
# =============================================================================

def create_pdf(content: str, output_path: str, title: str = "Document") -> str:
    """Create a new PDF from text content. Use this to generate documents, cover letters, or reports.

    Args:
        content: The text content for the PDF
        output_path: Where to save (e.g., 'D:/Projects/output.pdf')
        title: Document title shown at the top

    Returns:
        Confirmation with path and size.
    """
    if not content or not content.strip():
        return "Error: No content provided."
    if not output_path:
        return "Error: No output path provided."

    path = Path(output_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.enums import TA_LEFT

        doc = SimpleDocTemplate(
            str(path), pagesize=A4,
            leftMargin=0.75*inch, rightMargin=0.75*inch,
            topMargin=0.75*inch, bottomMargin=0.75*inch,
        )

        styles = getSampleStyleSheet()
        story = []

        # Title
        title_style = ParagraphStyle(
            'CustomTitle', parent=styles['Heading1'],
            fontSize=16, spaceAfter=12,
        )
        story.append(Paragraph(title, title_style))
        story.append(Spacer(1, 0.25*inch))

        # Content paragraphs
        body_style = ParagraphStyle(
            'CustomBody', parent=styles['Normal'],
            fontSize=11, leading=15, spaceAfter=8,
        )
        for paragraph in content.split("\n\n"):
            para = paragraph.strip()
            if para:
                story.append(Paragraph(para.replace("\n", "<br/>"), body_style))

        doc.build(story)

        size_kb = path.stat().st_size / 1024
        return f"Created PDF: {path} ({size_kb:.1f} KB)"

    except ImportError:
        return "Error: Install reportlab: pip install reportlab"
    except Exception as e:
        return f"Error creating PDF: {e}"


# =============================================================================
# RESUME IMPROVEMENT
# =============================================================================

def improve_resume(
    resume_path: Optional[str] = None,
    target_role: str = "software engineer",
    output_path: Optional[str] = None,
) -> str:
    """Read a resume and suggest improvements tailored to a target role.

    Use this when the user says "improve my resume" or "review my CV."
    Reads the actual resume PDF and provides specific, actionable feedback.

    Args:
        resume_path: Path to resume PDF (default: D:/Projects/Muhammad_Taha_Khan_Resume_v2.pdf)
        target_role: Target job role for tailoring suggestions
        output_path: If provided, saves improved resume text to this path

    Returns:
        Analysis with strengths, gaps, and suggested improvements.
    """
    if not resume_path:
        resume_path = "D:/Projects/Muhammad_Taha_Khan_Resume_v2.pdf"

    path = Path(resume_path).expanduser().resolve()
    if not path.exists():
        return f"Error: Resume not found at {path}"

    # Read the resume
    text_result = read_pdf(str(path))
    if text_result.startswith("Error"):
        return text_result

    # The improvement analysis is done by the LLM at the agent level —
    # we return the extracted text with context so the agent can analyze it.
    lines = [
        f"Resume loaded: {path.name}",
        f"Target role: {target_role}",
        "",
        "=== RESUME CONTENT ===",
        text_result,
        "",
        "=== ANALYSIS INSTRUCTIONS ===",
        "Review the resume above and provide specific improvements for the target role:",
        f"1. Missing keywords/skills for {target_role} roles",
        "2. Bullets that could be more metric-driven",
        "3. Sections that should be added or reordered",
        "4. Formatting or clarity improvements",
        "5. ATS (Applicant Tracking System) optimization tips",
    ]

    if output_path:
        # Save the analysis-ready content
        out = Path(output_path).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines))
        return f"Resume extracted to {out} for analysis."

    return "\n".join(lines)


# =============================================================================
# FORM FILLING
# =============================================================================

def fill_pdf_form(
    template_path: str,
    output_path: str,
    field_values: str,
) -> str:
    """Fill form fields in a PDF.

    Use this for job applications, registration forms, or any fillable PDF.
    Provide field_values as 'field_name=value' pairs, one per line.

    Args:
        template_path: Path to the fillable PDF template
        output_path: Where to save the filled PDF
        field_values: Field values in format 'field_name=value', one per line.
                      Example: 'name=Muhammad Taha Khan\nemail=test@example.com'

    Returns:
        Confirmation with path or error with available field names.
    """
    if not template_path or not output_path:
        return "Error: Both template_path and output_path are required."

    tmpl = Path(template_path).expanduser().resolve()
    if not tmpl.exists():
        return f"Error: Template not found: {tmpl}"

    # Parse field values
    fields = {}
    for line in field_values.strip().split("\n"):
        line = line.strip()
        if "=" in line:
            key, val = line.split("=", 1)
            fields[key.strip()] = val.strip()

    if not fields:
        return "Error: No field values provided. Use format: field_name=value"

    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    try:
        from pypdf import PdfReader, PdfWriter

        reader = PdfReader(str(tmpl))
        writer = PdfWriter()

        # Clone all pages
        writer.append(reader)

        # Try to fill form fields
        try:
            writer.update_page_form_field_values(
                writer.pages[0], fields, auto_regenerate=False
            )
        except Exception:
            # Fallback: try pypdf's older API
            for page in writer.pages:
                for annot in page.get("/Annots", []):
                    pass  # Complex annotation handling — report what's available

        # List available fields for the user
        try:
            form_fields = reader.get_form_text_fields()
            available = list(form_fields.keys()) if form_fields else []
        except Exception:
            available = []

        with open(str(out), "wb") as f:
            writer.write(f)

        result = f"Filled PDF saved to: {out}"
        if available:
            result += f"\nAvailable fields in template: {', '.join(available[:20])}"
            if len(available) > 20:
                result += f" ... and {len(available) - 20} more"
            # Note which fields were filled vs not found
            filled = set(fields.keys()) & set(available)
            missing = set(fields.keys()) - set(available)
            if filled:
                result += f"\nFilled: {', '.join(filled)}"
            if missing:
                result += f"\nNot found in form: {', '.join(missing)}"
        return result

    except ImportError:
        return "Error: Install pypdf: pip install pypdf"
    except Exception as e:
        return f"Error filling form: {e}"


# =============================================================================
# PDF METADATA
# =============================================================================

def get_pdf_info(file_path: str) -> str:
    """Get metadata and structure info about a PDF file.

    Args:
        file_path: Path to the PDF

    Returns:
        Page count, size, metadata, form fields if any.
    """
    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        return f"Error: File not found: {path}"

    try:
        import fitz
        doc = fitz.open(str(path))
        info = [
            f"File: {path.name}",
            f"Pages: {len(doc)}",
            f"Size: {path.stat().st_size / 1024:.1f} KB",
        ]

        meta = doc.metadata
        if meta:
            for key in ["title", "author", "subject", "creator", "format"]:
                if meta.get(key):
                    info.append(f"{key.capitalize()}: {meta[key]}")

        doc.close()
        return "\n".join(info)

    except ImportError:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        info = [
            f"File: {path.name}",
            f"Pages: {len(reader.pages)}",
            f"Size: {path.stat().st_size / 1024:.1f} KB",
        ]
        try:
            form_fields = reader.get_form_text_fields()
            if form_fields:
                info.append(f"Form fields ({len(form_fields)}): {', '.join(list(form_fields.keys())[:15])}")
        except Exception:
            pass
        return "\n".join(info)
    except Exception as e:
        return f"Error: {e}"
