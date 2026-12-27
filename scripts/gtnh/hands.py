"""What several routines do with a block in hand. (Read once: a change here wants the runner started again.)"""

SLOW = 40    # ticks that a block may take from his own cell, two seconds where the server keeps up


async def put_from(body, at, what, cell, back=True):
    """A block put there from that cell of his feet, if he stands in it: whether that was tried. Not in it any more (a current took him
    along), he may walk back, one short try, if `back`; else there is no order: `place` told of a cell he is not in walks and digs its way
    to it."""
    # (By the mod's own measure of the feet's cell: afloat, or on farmland, mud or soul sand they are a little under the height of the cell.)
    on_it = lambda pos: [int(v // 1) for v in (pos[0], pos[1] + 0.2, pos[2])] == list(cell)
    if not on_it((await body.pulse())["pos"]):
        if not back:
            return False
        await body.attempt("goto", to=[cell[0] + 0.5, cell[1], cell[2] + 0.5], range=0.4, walk=True, maxFall=1, ticks=40)
        if not on_it((await body.pulse())["pos"]):
            return False
    # (A block takes seven ticks. After a good second he may be on his way back to the cell, however far round and through whatever rock
    # that is: that is ended. But where he still stands in it, it is the server that is slow, and a hole on lava would never be shut.)
    a = await body.attempt("place", at=list(at), what=what, from_=list(cell), wait=1.2)
    for _ in range(20):
        if not a.get("running") or a.get("ticks", SLOW) >= SLOW or not on_it(a["pos"]) or "breaking" in str(a.get("doing")):
            break
        a = await body.attempt("wait", wait=0.3)
    if a.get("running"):
        await body.attempt("stop")
    return True
