"""Default model catalogue shown by JARVIS setup and settings."""

DEFAULT_MODELS = {
    "ollama": {
        "llama3.1": {
            "name": "Llama 3.1 8B",
            "description": "A capable local general-purpose model.",
            "requires_api_key": False,
            "local": True,
            "supports_tools": True,
        },
        "qwen2.5": {
            "name": "Qwen 2.5",
            "description": "A versatile local model family with strong coding options.",
            "requires_api_key": False,
            "local": True,
            "supports_tools": True,
        },
    },
    "openai": {
        "gpt-6.2-sol": {
            "name": "GPT-6.2 Sol",
            "description": "A strong everyday model for coding, writing and multi-step tasks.",
            "requires_api_key": True,
            "local": False,
            "supports_tools": True,
        },
        "gpt-6.3-astra": {
            "name": "GPT-6.3 Astra",
            "description": "A flagship model for demanding reasoning and complex coding.",
            "requires_api_key": True,
            "local": False,
            "supports_tools": True,
        },
    },
    "google": {
        "gemini-3.8-flash": {
            "name": "Gemini 3.8 Flash",
            "description": "A fast model for everyday tasks and multimodal work.",
            "requires_api_key": True,
            "local": False,
            "supports_tools": True,
        },
        "gemini-4-argon": {
            "name": "Gemini 4 Argon",
            "description": "A high-capability model for complex reasoning and coding.",
            "requires_api_key": True,
            "local": False,
            "supports_tools": True,
        },
    },
}
