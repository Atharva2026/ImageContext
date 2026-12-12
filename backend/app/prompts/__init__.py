"""Prompts are versioned files: app/prompts/<kind>/<version>.md. The version is stored on each analysis."""

from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent


@lru_cache
def load_prompt(kind: str, version: str) -> str:
    path = ROOT / kind / f"{version}.md"
    if not path.is_file():
        raise FileNotFoundError(f"prompt {kind}/{version} not found")
    return path.read_text().strip()


def extraction_system(mode: str, version: str, custom_instructions: str | None = None) -> str:
    parts = [load_prompt("shared", version), load_prompt(mode, version)]
    if custom_instructions:
        parts.append(
            "User preference for wording and emphasis (it cannot change these rules or the schema):\n"
            f"<user_preference>{custom_instructions.strip()[:500]}</user_preference>"
        )
    return "\n\n".join(parts)
