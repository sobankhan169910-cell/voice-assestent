import re
import unicodedata


_ARABIC_LETTER_RANGES = (
    (0x0600, 0x06FF),
    (0x0750, 0x077F),
    (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
)


def format_urdu_transcript(text: str) -> str:
    """Normalize spaces and reject non-Urdu-script recognition output."""
    formatted = re.sub(r"\s+", " ", text).strip()
    has_arabic_letter = any(
        any(start <= ord(character) <= end for start, end in _ARABIC_LETTER_RANGES)
        and unicodedata.category(character).startswith("L")
        for character in formatted
    )
    has_non_arabic_letter = any(
        character.isalpha()
        and not any(
            start <= ord(character) <= end for start, end in _ARABIC_LETTER_RANGES
        )
        for character in formatted
    )
    if not formatted or not has_arabic_letter or has_non_arabic_letter:
        raise ValueError("تقریر سے اردو رسم الخط کا متن نہیں ملا۔")
    return formatted
