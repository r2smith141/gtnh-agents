"""Where something may be put up beside a store: on firm ground, in nobody's way and in nobody's house."""

# The eight cells round one, in a ring: the even ones are its sides.
RING = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
SOFT = ("water", "lava", "sand", "leaves", "farmland", "chest", "crafting_table")


class Ground:
    """What was seen of the cells round a place; `forget` once something has been put down there."""

    def __init__(self, body, near):
        self.body, self.near, self.seen, self.taken = body, near, {}, None

    def forget(self):
        self.seen.clear()

    async def block(self, *at):
        if at not in self.seen:
            self.seen[at] = await self.body.block(list(at))
        return self.seen[at]

    async def _open(self, x, y, z):
        """Whether a body can stand there: a way goes over air two high."""
        return bool((await self.block(x, y, z)).get("air") and (await self.block(x, y + 1, z)).get("air"))

    async def somebodys(self, x, y, z):
        """Whether the cell is in what a player has claimed or built."""
        if self.taken is None:
            a = await self.body.order("base", near=list(self.near), radius=16)
            boxes = [b["box"] for b in (*a.get("claims", ()), *a.get("built", ())) if b.get("box")]
            # (What holds the store itself is where the agents were told to keep their things.)
            self.taken = [b for b in boxes if not self._within(b, *(int(v // 1) for v in self.near))]
        return any(self._within(b, x, y, z) for b in self.taken)

    @staticmethod
    def _within(box, *at):
        return all(box[i] <= v <= box[i + 3] for i, v in enumerate(at))

    async def fits(self, x, y, z):
        if not await self._open(x, y, z) or await self.somebodys(x, y, z):
            return False
        under = await self.block(x, y - 1, z)
        if under.get("air") or not under.get("seen", True) or "tile" in under or any(w in under.get("id", "") for w in SOFT):
            return False
        for dx, dz in RING[::2]:
            b = await self.block(x + dx, y, z + dz)
            # (Nor before a door, nor before a machine or a table, which somebody has to come to.)
            if any(w in b.get("id", "") for w in ("door", "gate")) or "tile" in b and "chest" not in b.get("id", ""):
                return False
        ring = [await self._open(x + dx, y, z + dz) for dx, dz in RING]
        # Its open sides have to be joined round it, or it shuts a way: a passage, its bend, or where three meet. (Over a corner
        # nobody walks: from one side to the next it goes by the cell between them.)
        sides = [i for i in range(0, 8, 2) if ring[i]]
        joints = sum(ring[i] and ring[(i + 1) % 8] and ring[(i + 2) % 8] for i in range(0, 8, 2))
        return bool(sides) and joints >= len(sides) - 1
