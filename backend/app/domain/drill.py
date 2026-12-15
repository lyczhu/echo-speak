def pick_prompt(prompts: list[dict], *, level: int, session_index: int) -> tuple[str, str]:
    """Templates are grouped by level; `session_index` walks the group in order and shifts the slot
    values, so a scenario covers every template before any sentence repeats."""
    match = [item for item in prompts if item.get("level") == level] or [
        item for item in prompts if item.get("level") == 1
    ]
    if not match:
        raise ValueError("scenario has no prompt templates")
    template = match[session_index % len(match)]
    values = {
        name: options[(session_index // len(match) + offset) % len(options)]
        for offset, (name, options) in enumerate(template.get("slots", {}).items())
    }
    return template["template"].format(**values), template.get("hintZh", "")
