"""Carry things from one store to another, in as many trips as it takes."""
from gtnh import Failed

LONG = True  # (Fed first, and with food along.)


async def run(body, take, from_, to):
    left = {t["what"]: t["count"] for t in take}
    moved = {}
    while any(n > 0 for n in left.values()):
        await body.come_to(from_)
        before = await body.counts(left)
        body.say("loading")
        got = await body.fetch(from_, left)
        after = await body.counts(left)
        came = {k: after[k] - before[k] for k in left}
        if not any(n > 0 for n in came.values()):
            lack = {k: n for k, n in left.items() if n > 0}
            raise Failed("the store has no more of: " + ", ".join(lack), "missing", lack)
        body.say("carrying")
        await body.come_to(to)
        await body.stow(to, got)
        for k, n in came.items():
            left[k] -= n
            moved[k] = moved.get(k, 0) + n
        body.got(moved=moved)
    return {"moved": moved}
