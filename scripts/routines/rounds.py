"""The mod's own orders one after another, each {"order": name, ...}; an order with "anyway" may fail."""
import contextlib

from gtnh import Failed


async def staying(body, o, anyway):
    """Standing at a furnace that burns is not being stuck. It ends when none burns, or nothing comes for three minutes."""
    try:
        with body.waiting("the furnaces"):
            return await body.run.routines.get("smelt").stayed(body, **o)
    except Failed as f:
        if not anyway or f.kind in ("died", "busy"):
            raise
        return f.answer or {"ok": False, "error": str(f), "kind": f.kind}


async def run(body, orders, times=1):
    answers = []
    for _ in range(times):
        for o in orders:
            o = dict(o)
            name, anyway = o.pop("order"), o.pop("anyway", False)
            body.say(name)
            # (At the Tool Station others take out what lies in it.)
            async with body.turn("tool station") if name == "mend" else contextlib.nullcontext():
                if name == "smelt" and o.pop("stay", False):
                    a = await staying(body, o, anyway)
                else:
                    a = await (body.attempt if anyway else body.order)(name, **o)
                answers = (answers + [a])[-20:]
            body.got(answers=answers)
    return {}
