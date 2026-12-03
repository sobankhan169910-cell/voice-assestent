import re
import unicodedata


_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]")


def normalize_command(command):
    normalized = unicodedata.normalize("NFKC", command).replace("ـ", "")
    normalized = "".join(
        character
        for character in normalized
        if unicodedata.category(character) not in {"Mn", "Cf"}
    )
    return re.sub(r"\s+", " ", normalized).strip()


def _contains_latin_letter(text):
    return any(
        unicodedata.category(character).startswith("L")
        and "LATIN" in unicodedata.name(character, "")
        for character in text
    )


def is_supported_command_script(command):
    normalized = normalize_command(command)
    without_urls = re.sub(r"https?://\S+", "", normalized, flags=re.IGNORECASE)
    return bool(_contains_latin_letter(without_urls)) and not _ARABIC_SCRIPT.search(
        normalized
    )
