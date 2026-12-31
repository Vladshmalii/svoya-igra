"""Offline check: .siq parsing and the game rules. Run: python test_rules.py"""
import asyncio
import tempfile
import zipfile
from pathlib import Path

import server
from siq_parser import parse_siq_file

XML = """<package name="T" version="5" xmlns="https://github.com/VladimirKhil/SI/blob/master/assets/siq_5.xsd"><rounds>
<round name="R"><themes><theme name="A"><questions>
<question price="100"><params><param name="question" type="content"><item type="image" isRef="True">кот 1.png</item><item>Кто это?</item></param></params>
<right><answer>Кот</answer></right></question>
<question price="200"><params><param name="answerType">select</param><param name="answerOptions" type="group">
<param name="A" type="content"><item>Да</item></param><param name="B" type="content"><item>Нет</item></param></param></params>
<right><answer>B</answer></right></question>
</questions></theme></themes></round></rounds></package>"""

with tempfile.TemporaryDirectory() as tmp:
    siq = Path(tmp) / "t.siq"
    with zipfile.ZipFile(siq, "w") as z:
        z.writestr("content.xml", XML)
        z.writestr("Images/%D0%BA%D0%BE%D1%82%201.png", b"png")
    pack = parse_siq_file(siq, Path(tmp) / "media", "/media/t")
    first, second = pack["rounds"][0]["themes"][0]["questions"]
    assert first["content"][0]["type"] == "image" and len(list((Path(tmp) / "media").iterdir())) == 1
    assert second["options"] == ["Да", "Нет"] and second["answer"] == "Нет"

assert server.check_exact("кот!", first) is True
assert server.check_exact("пёс", first) is None          # goes to the AI
assert server.check_exact("Да", second) is False         # a wrong button never needs the AI
assert server.check_exact("по-моему да", second) is None

room = server.room
room.openai_api_key = None
room.pack, room.round_idx = pack, 0
room.players = {p: {"name": p, "score": 0, "connected": True, "ws": None} for p in "ab"}
room.reset_game()


async def main():
    assert room.open_question(0, 0, "a")
    assert not room.open_question(0, 1, "b")             # one question at a time
    assert room.public_question()["answer"] is None
    await server.submit_answer("b", "Кот")               # did not buzz
    assert room.players["b"]["score"] == 0
    assert room.buzz("a") and not room.buzz("b")
    await server.submit_answer("a", "пёс")               # no key: a human decides
    assert room.current_question["state"] == "manual"
    room.wrong("a")
    assert room.players["a"]["score"] == -100 and not room.buzz("a") and room.buzz("b")
    await server.submit_answer("b", "кот")
    assert room.players["b"]["score"] == 100 and room.picker_player_id == "b"
    assert not room.open_question(0, 1, "a") and room.open_question(0, 1, "b")
    room.buzz("a")
    await server.submit_answer("a", "Да")                # AI/option says no
    room.overturn()
    assert room.players["a"]["score"] == 100             # -100 + penalty back 200 + 200 - 200 back

tap = {"tap": {"point": [0.5, 0.5, 2.0]}, "deviation": 0.1}
assert server.check_exact("0.55,0.6", tap) is True and server.check_exact("0.8,0.5", tap) is False
assert server.check_exact("мимо", tap) is False

asyncio.run(main())


async def stray_speech():
    """Words picked up by the microphone must not count against a picture-tap question."""
    room.current_question = {"state": "reading", "tap": tap["tap"], "price": 100}
    room.buzzer_winner_id, before = "a", room.players["a"]["score"]
    await server.submit_answer("a", "вот он слева")
    assert room.current_question["state"] == "reading" and room.players["a"]["score"] == before

asyncio.run(stray_speech())
print("OK")
