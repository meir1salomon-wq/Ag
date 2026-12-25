"""עריכת עסק מהממשק: ההערות נשמרות, קובץ שבור לא נשמר, ותמיד נשארת גרסה קודמת."""

import shutil

import pytest

from conftest import ROOT
from sochen.brain.business import BusinessError, load
from sochen.server import editing


@pytest.fixture
def root(tmp_path):
    shutil.copytree(ROOT / "businesses", tmp_path / "b")
    return tmp_path / "b"


@pytest.mark.parametrize("bid", ["studio-liba", "galnet"])
def test_saving_without_changes_changes_nothing(root, bid):
    before = editing.read(root, bid)
    editing.save_values(root, bid, editing.values(root, bid))
    assert editing.read(root, bid) == before


def test_changing_one_value_touches_one_line(root):
    before = editing.read(root, "studio-liba").split("\n")
    data = editing.values(root, "studio-liba")
    data["products"][0]["price"] = 75
    editing.save_values(root, "studio-liba", data)
    after = editing.read(root, "studio-liba").split("\n")
    assert len(before) == len(after) and sum(a != b for a, b in zip(before, after)) == 1
    assert load(root / "studio-liba").products[0].price == 75
    assert (root / "studio-liba" / "business.yaml.bak").read_text(encoding="utf-8").split("\n") == before


def test_adding_and_removing_items(root):
    data = editing.values(root, "studio-liba")
    n = len(data["faq"])
    gone = data["faq"].pop(0)["q"]
    data["faq"].append({"q": "יש חניה: רחוב או חניון?", "a": "יש \"כחול לבן\", ובערב חינם."})
    editing.save_values(root, "studio-liba", data)
    b = load(root / "studio-liba")
    assert len(b.faq) == n and gone not in dict(b.faq) and dict(b.faq)["יש חניה: רחוב או חניון?"] == "יש \"כחול לבן\", ובערב חינם."


def test_broken_text_is_refused(root):
    before = editing.read(root, "galnet")
    for bad in ("name: [", "category: x\n", before + "\nnonsense: 5\n", before.replace("goal: lead", "goal: magic")):
        with pytest.raises(BusinessError):
            editing.save(root, "galnet", bad)
    assert editing.read(root, "galnet") == before and not (root / "galnet" / "business.yaml.bak").exists()


def test_teaching_adds_a_question_in_place(root):
    before = editing.read(root, "studio-liba")
    editing.add_faq(root / "studio-liba", "אפשר להגיע עם כלב?", "לצערנו לא: יש אנשים עם אלרגיה.")
    b = load(root / "studio-liba")
    assert b.faq[-1] == ("אפשר להגיע עם כלב?", "לצערנו לא: יש אנשים עם אלרגיה.")
    assert set(before.split("\n")) <= set(editing.read(root, "studio-liba").split("\n"))


def test_teaching_a_business_without_questions(root):
    f = root / "tiny" / "business.yaml"
    f.parent.mkdir()
    f.write_text("name: קטן\ncategory: חנות\n", encoding="utf-8")
    editing.add_faq(f.parent, "מתי פתוח?", "כל יום.")
    assert load(f.parent).faq == [("מתי פתוח?", "כל יום.")]


def test_new_business(root):
    assert editing.create(root, "gan-shosh", "הגן של שוש: 3+", sort="courses") == "gan-shosh"
    assert load(root / "gan-shosh").name == "הגן של שוש: 3+"
    editing.create(root, "copy-1", "עותק", copy="galnet")
    assert load(root / "copy-1").name == "עותק" and len(load(root / "copy-1").problems) == len(load(root / "galnet").problems)
    for bid, name in (("gan-shosh", "כפול"), ("../evil", "רע"), ("UPPER", "x"), ("ok-id", "")):
        with pytest.raises(BusinessError):
            editing.create(root, bid, name)


def test_free_text_knowledge(root):
    editing.save_knowledge(root, "galnet", "יש לנו מבצע לסטודנטים.\n")
    assert editing.knowledge(root, "galnet") == "יש לנו מבצע לסטודנטים.\n"
    assert any("סטודנטים" in f for f in load(root / "galnet").facts())
    editing.save_knowledge(root, "galnet", "  ")
    assert editing.knowledge(root, "galnet") == ""
