# JARVIS tool development and approval

## Discover without importing
Run JARVIS and say/type **scan tools** (or **discover tools**). Discovery uses Python's AST parser: it reads source and signatures without importing modules or running their top-level code.

## Add a candidate
Create a Python module under \`tools/\` and give its public function a useful docstring. Keep imports and top-level statements side-effect-free. Discovery currently reports public top-level functions.

## Review and approve
From the project root, run:

\`\`\`powershell
python -m tools.approve_tool
\`\`\`

Choose a candidate, read the displayed source carefully, and type \`APPROVE\` only if you trust it. The approval utility performs a syntax check and records \`approved: true\` and \`enabled: true\` in \`tool_registry.json\`.

## Security boundary (important)
Approval is a trust decision, **not a sandbox**. Approved modules run as normal Python in JARVIS's process and may inherit its filesystem, network, and OS permissions. AST inspection and syntax validation cannot establish that code is safe. Never approve code you have not reviewed. Keep tools narrowly scoped and avoid arbitrary shell execution.

The runtime loader ignores dynamic registry entries unless both \`approved\` and \`enabled\` are exactly \`true\`, and restricts dynamic module names to \`tools.*\`. Existing built-in weather remains protected by its code allowlist.

## Current scope
This milestone discovers and approves/registers tools. The existing weather tool still has its dedicated natural-language handler; generic LLM-to-tool argument selection and execution for newly registered tools is a separate next step.
