"""Which files are documents."""

from doclife.globs import glob_match
from doclife.settings import Settings


def is_document(path: str, settings: Settings) -> bool:
    """Whether a /-separated path from the repo root is one of the repo's
    documents: include matches it and exclude doesn't."""
    return any(glob_match(p, path) for p in settings.include) and not any(
        glob_match(p, path) for p in settings.exclude
    )
