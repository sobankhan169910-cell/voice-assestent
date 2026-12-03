from urllib.parse import quote


_CONFIRMATION_INTENTS = {
    "manage_file",
    "mobile_control",
    "close_app",
    "system_control",
    "send_whatsapp",
}


def _entities(result):
    entities = result.get("entities")
    return entities if isinstance(entities, dict) else {}


def _youtube(result):
    query = _entities(result).get("query")
    if isinstance(query, str) and query.strip():
        result["url"] = (
            "https://www.youtube.com/results?search_query="
            f"{quote(query.strip())}"
        )
        result["status"] = "Opening YouTube results."
    else:
        result["url"] = "https://www.youtube.com/"
        result["status"] = "Opening YouTube."
    result["executor"] = "browser"
    result["execution_status"] = "ready"
    return result


def _whatsapp(result):
    message = _entities(result).get("message")
    result["requires_confirmation"] = True
    result["executor"] = "browser"
    result["execution_status"] = "confirmation_required"
    if isinstance(message, str) and message.strip():
        result["url"] = f"https://wa.me/?text={quote(message.strip())}"
        result["status"] = "WhatsApp draft ready. Confirm before sending."
    else:
        result.pop("url", None)
        result["status"] = "A WhatsApp message and recipient are needed."
    return result


def _device_action(result):
    action = result["action"]
    target = str(result.get("target") or "").lower()
    executor = {
        "pc": "windows",
        "windows": "windows",
        "mobile": "android",
        "android": "android",
    }.get(target, "unselected")
    requires_confirmation = (
        bool(result.get("requires_confirmation"))
        or action in _CONFIRMATION_INTENTS
    )

    result.pop("url", None)
    result["executor"] = executor
    result["requires_confirmation"] = requires_confirmation
    result["execution_status"] = (
        "confirmation_required" if requires_confirmation else "not_configured"
    )
    if executor == "unselected":
        status = "A PC or Android target must be selected."
    else:
        status = f"The {executor} action executor is not configured yet."
    if requires_confirmation:
        status = f"Confirmation required. {status}"
    result["status"] = status
    return result


def _greeting(result):
    result["executor"] = "none"
    result["execution_status"] = "completed"
    return result


def _unknown(result):
    result["execution_status"] = "not_configured"
    result["status"] = "No handler is configured for this intent."
    return result


INTENT_HANDLERS = {
    "search_file": _device_action,
    "mobile_control": _device_action,
    "open_app": _device_action,
    "manage_file": _device_action,
    "send_whatsapp": _whatsapp,
    "play_youtube": _youtube,
    "close_app": _device_action,
    "system_control": _device_action,
    "greeting_status": _greeting,
}


def route_action(classification):
    result = dict(classification)
    action = str(result.get("action") or "unrecognized")
    if action == "unrecognized":
        result["execution_status"] = "not_matched"
        return result
    return INTENT_HANDLERS.get(action, _unknown)(result)
