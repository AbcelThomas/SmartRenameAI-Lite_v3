"""Shared configuration for SmartRenameAI Lite."""

from pathlib import Path

OLLAMA_URL = "http://localhost:11434/api/chat"
# Keep the database outside any folder being renamed.
DEFAULT_DB_PATH = Path.home() / ".smartrenameai" / "smartrename.db"
DEFAULT_MODEL = "qwen2.5vl:7b"  # Ollama tag; see intelligence/model_registry.py for the full catalogue
MAX_CHARS = 3000

# Balanced naming: usually 2-4 meaningful words, excluding the extension.
MAX_WORDS = 4
MIN_WORDS = 2

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
CODE_EXTS = {".py", ".js", ".ts", ".java", ".c", ".cpp", ".sql"}
TEXT_EXTS = CODE_EXTS | {
    ".txt", ".md", ".csv", ".log", ".json", ".html"
}

# Remove these only when they add no useful meaning to a filename.
GENERIC_WORDS = {
    "example", "sample", "document", "file",
    "script", "screenshot", "display"
}
# These connective words rarely help a compact filename.
STOPWORDS = {
    "and", "to", "of", "with", "for", "the",
    "in", "on", "a", "an", "or", "by", "from"
}

SUMMARY_PROMPT = (
    "Describe in ONE sentence what this file is or does. Be specific: name the "
    "exact task, algorithm, topic, document type, product or person. "
    "Only use facts present in the content. If a visual identification is uncertain, "
    "state that uncertainty instead of guessing. "
    'Reply ONLY with JSON: {"summary": "<one sentence>"}'
)

FEW_SHOT = [
    ("Python script that trains a k-means model on customer data and plots the clusters",
     "kmeans_customer_clustering"),
    ("Invoice from Acme Corp for office supplies dated March 2024",
     "acme_office_invoice"),
    ("Lecture notes on binary search trees covering insertion and deletion",
     "binary_search_tree_notes"),
    ("Terminal window showing a pip install error for numpy",
     "numpy_install_error"),
    ("Resume of a software engineer with Python and Java experience",
     "software_engineer_resume"),
]
EXAMPLE_NAMES = {name for _, name in FEW_SHOT}

NAME_PROMPT = (
    "Create a balanced, descriptive filename from the file description. "
    "Use 2 to 4 meaningful words, lowercase, separated by underscores, with no extension. "
    "Keep the most identifying subject, topic, algorithm, tool, error, or document type. "
    "Prefer concise natural labels over long sentence-like filenames. "
    "Remove filler words such as 'with', 'the', 'in', 'and', and generic words such as "
    "'file', 'document', 'script', or 'screenshot' when they add no meaning. "
    "Do not remove important distinguishing details. Do not invent facts, dates, "
    "numbers, people, or technical terms that are not supported by the description. "
    "For uncertain visual identification, use the certain general subject rather than "
    "guessing a specific species or object. "
    'Reply ONLY with JSON: {"filename": "<name>"}\\n\\nExamples:\\n'
    + "\\n".join(f"{description} -> {name}" for description, name in FEW_SHOT)
)

SHORTEN_PROMPT = (
    "Rewrite this filename in a balanced style using 2 to 4 meaningful words. "
    "Keep the most identifying subject and distinguishing detail. Remove filler "
    "and generic words, but do not remove important technical terms. "
    "Lowercase, underscores, no extension. Do not invent details. "
    'Reply ONLY with JSON: {"filename": "<name>"}'
)
