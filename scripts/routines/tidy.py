"""Take down the treetops left hanging by those who cut from below. For hands with nothing else to do."""
from gtnh import Failed

FILL = "minecraft:dirt|minecraft:cobblestone"
EARTH = "minecraft:dirt"        # taken first: the cobblestone may lie there for something to be built


async def run(body, near=None, radius=32, count=64, store=None):
    near = near or store or (await body.state())["pos"]
    before = (await body.pulse())["carries"]
    if store and await body.count(FILL) < 6:
        # A few blocks to stand on. (None in the store: what can be had from the ground is taken all the same.)
        _, stored, _ = await body.stock(store, FILL, EARTH)
        if stored[FILL]:
            await body.come_to(store)
            await body.fetch(store, {EARTH if stored[EARTH] >= 6 else FILL: 6})
    body.say("clearing treetops")
    a = await body.attempt("gather", what="ore:logWood", count=count, near=near, radius=radius, hanging=True)
    # (Till there are no more, or none that can be got at: that is how it ends.)
    if a.get("ok") is False and a["kind"] in ("died", "busy", "args"):
        raise Failed(a["error"], a["kind"], answer=a)
    body.got(got=a.get("got", 0), gained=a.get("gained", {}))
    if store:
        now = (await body.pulse())["carries"]
        if more := [k for k, n in now.items() if n > before.get(k, 0)]:
            await body.stow(store, more)
    return {"got": a.get("got", 0), "left": "" if a.get("ok") else a["error"]}
