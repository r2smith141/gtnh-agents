"""Give a machine its things and bring out what it makes. With 'leave' it is only loaded: 'collect' brings it out.
Things put in and still there are not taken for its work. The machine's power is somebody else's care."""
from gtnh import Failed


def moves(kinds):
    return [{"what": k["what"], "count": k.get("count", 1), **({"slot": k["slot"]} if "slot" in k else {})} for k in kinds]


async def run(body, at, put=(), machine=None, take=None, store=None, leave=False, wait=600):
    need = {}
    for p in put:
        need[p["what"]] = need.get(p["what"], 0) + p.get("count", 1)
    before = {}
    if store and need:
        await body.come_to(store)
        carried, _, _ = await body.stock(store, *need)
        before = await body.fetch(store, {k: n - carried[k] for k, n in need.items()})
    if need:
        have = await body.counts(need)
        lack = {k: n - have[k] for k, n in need.items() if have[k] < n}
        if lack:
            if store:
                await body.stow(store, before)
            raise Failed("not at hand: " + ", ".join(lack), "missing", lack)
    body.say(f"loading the {machine or 'machine'}")
    a = await body.order("tend", at=at, put=moves(put))
    if a.get("short"):
        raise Failed("; ".join(a["short"]), "full")
    ours = {k for k in a["put"]}
    gt = (await body.block(at, machine=True)).get("gregtech", {})
    left = max(0, gt.get("mMaxProgresstime", 0) - gt.get("mProgresstime", 0)) / 20
    if leave:
        return {"ready_in": round(left + 1), "running": bool(gt.get("isActive"))}
    waited = 0
    while True:
        gt = (await body.block(at, machine=True)).get("gregtech", {})
        if not gt.get("isActive") and waited >= 3:
            break
        if waited >= wait:
            raise Failed(f"the machine was not done in {wait} s", "time")
        await body.sleep(1, f"the {machine or 'machine'}")
        waited += 1
    holds = (await body.order("tend", at=at))["holds"]
    if take:
        out = moves(take)
    else:
        out = [{"slot": h["slot"], "count": h["count"]} for h in holds if f"{h['id']}@{h['meta']}" not in ours]
    if not out:
        raise Failed("it made nothing (no power, or not a recipe of its)", "other")
    made = (await body.order("tend", at=at, take=out))["took"]
    body.got(made=made)
    if store:
        await body.stow(store, made)
    return {}
