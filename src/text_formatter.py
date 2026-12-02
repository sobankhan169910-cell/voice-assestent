import re


class UrduScriptError(ValueError):
    """Raised when a transcription contains non-Urdu-script letters."""


def ensure_urdu_script(text: str) -> None:
    """Reject Latin, Devanagari, or other non-Arabic-script letters."""
    has_urdu_script_letter = False
    for character in text:
        if not character.isalpha():
            continue
        codepoint = ord(character)
        if (
            0x0600 <= codepoint <= 0x06FF
            or 0x0750 <= codepoint <= 0x077F
            or 0x08A0 <= codepoint <= 0x08FF
            or 0xFB50 <= codepoint <= 0xFDFF
            or 0xFE70 <= codepoint <= 0xFEFF
        ):
            has_urdu_script_letter = True
        else:
            raise UrduScriptError(
                "The recognizer returned text outside Urdu script. "
                "Please try speaking again."
            )

    if not has_urdu_script_letter:
        raise UrduScriptError(
            "No Urdu-script words were recognized. Please try speaking again."
        )


def format_urdu_text(text: str) -> str:
    """Tidy spacing and punctuation without rewriting the recognized words."""
    text = " ".join(text.split())
    text = re.sub(r"\s*[,،]\s*", "، ", text)
    text = re.sub(r"\s*[?؟]\s*", "؟ ", text)
    text = re.sub(r"\s*[.!۔]\s*", "۔ ", text)
    text = re.sub(r"\s+", " ", text).strip()

    if text and text[-1] not in "۔؟!":
        text += "۔"
    return text
