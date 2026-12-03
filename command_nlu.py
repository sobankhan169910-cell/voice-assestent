import os
import re
import threading
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC

from command_language import normalize_command


_REQUIRED_COLUMNS = {
    "utterance",
    "intent",
    "entities",
    "target_device",
    "requires_confirmation",
}
_TOKEN_PATTERN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_MIN_INTENT_CONFIDENCE = 0.5
_DEFAULT_DATASET = (
    Path.home() / "Downloads" / "personal_agent_training_data (3).xlsx"
)
_PROCESSOR_LOCK = threading.Lock()
_PROCESSOR = None
_PROCESSOR_PATH = None


class TrainingDataError(Exception):
    """A safe, user-facing training-data or model-training failure."""


def _training_data_path():
    configured_path = os.environ.get("COMMAND_DATASET_PATH", "").strip()
    if configured_path:
        return Path(configured_path).expanduser()
    return _DEFAULT_DATASET


def _parse_entities(raw_entities):
    entities = {}
    if raw_entities is None:
        return entities

    for item in str(raw_entities).split("|"):
        if ":" not in item:
            continue
        key, value = item.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key and value:
            entities[key] = value
    return entities


def _load_training_rows(path):
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, OSError, ValueError) as error:
        raise TrainingDataError(
            "The local training workbook could not be opened. Check "
            "COMMAND_DATASET_PATH and the Excel file."
        ) from error

    try:
        worksheet = workbook.active
        row_iterator = worksheet.iter_rows(values_only=True)
        header_row = next(row_iterator, None)
        if not header_row:
            raise TrainingDataError("The training workbook has no header row.")

        headers = [
            str(value).strip().lower() if value is not None else ""
            for value in header_row
        ]
        if len(headers) != len(set(headers)):
            raise TrainingDataError("The training workbook has duplicate columns.")
        missing_columns = _REQUIRED_COLUMNS.difference(headers)
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise TrainingDataError(
                f"The training workbook is missing required columns: {missing}."
            )

        rows = []
        for row_number, values in enumerate(row_iterator, start=2):
            record = dict(zip(headers, values))
            if not any(value is not None for value in values):
                continue

            utterance = record.get("utterance")
            intent = record.get("intent")
            if not isinstance(utterance, str) or not utterance.strip():
                raise TrainingDataError(
                    f"Training row {row_number} has no utterance."
                )
            if not isinstance(intent, str) or not intent.strip():
                raise TrainingDataError(f"Training row {row_number} has no intent.")

            target_device = record.get("target_device")
            requires_confirmation = record.get("requires_confirmation")
            if not isinstance(target_device, str) or not target_device.strip():
                raise TrainingDataError(
                    f"Training row {row_number} has no target device."
                )
            if not isinstance(requires_confirmation, str) or (
                requires_confirmation.strip().lower() not in {"yes", "no"}
            ):
                raise TrainingDataError(
                    f"Training row {row_number} has an invalid confirmation label."
                )

            entities = _parse_entities(record.get("entities"))
            if any(
                re.fullmatch(r"[a-z][a-z0-9_]*", entity_type) is None
                for entity_type in entities
            ):
                raise TrainingDataError(
                    f"Training row {row_number} has an invalid entity type."
                )
            rows.append(
                {
                    "utterance": utterance.strip(),
                    "intent": intent.strip().lower(),
                    "entities": entities,
                    "target_device": target_device.strip().lower(),
                    "requires_confirmation": requires_confirmation.strip().lower(),
                    "row_number": row_number,
                }
            )
    finally:
        workbook.close()

    if len(rows) < 2:
        raise TrainingDataError("The training workbook needs at least two examples.")
    if len({row["intent"] for row in rows}) < 2:
        raise TrainingDataError("The training workbook needs at least two intents.")
    if len({row["target_device"] for row in rows}) < 2:
        raise TrainingDataError(
            "The training workbook needs at least two target-device labels."
        )
    if len({row["requires_confirmation"] for row in rows}) < 2:
        raise TrainingDataError(
            "The training workbook needs both confirmation labels."
        )
    return rows


