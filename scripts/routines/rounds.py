"""The mod's own orders one after another, each {"order": name, ...}; an order with "anyway" may fail."""
import contextlib


async def run(body, orders, times=1):
    answers = []
    for _ in range(times):
        for o in orders:
            o = dict(o)
            name, anyway = o.pop("order"), o.pop("anyway", False)
            body.say(name)
            # (At the Tool Station others take out what lies in it.)
            async with body.turn("tool station") if name == "mend" else contextlib.nullcontext():
                answers = (answers + [await (body.attempt if anyway else body.order)(name, **o)])[-20:]
            body.got(answers=answers)
    return {}
