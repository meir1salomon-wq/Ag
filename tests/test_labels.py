"""כל מה שהסוכן רושם חייב שם בעברית במסך. סימן פנימי באנגלית לא אומר כלום לבעל העסק."""

import ast
import re

import yaml

from conftest import ROOT

CODE = [p.read_text(encoding="utf-8") for p in sorted((ROOT / "sochen").rglob("*.py"))]
LABELS = (ROOT / "sochen/server/static/js/labels.js").read_text(encoding="utf-8")


def named(start: str, end: str) -> set[str]:
    """המפתחות שיש להם שם בטבלה אחת מתוך labels.js."""
    i = LABELS.index(start)
    return set(re.findall(r"(?:^|[{,\s])([a-z_]+):", LABELS[i:LABELS.index(end, i)]))


def used(pattern: str) -> set[str]:
    return {k for code in CODE for k in re.findall(pattern, code)}


def choices(value: ast.expr) -> set[str]:
    """המחרוזות שיכולות לצאת מהביטוי: ``"א"``, ``x or "ב"``, ``"א" if … else "ב"``."""
    parts = value.values if isinstance(value, ast.BoolOp) else [value.body, value.orelse] if isinstance(value, ast.IfExp) else []
    return {value.value} if isinstance(value, ast.Constant) and isinstance(value.value, str) else {k for p in parts for k in choices(p)}


def endings() -> set[str]:
    """כל תוצאה שנרשמת בשיחה: ``s.outcome = "…"``, גם כשהיא אחת מכמה השמות באותה שורה."""
    found = set()
    for code in CODE:
        for node in ast.walk(ast.parse(code)):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                pairs = zip(target.elts, node.value.elts, strict=True) if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) else [(target, node.value)]
                for t, value in pairs:
                    if isinstance(t, ast.Attribute) and t.attr == "outcome":
                        found |= choices(value)
    return found


def test_every_reason_a_customer_gives_has_a_name():
    objections = yaml.safe_load((ROOT / "sochen/brain/playbooks/objections.yaml").read_text(encoding="utf-8"))
    assert used(r"obj:([a-z_]+)") | set(objections) == named("export const objection", "[k]")


def test_every_action_has_a_name():
    assert used(r"\.act\(\"([a-z_]+)\"") == named("export const action", "[a.kind]")


def test_every_ticket_has_a_name():
    kinds = used(r"open_ticket\([^,\n]+, \"([a-z_]+)\"")
    assert "callback" in kinds and kinds <= named("export const TICKETS", "};")


def test_every_ending_has_a_name():
    assert {"booked", "ordered", "retained"} <= endings() <= named("const OUTCOMES", "};")
