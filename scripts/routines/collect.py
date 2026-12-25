"""Bring out what a furnace or a machine has made, waiting for it a while if it is not done."""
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
        await body.sleep(min(5, max(0.5, end - time.monotonic())), f"{what} to be done")
    if store and kinds:
        await body.stow(store, kinds)
    if got < count:
        raise Failed(f"{got} of {count} {what} were done after {wait} s", "time")
    return {"got": got}