def _token_features(tokens, index):
    token = tokens[index].group(0)
    word = token.casefold()
    features = {
        "bias": 1.0,
        "word": word,
        "is_upper": token.isupper(),
        "is_title": token.istitle(),
        "is_digit": token.isdigit(),
        "prefix_1": word[:1],
        "prefix_2": word[:2],
        "prefix_3": word[:3],
        "suffix_1": word[-1:],
        "suffix_2": word[-2:],
        "suffix_3": word[-3:],
    }

    for offset in (-2, -1, 1, 2):
        neighbor_index = index + offset
        features[f"{offset}:boundary"] = not (
            0 <= neighbor_index < len(tokens)
        )
        if 0 <= neighbor_index < len(tokens):
            neighbor = tokens[neighbor_index].group(0)
            features[f"{offset}:word"] = neighbor.casefold()
            features[f"{offset}:is_title"] = neighbor.istitle()
    return features


def _tag_training_row(row):
    utterance = row["utterance"]
    tokens = list(_TOKEN_PATTERN.finditer(utterance))
    tags = ["O"] * len(tokens)

    for entity_type, entity_value in row["entities"].items():
        match = re.search(re.escape(entity_value), utterance, re.IGNORECASE)
        if match is None:
            raise TrainingDataError(
                f"Training row {row['row_number']} has an entity span that "
                "does not appear in its utterance."
            )

        overlapping = [
            index
            for index, token in enumerate(tokens)
            if token.start() < match.end() and token.end() > match.start()
        ]
        if not overlapping or any(tags[index] != "O" for index in overlapping):
            raise TrainingDataError(
                f"Training row {row['row_number']} has overlapping entity spans."
            )

        tags[overlapping[0]] = f"B-{entity_type}"
        for index in overlapping[1:]:
            tags[index] = f"I-{entity_type}"

    return tokens, tags


def _entity_template(row):
    utterance = normalize_command(row["utterance"])
    spans = []
    for entity_type, entity_value in row["entities"].items():
        value = normalize_command(entity_value)
        match = re.search(
            rf"(?<!\w){re.escape(value)}(?!\w)",
            utterance,
            re.IGNORECASE,
        )
        if match is None:
            match = re.search(re.escape(value), utterance, re.IGNORECASE)
        if match is None:
            raise TrainingDataError(
                f"Training row {row['row_number']} has an entity span that "
                "does not appear in its utterance."
            )
        spans.append((match.start(), match.end(), entity_type))

    if not spans:
        return None
    spans.sort()
    parts = []
    cursor = 0
    specificity = 0
    for start, end, entity_type in spans:
        if start < cursor:
            raise TrainingDataError(
                f"Training row {row['row_number']} has overlapping entity spans."
            )
        literal = utterance[cursor:start]
        parts.append(re.escape(literal))
        specificity += len(literal)
        parts.append(f"(?P<{entity_type}>.+?)")
        cursor = end
    suffix = utterance[cursor:]
    parts.append(re.escape(suffix))
    specificity += len(suffix)
    pattern = re.compile("^" + "".join(parts) + "$", re.IGNORECASE)
    return pattern, specificity


