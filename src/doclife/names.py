"""Comparing file names with what people wrote about them (#14).

An accented letter can be one code point (NFC) or a letter and a combining
accent (NFD). Linux and Windows keep a name in whichever form it was
created; git on macOS gives names back composed. Names are compared in one
form, and otherwise left as git gives them, since only that form opens the
file.
"""

import unicodedata

NAME_FORM = "NFC"  # what most editors and keyboards produce


def comparable(text: str) -> str:
    """The text in the form names are compared in."""
    return unicodedata.normalize(NAME_FORM, text)
