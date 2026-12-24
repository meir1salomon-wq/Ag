"""הלקוחות המדומים: מי מתקשר לכל עסק, ומה בעל העסק רואה בסוף."""

import re

import pytest
from conftest import NOW, FakeLLM

from sochen.sim import Talk, measure, play, play_all
from sochen.sim.customers import CUSTOMERS, for_business


def customer(name: str):
    return next(c for c in CUSTOMERS if c.id == name)


def test_every_business_meets_the_right_customers(businesses):
    studio, isp = for_business(businesses["studio-liba"]), for_business(businesses["galnet"])
    assert {"ready", "leaving"} <= {c.id for c in studio} and not {"lost", "angry"} & {c.id for c in studio}
    assert {"lost", "angry", "price", "waiting", "moving", "upgrade"} <= {c.id for c in isp} and "gift" not in {c.id for c in isp}
    assert {"gift", "loyal", "upgrade"} <= {c.id for c in studio} and "moving" not in {c.id for c in studio}
    assert len({c.id for c in CUSTOMERS}) == len(CUSTOMERS) and all(c.good for c in CUSTOMERS)


@pytest.mark.parametrize("c", CUSTOMERS, ids=lambda c: c.id)
def test_the_instructions_are_complete_and_in_the_right_gender(businesses, c):
    text = c.prompt(businesses["galnet"]) + c.opening(businesses["galnet"])
    assert not re.search(r"[${}|<>]", text)
    assert ("את משחקת לקוחה" in text) == (c.gender == "f")


async def test_a_ready_customer_books(businesses):
    llm = FakeLLM("השעה הראשונה", "דנה לוי", "0521234567", "כן", "לא, תודה, ביי [סוף]")
    heard = []
    t = await play(businesses["studio-liba"], llm, customer("ready"), now=lambda: NOW, seed=2, tell=lambda who, x: heard.append(who))
    assert t.outcome == "booked" and t.good and heard[:2] == ["agent", "customer"]
    assert not any("[" in x for _, x in t.lines) and [x for x in t.lines if x[0] == "customer"][0][1].startswith("היי, חברה המליצה")


async def test_the_customer_sees_the_call_from_the_other_side(businesses):
    llm = FakeLLM("[סוף]")
    await play(businesses["studio-liba"], llm, customer("busy"), now=lambda: NOW)
    system, first = llm.calls[0]
    assert "הם מתקשרים אליך" in system["content"] and first["role"] == "user" and "גיא" in first["content"]


async def test_a_call_that_goes_nowhere_ends(businesses):
    t = await play(businesses["studio-liba"], FakeLLM(*["אממ"] * 40), customer("chatty"), turns=5, now=lambda: NOW)
    assert sum(who == "customer" for who, _ in t.lines) <= 5


async def test_what_the_owner_learns(businesses):
    b = businesses["studio-liba"]
    llm = FakeLLM("יש לכם הנחה לסטודנטים?", "ומה לגבי חניה?", "תודה, ביי [סוף]")
    talks = [t async for t in play_all(b, llm, [customer("asker")], now=lambda: NOW)]
    m = measure(talks)
    assert m["calls"] == 1 and m["gaps"] == ["יש לכם הנחה לסטודנטים?"] and 0 < m["questions"] < 1 and m["words"] > 3 and m["at_once"] == 1


def test_measure_of_nothing():
    assert measure([])["questions"] == 0 and measure([Talk(customer("ready"))])["turns"] == 0


def test_simulate_from_the_command_line(tmp_path, monkeypatch, capsys):
    import shutil

    from conftest import ROOT

    from sochen import app, cli
    shutil.copytree(ROOT / "businesses", tmp_path / "businesses")

    class Model(FakeLLM):
        def __init__(self, *a, **k):
            super().__init__("השעה הראשונה", "דנה לוי", "0521234567", "כן", "תודה, ביי [סוף]")

        async def close(self):
            pass
    monkeypatch.setattr(app, "LLM", Model)
    assert cli.main(["--home", str(tmp_path), "simulate", "studio-liba", "--only", "ready"]) == 0
    out = capsys.readouterr().out
    assert "נקבעה פגישה" in out and "1 מתוך 1 שיחות" in out and "לקוח: היי, חברה המליצה" in out
    assert cli.main(["--home", str(tmp_path), "simulate", "studio-liba", "--only", "nobody"]) == 1
