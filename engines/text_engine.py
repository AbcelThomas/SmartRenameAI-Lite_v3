"""Extract useful text from supported document and source-code files."""

import re
import sys
from pathlib import Path

from config import CODE_EXTS, MAX_CHARS, TEXT_EXTS


def code_digest(text: str) -> str:
    comments, imports, definitions = [], [], []

    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"(import|from)\s+\w", stripped) or stripped.startswith("#include"):
            imports.append(stripped)
        elif stripped.startswith(("#", "//")) and len(stripped) > 3 and not stripped.startswith("#!"):
            comments.append(stripped.lstrip("#/ ").strip())
        elif re.match(r"(def|class|function)\s+\w+", stripped):
            definitions.append(stripped.split("(")[0].strip())

    parts = []
    if comments:
        parts.append("Comments:\n" + "\n".join(comments[:40]))
    if imports:
        parts.append("Imports:\n" + "\n".join(imports[:15]))
    if definitions:
        parts.append("Functions/classes:\n" + "\n".join(definitions[:20]))
    parts.append("Code:\n" + text[:1500])
    return "\n\n".join(parts)[:MAX_CHARS]


def markdown_digest(text: str) -> str:
    headings = [
        line.strip() for line in text.splitlines()
        if line.lstrip().startswith("#")
    ]
    return (
        "Headings:\n" + "\n".join(headings[:25])
        + "\n\nText:\n" + text[:1500]
    )[:MAX_CHARS]


def _pptx_shape_text(shape, output: list[str]) -> None:
    try:
        if shape.shape_type == 6:  # grouped shape
            for child in shape.shapes:
                _pptx_shape_text(child, output)
            return
    except Exception:
        pass

    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        output.append(shape.text_frame.text)
    elif getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            output.append(" | ".join(cell.text for cell in row.cells))


def extract_text(path: Path) -> str:
    """Extract text from the formats supported by the original prototype."""
    extension = path.suffix.lower()

    if extension in TEXT_EXTS:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if extension in CODE_EXTS:
            return code_digest(text)
        if extension == ".md":
            return markdown_digest(text)
        return text[:MAX_CHARS]

    if extension == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("Install PDF support with: pip install pypdf") from exc

        extracted = ""
        for page in PdfReader(str(path)).pages[:5]:
            extracted += (page.extract_text() or "") + "\n"
            if len(extracted) > MAX_CHARS:
                break
        return extracted[:MAX_CHARS]

    if extension == ".docx":
        try:
            import docx
        except ImportError as exc:
            raise RuntimeError("Install DOCX support with: pip install python-docx") from exc

        headings, body = [], []
        for paragraph in docx.Document(str(path)).paragraphs:
            if not paragraph.text.strip():
                continue
            style = (paragraph.style.name or "") if paragraph.style is not None else ""
            target = headings if style.startswith(("Heading", "Title")) else body
            target.append(paragraph.text.strip())

        heading_text = "Headings:\n" + "\n".join(headings[:25]) + "\n\n" if headings else ""
        return (heading_text + "Text:\n" + "\n".join(body))[:MAX_CHARS]

    if extension == ".pptx":
        try:
            from pptx import Presentation
        except ImportError as exc:
            raise RuntimeError("Install PowerPoint support with: pip install python-pptx") from exc

        output = []
        for slide in Presentation(str(path)).slides:
            for shape in slide.shapes:
                _pptx_shape_text(shape, output)
            if sum(len(item) for item in output) > MAX_CHARS:
                break
        return "\n".join(output)[:MAX_CHARS]

    return ""
