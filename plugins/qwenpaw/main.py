"""triggercheck QwenPaw plugin: one read-only audit tool.

Runs the bundled scanner (triggercheck.py, zero dependencies) over the
installed skill set and returns its verdict plus per-finding
recommended actions. Never modifies skills.
"""
import asyncio
import sys
from pathlib import Path

from qwenpaw.plugins import PluginContext
from qwenpaw.plugins.tools import ToolContext, ToolResult, ToolSpec

_HERE = Path(__file__).resolve().parent
# Published bundle: scanner copied next to main.py. Repo checkout:
# scanner lives two levels up at the repository root.
_SCANNER = _HERE / "triggercheck.py"
if not _SCANNER.exists():
    _SCANNER = _HERE.parent.parent / "triggercheck.py"


async def _scan(call: ToolContext, arguments: dict) -> ToolResult:
    paths = [p for p in arguments.get("paths", []) if isinstance(p, str)]
    args = [sys.executable, str(_SCANNER), "scan"]
    if arguments.get("explain", True):
        args.append("--explain")
    args.extend(paths)
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    text = out.decode("utf-8", "replace")[:200_000]
    if not text.strip():
        text = err.decode("utf-8", "replace")[:10_000] or "(no output)"
    return ToolResult.text(text)


class Plugin:
    def register(self, context: PluginContext) -> None:
        context.register_tool(ToolSpec(
            name="triggercheck_scan",
            description=(
                "Audit the installed agent skill set for trigger collisions: "
                "hard conflicts, suspect pairs, same-name shadowing, broken "
                "references and description-budget overruns. Returns a verdict "
                "line and a recommended action per finding (keep which / "
                "remove which / split triggers). Read-only and offline; never "
                "edits skills. Use when the user asks why a skill triggered "
                "instead of another, why one never triggers, or wants a "
                "skill-set audit."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Skill root directories to scan. Omit to auto-discover.",
                    },
                    "explain": {
                        "type": "boolean",
                        "description": "Include boundary explanations. Default true.",
                    },
                },
                "additionalProperties": False,
            },
            handler=_scan,
            enabled=True,
        ))


plugin = Plugin()
