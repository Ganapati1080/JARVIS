"""Static inspection of tool modules without importing or executing them."""

import ast
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent


def discover_tools():
    """Return metadata for public functions in tools/*.py using AST only."""
    discovered = []
    for path in sorted(TOOLS_DIR.glob("*.py")):
        if path.name.startswith("_") or path.stem in {"tool_manager", "discovery", "approve_tool", "tool_generator"}:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, SyntaxError) as exc:
            discovered.append({"file": path.name, "error": str(exc)})
            continue
        module = f"tools.{path.stem}"
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name.startswith("_"):
                continue
            args = [arg.arg for arg in node.args.args if arg.arg != "self"]
            discovered.append({
                "name": node.name,
                "module": module,
                "function": node.name,
                "file": path.name,
                "description": ast.get_docstring(node) or "No docstring provided.",
                "parameters": args,
                "async": isinstance(node, ast.AsyncFunctionDef),
            })
    return discovered


def describe_tools():
    """Format discovered functions for the console."""
    items = discover_tools()
    if not items:
        return "No Python tools found in the tools folder."
    lines = ["Discovered tool candidates (inspection only; none were executed):"]
    for item in items:
        if "error" in item:
            lines.append(f"- {item['file']}: could not inspect ({item['error']})")
            continue
        params = ", ".join(item["parameters"])
        lines.append(f"- {item['module']}.{item['function']}({params}): {item['description'].splitlines()[0]}")
    return "\n".join(lines)
