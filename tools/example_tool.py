"""Small, side-effect-free example tool for testing JARVIS tool calling."""


def greet_person(name: str) -> str:
    """Return a friendly greeting for the supplied name."""
    clean_name = " ".join(name.strip().split())
    if not clean_name:
        return "I need a name before I can greet someone."
    return f"Hello, {clean_name}. JARVIS tool calling is working."
