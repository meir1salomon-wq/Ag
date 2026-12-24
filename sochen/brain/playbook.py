"""טעינת ספרי השיחה: משפטים מוכנים, שלבים, התנגדויות ודוגמאות לסגנון."""

from __future__ import annotations

from importlib import resources

import yaml


def _load(name: str) -> dict:
    return yaml.safe_load(resources.files("sochen.brain").joinpath(f"playbooks/{name}.yaml").read_text(encoding="utf-8"))


OBJECTIONS, STAGES, LINES, EXAMPLES, STORIES, TOPICS = (_load(x) for x in ("objections", "stages", "lines", "examples", "stories", "topics"))
