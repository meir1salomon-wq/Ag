"""טעינת ספרי השיחה: משפטים מוכנים, שלבים והתנגדויות."""

from __future__ import annotations

from importlib import resources

import yaml


def _load(name: str) -> dict:
    return yaml.safe_load(resources.files("sochen.brain").joinpath(f"playbooks/{name}.yaml").read_text(encoding="utf-8"))


OBJECTIONS, STAGES, LINES = _load("objections"), _load("stages"), _load("lines")
