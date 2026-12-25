"""Put blocks where they belong: a list of them, or a box of one kind (walls, floor, hollow, fill). What stands already
is left, so the same job given again goes on where it ended."""
from gtnh import Failed


def box_cells(box, shape):
    (x0, x1), (y0, y1), (z0, z1) = (sorted((box[i], box[i + 3])) for i in range(3))
    for y in range(y0, y1 + 1):
        for z in range(z0, z1 + 1):
            for x in range(x0, x1 + 1):
                side, end = x in (x0, x1) or z in (z0, z1), y in (y0, y1)
                if shape == "fill" or shape == "walls" and side or shape == "hollow" and (side or end) or shape == "floor" and y == y0:
                    yield x, y, z


def is_kind(block, kind):
    for one in kind.split("|"):
        name, _, meta = one.strip().partition("@")
        if block.get("id") == (name if ":" in name else "minecraft:" + name) and (not meta or meta == "*" or int(meta) == block.get("meta")):
            return True
    return False

LONG = True  # (Fed first, and with food along.)


async def run(body, blocks=None, box=None, kind=None, shape="walls", but=(), store=None):
    if blocks is None:
        if not box or not kind or shape not in ("walls", "floor", "hollow", "fill"):
            raise Failed("blocks, or box and kind (and shape: walls, floor, hollow, fill)", "args")
        blocks = [[*c, kind] for c in box_cells(box, shape)]
    leave = {tuple(c) for c in but}
    todo = {tuple(b[:3]): b[3] for b in blocks if tuple(b[:3]) not in leave}
    total, placed, stood = len(todo), 0, 0
    if todo:
        await body.come_to(min(todo), far=24)
    why = {}
    for turn in range(3):
        before = len(todo)
        why = {}
        rest = dict(todo)
        while rest:
            pos = (await body.pulse())["pos"]
            # Course by course from below, in each the nearest first.
            at = min(rest, key=lambda c: (c[1], (c[0] + .5 - pos[0]) ** 2 + (c[2] + .5 - pos[2]) ** 2))
            what = rest.pop(at)
            if is_kind(await body.block(at), what):
                stood += 1
                del todo[at]
                continue
            body.say(f"placing {what} at {at[0]} {at[1]} {at[2]} ({total - len(todo)} of {total} stand)")
            a = await body.attempt("place", at=list(at), what=what)
            if a.get("ok") is False and a["kind"] == "missing":
                need = sum(1 for k in todo.values() if k == what)
                if not store or not await body.fetch(store, {what: min(need, 256)}):
                    raise Failed(f"no {what} left, for {need} more", "missing", {what: need})
                rest[at] = what
                continue
            if a.get("ok") is False:
                why[at] = a["error"]
                continue
            placed += 1
            del todo[at]
            body.got(placed=placed, stood=stood, left=len(todo))
        if not todo or len(todo) == before:
            break
    body.got(placed=placed, stood=stood, left=len(todo))
    if todo:
        at, e = next(iter(why.items()))
        raise Failed(f"{len(todo)} of {total} could not be put; {at[0]} {at[1]} {at[2]}: {e}")
    return {}
