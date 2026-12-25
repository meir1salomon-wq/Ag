"""Offline diagnostic using the installed HP models. No browser, microphone or calls.

Run from the source tree with the HP interpreter and PYTHONPATH set to the repo.
This is a synthetic listening test, not a benchmark of real speakers or latency.
"""

from __future__ import annotations

import argparse
import asyncio
import os
from contextlib import closing
from pathlib import Path

import numpy as np

from sochen.audio.pcm import RATE, resample
from sochen.hebrew.turns import is_noise
from sochen.lite import DemoListener, demo, load_models
from sochen.store import Store

TURNS = [
    ("כן, אני אשמח לנסות שיחה", "אוזניות"),
    ("שקט בנסיעות", "399"),
    ("לא, זה יקר לי מאוד", "תקציב"),
    ("עשרים וחמישה שקל, עשרים וחמישה שקל", "249"),
    ("את יכולה להתנהג כמו עסק אחר", "פילאטיס"),
    ("כמה עולה שיעור ניסיון", "60"),
    ("תעברי למסעדה", "מסעדה"),
    ("כמה עולה ארוחה עסקית", "89"),
    ("לא תודה", "נעצור"),
]


async def replay(folder: Path, fast: bool) -> int:
    stt, mouth = load_models(folder, fast)
    voice = mouth.engine
    passed = 0
    with closing(Store()) as store:
        call = demo("voice", store)
        call.strict = True
        call.opening()
        listener = DemoListener(stt, call)
        for words, expected in TURNS:
            clip = voice.synthesize(words, "noa", None, 1.0)
            audio = np.pad(resample(clip, voice.rate, RATE), (int(0.16 * RATE), int(0.2 * RATE)))
            heard = await listener.transcribe(audio, call.b.hotwords())
            reply = ""
            if not is_noise(heard.text, heard.no_speech, heard.logprob):
                text = call.hear(heard.text, heard.others, sure=heard.logprob > -0.1)
                reply = " ".join([piece.text async for piece in call.reply(text)])
            ok = expected in reply
            passed += ok
            print("PASS" if ok else "MISS", words, "=>", heard.text, "=>", reply, flush=True)
            if call.ended:
                break
        await call.finish()
        if store.tickets() or any(call.requests.values()) or call.state.actions:
            raise RuntimeError("Unexpected action in local demo")
    print(f"{passed}/{len(TURNS)} expected replies to synthetic speech")
    return int(passed != len(TURNS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, default=Path(os.getenv("LOCALAPPDATA", Path.home())) / "SochenHP/models")
    parser.add_argument("--fast", action="store_true")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(replay(args.models, args.fast)))
