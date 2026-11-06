"""Interactive human approval for adding a discovered tool to the registry.

Review the source before approving it. This command does not sandbox approved code.
"""
import ast
import json
from pathlib import Path

from tools.discovery import discover_tools, TOOLS_DIR
from tools.tool_generator import validate_generated_source, UnsafeGeneratedCode

REGISTRY = TOOLS_DIR / "tool_registry.json"


def main():
    candidates = [item for item in discover_tools() if "error" not in item]
    if not candidates:
        print("No candidate functions found.")
        return
    for i, item in enumerate(candidates, 1):
        print(f"{i}. {item['module']}.{item['function']} — {item['description'].splitlines()[0]}")
    raw = input("Candidate number to review (blank to cancel): ").strip()
    if not raw:
        print("Cancelled.")
        return
    try:
        item = candidates[int(raw) - 1]
    except (ValueError, IndexError):
        print("Invalid selection.")
        return

    source_path = TOOLS_DIR / (item["module"].split(".")[-1] + ".py")
    source = source_path.read_text(encoding="utf-8")
    ast.parse(source, filename=str(source_path))  # syntax check only
    if source_path.name.startswith('generated_'):
        try:
            validate_generated_source(source)
        except UnsafeGeneratedCode as exc:
            print(f'Generated candidate failed safety checks: {exc}')
            return
    print("\n" + "=" * 72 + "\nSOURCE REVIEW\n" + "=" * 72)
    print(source)
    print("=" * 72)
    print("IMPORTANT: approval allows this Python module to execute in JARVIS's process.")
    print("AST/syntax checks are NOT a security sandbox. Review imports, file/network access,")
    print("subprocess calls, and side effects yourself before approving.")
    if input("Type APPROVE to register this function, or anything else to cancel: ").strip() != "APPROVE":
        print("Cancelled.")
        return

    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    entries = data.setdefault("tools", [])
    key = (item["module"], item["function"])
    for existing in entries:
        if (existing.get("module"), existing.get("function")) == key:
            existing.update({"name": item["function"], "description": item["description"],
                            "approved": True, "enabled": True})
            break
    else:
        entries.append({"name": item["function"], "module": item["module"],
                        "function": item["function"], "description": item["description"],
                        "approved": True, "enabled": True})
    REGISTRY.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
    print(f"Approved and registered {item['module']}.{item['function']}.")


if __name__ == "__main__":
    main()
