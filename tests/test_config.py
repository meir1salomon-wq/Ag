"""קובץ ההגדרות: ברירות מחדל, והודעה ברורה בעברית על כל טעות."""

import pytest

from sochen.config import ConfigError, load_config


def write(tmp_path, text):
    (tmp_path / "sochen.yaml").write_text(text, encoding="utf-8")
    return tmp_path


def test_works_without_a_file(tmp_path):
    c = load_config(tmp_path)
    assert c.server.port == 8700 and c.server.host == "127.0.0.1" and c.calls.limit == 2 and not c.phone
    assert c.data == tmp_path / "data" and c.path("models/blue") == tmp_path / "models/blue"


def test_reads_values(tmp_path):
    c = load_config(write(tmp_path, """
llm: {kind: openai, url: "http://127.0.0.1:8081", model: gemma}
calls: {limit: 4}
outbound: {tries: 5}
phone:
  - {server: sip.example.com, user: "100", password: "0123", business: studio, numbers: {0771234567: galnet, "036543210": studio}}
"""))
    assert c.llm.model == "gemma" and c.calls.limit == 4 and c.outbound.tries == 5 and "ראשון" in c.outbound.hours
    assert c.phone[0].password == "0123" and c.phone[0].name == "קו 1"
    assert c.phone[0].numbers["036543210"] == "studio"


@pytest.mark.parametrize("text,says", [
    ("llm: {modle: x}", "modle"), ("calls: {limit: הרבה}", "calls.limit"), ("foo: 1", "foo"), ("llm: [1", "לא תקין"),
    ("phone: [{user: a}]", "server"), ("llm: {kind: magic}", "llm.kind"), ("server: {host: 0.0.0.0}", "server.password"), ("calls: 5", "calls"),
    ("- a", "sochen.yaml")])
def test_mistakes_are_explained(tmp_path, text, says):
    with pytest.raises(ConfigError, match=says.replace(".", r"\.")):
        load_config(write(tmp_path, text))


def test_open_server_with_password(tmp_path):
    assert load_config(write(tmp_path, "server: {host: 0.0.0.0, password: 12345}")).server.password == "12345"