class LocalCommandProcessor:
    def __init__(self, rows):
        self._rows = rows
        utterances = [row["utterance"] for row in rows]
        self._intent_vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 5),
            sublinear_tf=True,
        )
        intent_features = self._intent_vectorizer.fit_transform(
            [normalize_command(text) for text in utterances]
        )

        self._intent_model = self._fit_classifier(
            intent_features,
            [row["intent"] for row in rows],
        )
        self._device_model = self._fit_classifier(
            intent_features,
            [row["target_device"] for row in rows],
        )
        self._confirmation_model = self._fit_classifier(
            intent_features,
            [row["requires_confirmation"] for row in rows],
        )

        entity_features = []
        entity_tags = []
        self._entities_by_intent = {}
        self._entity_templates = {}
        for row in rows:
            tokens, tags = _tag_training_row(row)
            entity_features.extend(
                _token_features(tokens, index) for index in range(len(tokens))
            )
            entity_tags.extend(tags)
            allowed = self._entities_by_intent.setdefault(row["intent"], set())
            allowed.update(row["entities"])
            template = _entity_template(row)
            if template:
                self._entity_templates.setdefault(row["intent"], []).append(
                    template
                )

        for templates in self._entity_templates.values():
            templates.sort(key=lambda item: item[1], reverse=True)

        if not any(tag != "O" for tag in entity_tags):
            raise TrainingDataError(
                "The training workbook contains no usable entity examples."
            )
        self._entity_vectorizer = DictVectorizer()
        vectorized_entities = self._entity_vectorizer.fit_transform(entity_features)
        self._entity_model = LinearSVC(class_weight="balanced", C=0.4)
        self._entity_model.fit(vectorized_entities, entity_tags)

    @classmethod
    def from_xlsx(cls, path):
        return cls(_load_training_rows(path))

    @staticmethod
    def _fit_classifier(features, labels):
        model = LogisticRegression(
            class_weight="balanced",
            C=3,
            max_iter=1500,
        )
        model.fit(features, labels)
        return model

    def _extract_entities(self, utterance, intent):
        tokens = list(_TOKEN_PATTERN.finditer(utterance))
        if not tokens:
            return {}

        features = [
            _token_features(tokens, index) for index in range(len(tokens))
        ]
        tags = self._entity_model.predict(
            self._entity_vectorizer.transform(features)
        )
        allowed_entities = self._entities_by_intent.get(intent, set())
        extracted = {}
        current_type = None
        start = None
        end = None

        def finish_entity():
            if current_type in allowed_entities and start is not None:
                value = utterance[start:end].strip()
                if value:
                    extracted[current_type] = value

        for token, tag in zip(tokens, tags):
            if tag.startswith("B-"):
                finish_entity()
                current_type = tag[2:]
                start = token.start()
                end = token.end()
            elif tag.startswith("I-") and current_type == tag[2:]:
                end = token.end()
            else:
                finish_entity()
                current_type = None
                start = None
                end = None
        finish_entity()
        normalized_utterance = normalize_command(utterance)
        for pattern, _ in self._entity_templates.get(intent, []):
            match = pattern.fullmatch(normalized_utterance)
            if match:
                for entity_type, value in match.groupdict().items():
                    if value and value.strip():
                        extracted[entity_type] = value.strip()
                break
        return extracted

    def process(self, command):
        normalized = normalize_command(command)
        features = self._intent_vectorizer.transform([normalized])
        probabilities = self._intent_model.predict_proba(features)[0]
        best_index = probabilities.argmax()
        intent = self._intent_model.classes_[best_index]
        confidence = float(probabilities[best_index])

        if confidence < _MIN_INTENT_CONFIDENCE:
            return {
                "command": command,
                "action": "unrecognized",
                "target": None,
                "entities": {},
                "requires_confirmation": False,
                "confidence": round(confidence, 4),
                "status": "No trained intent matched this command confidently.",
            }

        target_device = self._device_model.predict(features)[0]
        requires_confirmation = (
            self._confirmation_model.predict(features)[0] == "yes"
        )
        entities = self._extract_entities(command, intent)
        action_name = intent.replace("_", " ")
        if requires_confirmation:
            status = (
                f"{action_name.capitalize()} recognized locally. "
                "Confirmation is required before performing this action."
            )
        else:
            status = f"{action_name.capitalize()} recognized locally."

        result = {
            "command": command,
            "action": intent,
            "target": target_device,
            "entities": entities,
            "requires_confirmation": requires_confirmation,
            "confidence": round(confidence, 4),
            "status": status,
        }
        return result


def get_command_processor():
    global _PROCESSOR, _PROCESSOR_PATH
    dataset_path = str(_training_data_path().resolve())
    with _PROCESSOR_LOCK:
        if _PROCESSOR is None or _PROCESSOR_PATH != dataset_path:
            _PROCESSOR = LocalCommandProcessor.from_xlsx(dataset_path)
            _PROCESSOR_PATH = dataset_path
        return _PROCESSOR
