"""Versioned prompt templates in /prompts.

Template file format (``prompts/<name>.md``)::

    ---
    name: scene_writer
    version: 3
    ---
    [system]
    You are ...
    [user]
    Write the scene for {{storyline}} ...

``{{var}}`` is replaced by the variable (dicts/lists are rendered as JSON). Unknown
variables raise, so a template and its caller can't silently drift apart.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
VAR = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


@dataclass
class Template:
    name: str
    version: int
    system: str
    user: str

    def render(self, variables: dict) -> tuple[str, str]:
        def sub(text: str) -> str:
            def repl(m):
                key = m.group(1)
                if key not in variables:
                    raise KeyError(f"prompt {self.name} needs variable {key!r}")
                v = variables[key]
                if isinstance(v, dict | list):
                    return json.dumps(v, ensure_ascii=False, indent=1)
                return str(v)

            return VAR.sub(repl, text).strip()

        return sub(self.system), sub(self.user)


class PromptLibrary:
    def __init__(self, directory: Path = PROMPTS_DIR) -> None:
        self.dir = directory
        self._cache: dict[str, Template] = {}

    def get(self, name: str) -> Template:
        if name not in self._cache:
            self._cache[name] = self._load(self.dir / f"{name}.md")
        return self._cache[name]

    @staticmethod
    def _load(path: Path) -> Template:
        text = path.read_text(encoding="utf-8")
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
        if not m:
            raise ValueError(f"{path}: missing front matter")
        meta = yaml.safe_load(m.group(1)) or {}
        body = m.group(2)
        parts = re.split(r"^\[(system|user)\]\s*$", body, flags=re.M)
        sections = {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}
        if "user" not in sections:
            raise ValueError(f"{path}: needs a [user] section")
        return Template(name=meta.get("name", path.stem), version=int(meta.get("version", 1)),
                        system=sections.get("system", ""), user=sections["user"])
