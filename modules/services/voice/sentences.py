"""Claude's text made speakable, whole (sanitize_speech) or sentence by sentence while it is written"""

import re

LIMIT = 600
URL_RE = re.compile(r"https?://\S+")
# the web search tool asks for a sources list at the end, it makes no sense in speech
SOURCES_RE = re.compile(r"^\s*(?:Sources|Источники)\s*:.*", re.MULTILINE | re.DOTALL | re.IGNORECASE)
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)?")
LIST_MARK_RE = re.compile(r"^\s*(?:[-•]|\d+\.)\s+", re.MULTILINE)
MARKDOWN_RE = re.compile(r"[*_#`>]")

END_RE = re.compile(r"[.!?…]+[*_»\")]*(?=\s)")
# a dot after these doesn't end the sentence
ABBREVIATION_RE = re.compile(
    r"(?:^|[\s(«])(?:ул|ал|пл|г|д|кв|т|ч|мин|сек|тыс|млн|млрд|им|руб|стр|см|др|mr|mrs|dr|st|(?:\w\.)+\w)\.$", re.IGNORECASE
)
INITIAL_RE = re.compile(r"(?:^|[\s(«])[A-ZА-ЯЁ]\.$")
LIST_NUMBER_RE = re.compile(r"(?:^|\n)\s*\d+\.$")


def clean(text):
    text = SOURCES_RE.sub("", text)
    text = MD_LINK_RE.sub(r"\1", text)
    text = URL_RE.sub("", text)
    text = LIST_MARK_RE.sub("", text)
    text = MARKDOWN_RE.sub("", text)
    return " ".join(text.split())


def sanitize_speech(text, limit=LIMIT):
    text = clean(text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(c) for c in ".!?")
    return cut[: end + 1] if end > 0 else cut


class SentenceCutter:
    def __init__(self, limit=LIMIT):
        self.buffer = ""
        self.left = limit
        self.first = True
        self.done = False

    def feed(self, text):
        self.buffer += text
        pieces = []
        start = 0
        for match in END_RE.finditer(self.buffer):
            piece = self.buffer[start:match.end()]
            if ABBREVIATION_RE.search(piece) or INITIAL_RE.search(piece) or self._list_number(piece) or piece.count("[") > piece.count("]"):
                continue
            pieces += self._piece(piece)
            start = match.end()
        self.buffer = self.buffer[start:]
        return pieces

    def flush(self):
        """The rest, also when a new message starts: its text never continues the old sentence"""
        piece, self.buffer = self.buffer, ""
        return self._piece(piece)

    def _starts_line(self, piece):
        return self.first or "\n" in piece[: len(piece) - len(piece.lstrip())]

    def _list_number(self, piece):
        return LIST_NUMBER_RE.search(piece) and ("\n" in piece.strip() or self._starts_line(piece))

    def _piece(self, piece):
        if self.done or not piece.strip():
            return []
        # list marks and the sources list count only at the start of a line
        if not self._starts_line(piece):
            piece = "\0" + piece.lstrip()
        text = clean(piece).lstrip("\0")
        self.done = SOURCES_RE.search(piece) is not None
        if not text:
            return []
        if len(text) > self.left:
            self.done = True
            return [sanitize_speech(text, self.left)] if self.first else []
        self.first = False
        self.left -= len(text) + 1
        return [text]
