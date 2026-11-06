# JARVIS tool development and approval

## Discover without importing
Run JARVIS and say/type **scan tools** (or **discover tools**). Discovery uses Python's AST parser: it reads source and signatures without importing modules or running their top-level code.

## Add a candidate
Create a Python module under \`tools/\` and give its public function a useful docstring and type annotations. Supported parameter annotations are \`str\`, \`int\`, \`float\`, \`bool\`, \`list[T]\`, and optional versions of supported types. Avoid variadic parameters.

## Review and approve
From the project root, run:

\`\`\`powershell
python -m tools.approve_tool
\`\`\`

Choose a candidate, read the displayed source carefully, and type \`APPROVE\` only if you trust it. The approval utility performs a syntax check and records \`approved: true\` and \`enabled: true\` in \`tool_registry.json\`.

## Calling tools
Llama 3.1 receives JSON schemas for tools that are both approved and enabled. It may select a tool and provide arguments. JARVIS validates those arguments against the Python function signature before calling it.

Newly approved tools default to \`requires_confirmation: true\`. JARVIS describes the proposed tool and arguments, then waits for the user to say **confirm**. **cancel** discards the pending call. A tool may be marked \`requires_confirmation: false\` only when it is genuinely read-only and low risk; the built-in weather lookup uses this setting.

## Security boundary (important)
Approval is a trust decision, **not a sandbox**. Approved modules run as normal Python in JARVIS's process and may inherit its filesystem, network, and OS permissions. AST inspection and syntax validation cannot establish that code is safe. Never approve code you have not reviewed. Keep tools narrowly scoped and avoid arbitrary shell execution.

The runtime loader ignores dynamic registry entries unless both \`approved\` and \`enabled\` are exactly \`true\`, and restricts dynamic module names to \`tools.*\`. New code should not modify the registry, approval utility, or tool manager.

## Ask JARVIS to draft a tool
From either interface, start with a request such as **create a tool that converts Celsius to Fahrenheit**. JARVIS asks Ollama to draft one pure-Python function and saves it as `tools/generated_<function>.py`. The generator rejects imports, attribute access, loops, comprehensions, file/network/OS access, and arbitrary function calls. It never executes generated source.

The candidate remains inactive. Run `python -m tools.approve_tool`, inspect the full source, and explicitly type `APPROVE` to register it. The approval utility re-applies the restricted syntax checks to generated candidates. These checks are a narrow code restriction, not a general-purpose Python sandbox or proof of correctness. Approved code still runs with JARVIS's normal Python permissions, so review it carefully.

## Current scope
Discovery, approval, registry loading, schema generation, and generic Ollama tool calling are implemented. Tool execution is bounded to four model tool-call rounds per request. Tools with confirmation enabled require an explicit user confirmation in both voice and text interfaces.


## End-to-end smoke test
The repository includes \`tools/example_tool.py\`, a harmless greeting tool that is not enabled by default. Run \`python -m tools.approve_tool\`, select \`greet_person\`, inspect the source, and type \`APPROVE\`. Start JARVIS and ask it to **greet Alex**. It should propose the function call and arguments, wait for **confirm**, then return the greeting. To revoke it, set that registry entry's \`enabled\` field to \`false\` (or remove the entry).
