"""Bring out what a furnace or a machine has made, waiting for it a while if it is not done. 'gone' tells how much of it somebody
else had taken out of the furnaces before, who smelts the same there: it goes to the store with his."""
import time

from gtnh import Failed


async def run(body, what, count, from_, store=None, wait=120):
    end, got, kinds = time.monotonic() + wait, 0, {}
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
        if got >= count or time.monotonic() >= end:
            break
        if furnace and store and not a.get("burning"):
            # (Nothing is in there any more, lit or not.)
            await body.stow(store, kinds)
            return {"got": got, "gone": count - got}
        await body.sleep(min(5, max(0.5, end - time.monotonic())), f"{what} to be done")
    if store and kinds:
        await body.stow(store, kinds)
    if got < count:
        raise Failed(f"{got} of {count} {what} were done after {wait} s", "time")
    return {"got": got}
