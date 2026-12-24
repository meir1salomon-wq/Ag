"""הדוגמאות שבמדריך: כל קטע הגדרות שכתוב שם באמת נטען."""

import re
from pathlib import Path

import yaml

from sochen.brain.business import load
from sochen.config import load_config

DOCS = Path(__file__).parent.parent / "docs"


def blocks(name):
    return re.findall(r"```yaml\n(.*?)```", (DOCS / name).read_text(encoding="utf-8"), re.S)


def test_business_guide(tmp_path):
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo/business.yaml").write_text("\n".join(blocks("business.md")), encoding="utf-8")
    b = load(tmp_path / "demo")
    assert b.first_step == "trial" and b.products[1].unit_price() == 52.5 and len(b.problems[0].steps[1].parts) == 2 and b.offers[0].id == "freeze"


def test_phone_guide(tmp_path):
    line, numbers, handoff = blocks("phone.md")
    (tmp_path / "sochen.yaml").write_text(line + numbers, encoding="utf-8")
    c = load_config(tmp_path)
    assert c.phone[0].user == "0771234567" and c.phone[0].numbers["0771234568"] == "galnet" and yaml.safe_load(handoff)["handoff"]["phone"]


def test_settings_guide_lists_real_fields(tmp_path):
    text = (DOCS / "settings.md").read_text(encoding="utf-8")
    c = load_config(tmp_path)
    for name in ("llm", "stt", "voice", "calls", "outbound", "server"):
        part = re.search(rf"## {name}:.*?(?=\n## )", text, re.S)[0]
        said = {f for row in re.findall(r"^\| ((?:`\w+`(?:, )?)+)", part, re.M) for f in re.findall(r"\w+", row)}
        real = set(vars(getattr(c, name)))
        assert said <= real and real - said <= {"gpu"}, name
