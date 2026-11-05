def list_available_tools() -> str:
    """Return a readable list of enabled and approved tools."""

    try:
        registry = json.loads(
            REGISTRY_PATH.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return "I couldn't read my tool registry, sir."

    descriptions = []

    for item in registry.get("tools", []):
        if not isinstance(item, dict):
            continue

        key = (
            item.get("module"),
            item.get("function")
        )

        if (
            item.get("enabled") is True
            and key in APPROVED_FUNCTIONS
        ):
            name = item.get("name", "Unnamed tool")
            description = item.get(
                "description",
                "No description available."
            )

            descriptions.append(
                f"- {name}: {description}"
            )

    if not descriptions:
        return "I currently have no enabled tools, sir."

    return (
        "My currently available tools are:\n"
        + "\n".join(descriptions)
    )
