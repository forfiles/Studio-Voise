from __future__ import annotations

import re
from typing import List

try:
    from num2words import num2words
except ImportError:
    num2words = None

ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
URL_RE = re.compile(r"https?://\S+")
MULTISPACE_RE = re.compile(r"[ \t]+")
MULTI_NEWLINE_RE = re.compile(r"\n+")
NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")

COMMON_ABBR = {
    "Dr.": "Doctor",
    "Mr.": "Mister",
    "Mrs.": "Missus",
    "Ms.": "Miss",
    "Prof.": "Professor",
    "St.": "Saint",
    "e.g.": "for example",
    "i.e.": "that is",
    "etc.": "et cetera",
    "AI": "A I",
    "TTS": "T T S",
    "API": "A P I",
}


def detect_language(text: str) -> str:
    if not text:
        return "en"
    arabic_chars = len(ARABIC_RE.findall(text))
    latin_chars = len(re.findall(r"[A-Za-z]", text))
    if arabic_chars > 0 and arabic_chars >= latin_chars * 0.4:
        return "ar"
    return "en"


def _replace_number(match: re.Match, lang: str) -> str:
    raw = match.group(0)
    if not num2words:
        return raw
    try:
        # Don't explode huge numbers (e.g. phone numbers / IDs)
        if len(raw.replace(".", "")) > 9:
            return " ".join(raw)
        num = float(raw) if "." in raw else int(raw)
        target_lang = "ar" if lang == "ar" else "en"
        return num2words(num, lang=target_lang)
    except Exception:
        return raw


def normalize_text(text: str, language: str = "auto") -> str:
    if not text:
        return ""
    cleaned = text.strip()
    cleaned = URL_RE.sub("", cleaned)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = cleaned.replace("\u200f", "").replace("\u200e", "").replace("\ufeff", "")
    # Normalize curly quotes & dashes
    cleaned = (
        cleaned.replace("“", '"')
        .replace("”", '"')
        .replace("’", "'")
        .replace("—", ", ")
        .replace("–", ", ")
        .replace("؛", ";")
    )
    # Collapse paragraph breaks to sentence stops for natural pacing
    cleaned = MULTI_NEWLINE_RE.sub(". ", cleaned)
    cleaned = re.sub(r"\.\s*\.", ".", cleaned)

    eff_lang = detect_language(cleaned) if language == "auto" else language

    if eff_lang == "en":
        for abbr, full in COMMON_ABBR.items():
            cleaned = re.sub(rf"\b{re.escape(abbr)}", full, cleaned)

    # Expand numbers cleanly in Arabic or English
    if num2words is not None:
        cleaned = NUMBER_RE.sub(lambda m: _replace_number(m, eff_lang), cleaned)

    # Ensure Arabic commas/question marks keep spacing
    cleaned = re.sub(r"\s+([,.!?;:،؟])", r"\1", cleaned)
    cleaned = MULTISPACE_RE.sub(" ", cleaned).strip()
    if cleaned and cleaned[-1] not in ".!?؟;":
        cleaned += "."
    return cleaned


def chunk_text(text: str, max_chars: int = 140) -> List[str]:
    """Split long text into natural sentence/clause chunks for flow-matching TTS."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    sentences = re.split(r"(?<=[.!?؟;:،,])\s+", text)
    chunks: List[str] = []
    current = ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) > max_chars:
            # Further split long sentence on words
            words = sent.split()
            sub = ""
            for w in words:
                candidate = f"{sub} {w}".strip() if sub else w
                if len(candidate) <= max_chars:
                    sub = candidate
                else:
                    if sub:
                        chunks.append(sub)
                    sub = w
            if sub:
                if current and len(current) + 1 + len(sub) <= max_chars:
                    current = f"{current} {sub}"
                else:
                    if current:
                        chunks.append(current)
                    current = sub
            continue

        if current and len(current) + 1 + len(sent) <= max_chars:
            current = f"{current} {sent}"
        else:
            if current:
                chunks.append(current)
            current = sent

    if current:
        chunks.append(current)

    return [c.strip() for c in chunks if c.strip()]
