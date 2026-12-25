"""Bring out what a furnace or a machine has made, waiting for it a while if it is not done. One that holds nothing any more and is not
at work ends it at once: somebody was there before. 'gone' tells how much he had taken: it goes to the store with his."""
import time

from gtnh import Failed


async def spent(body, at, holds):
    """Whether nothing more will come of a machine. (What it works at is in none of its slots, so an empty one may be at work; of one that
    does not say whether it is, it is not known.)"""
    if holds:
        return False
    gt = (await body.block(at, machine=True)).get("gregtech") or {}
    return "isActive" in gt and not gt["isActive"] and not gt.get("mMaxProgresstime")


async def run(body, what, count, from_, store=None, wait=120):
    end, got, kinds, over = time.monotonic() + wait, 0, {}, 0
    await body.reach(from_)
    furnace = "furnace" in (await body.block(from_)).get("id", "")
    while True:
        if furnace:
            a = await body.attempt("smelt", near=from_)
        else:
            a = await body.attempt("tend", at=from_, take=[{"what": what, "count": count - got}])
        if a.get("ok") is False:
            raise Failed(a["error"], a["kind"], answer=a)
        for k, n in a.get("took", {}).items():
            kinds[k] = kinds.get(k, 0) + n
        got = sum(kinds.values())
        body.got(got=got, gained=kinds)
        # (Looked at twice: between two pieces a machine stands still for a moment.)
        over = over + 1 if not a.get("took") and (not a.get("burning") and not a.get("notes") if furnace else await spent(body, from_, a.get("holds"))) else 0
        if got >= count or over > 1 or time.monotonic() >= end:
            break
        await body.sleep(1 if over else min(5, max(0.5, end - time.monotonic())), f"{what} to be done")
    if store and kinds:
        await body.stow(store, kinds)
    if got < count and over < 2:
        raise Failed(f"{got} of {count} {what} were done after {wait} s", "time")
    return {"got": got, **({"empty": True, "gone": count - got} if got < count else {})}
