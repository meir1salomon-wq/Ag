"""Replay local sales scenarios without a phone line, LLM server or production store."""

import argparse
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

from sochen.bench import _peak, _times
from sochen.brain.business import load
from sochen.brain.conversation import Conversation
from sochen.brain.said import said
from sochen.store import Store


class Probe:
    """Count requests, including hidden prefill and summaries. No external calls."""
    last = {}

    def __init__(self, economy):
        self.economy = economy
        self.calls = dict(warm=0, stream=0, summary=0)

    def knows(self, system):
        return True                                          # the app has the model read the business before the first call

    async def warm(self, messages):
        self.calls["warm"] += 1

    async def stream(self, *args, **kwargs):
        self.calls["stream"] += 1
        yield "אפשר לדייק את השאלה?"

    async def json(self, *args, **kwargs):
        self.calls["summary"] += 1
        return {}


async def replay(path: Path, economy=True, verbose=False, repeat=1):
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not cases or repeat < 1 or any(not case["turns"] for case in cases):
        raise ValueError("need at least one repeat and non-empty scenarios")
    samples, failed, cpu_samples = [], [], []
    requests = dict(warm=0, stream=0, summary=0)
    catalog = {name: load(path.parent / name) for name in {case["business"] for case in cases}}
    start_cpu = time.process_time()
    for index in range(len(cases) * repeat):
        case = cases[index % len(cases)]
        llm, store = Probe(economy), Store()
        try:
            c = Conversation(catalog[case["business"]], llm, store,
                             now=lambda: datetime(2026, 12, 23, 11, 20), seed=1)
            c.strict = True
            c.opening()
            await c.warm()
            errors = []
            for i, (text, *expected) in enumerate(case["turns"], 1):
                cpu = time.process_time()
                start = time.perf_counter()
                reply = " ".join([part.text async for part in c.reply(text)])
                samples.append(time.perf_counter() - start)
                cpu_samples.append(time.process_time() - cpu)
                if verbose:
                    print(case["id"], i, text, "→", reply)
                if not reply or not all(value in reply for value in expected):
                    errors.append(f"turn {i}")
                await c.warm()
            result = await c.finish()
            if "outcome" in case and result["outcome"] != case["outcome"]:
                errors.append("outcome")
            orders = [t for t in store.tickets() if t["kind"] == "order" and t["status"] == "open"]
            if case.get("no_order") and (orders or c.state.did("payment_link")):
                errors.append("unexpected order")
            if "items" in case and (len(orders) != 1 or not any(a.get("items") == case["items"] for a in c.state.actions if a["kind"] == "payment_link")):
                errors.append("items")
            if "minutes" in case and [b["minutes"] for b in store.bookings()] != [case["minutes"]]:
                errors.append("calendar")
            if case.get("lead") and not any(row["phone"] for row in store.leads()):
                errors.append("lead")
            if llm.calls["stream"] or (economy and llm.calls["summary"]):
                errors.append("requires model")
            if errors:
                failed.append({"id": case["id"], "run": 1 + index // len(cases), "errors": errors})
            for k in requests:
                requests[k] += llm.calls[k]
        finally:
            store.close()
    cpu_elapsed = time.process_time() - start_cpu
    return {"cases": len(cases), "calls": len(cases) * repeat, "turns": len(samples), "failed": failed,
            "requests": requests, "reply_wall": _times(samples), "reply_cpu": _times(cpu_samples),
            "total_cpu_s": round(cpu_elapsed, 3), "peak_rss_mib": _peak()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=Path("examples/sales.json"))
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--prefill", action="store_true")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--cache", type=Path, help="Prepare the intent classifier before the calls, caching it in this directory")
    args = parser.parse_args()
    if args.cache:
        said(args.cache / "said.bin")
    report = asyncio.run(replay(args.path, not args.prefill, args.verbose, args.repeat))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(int(bool(report["failed"])))
