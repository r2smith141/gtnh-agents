"""How a thing went wrong, in a word a program can act on. (The mod tells it in sentences.)"""
import re

KINDS = "missing unseen unreachable tool full died hungry time busy args other bug".split()

# The first that fits, so the narrower come first.
_WORDS = [
    ("died", r"^died\b|dead \(respawn"),
    ("busy", r"\bbusy: |in use by .* all this while"),
    ("hungry", r"nothing to eat|too hungry"),
    ("tool", r"nothing carried gets the drops|worn out|to break with what is carried|cannot be broken with what is in hand|no tool"),
    ("missing", r": missing \d|\bis carried\b|\bcarries no\b|chests about hold no more|short of fuel|nothing of .* went in|nothing in hand|no fuel\b"),
    ("full", r"\bno room\b|furnaces free for it are full|no furnace is free"),
    ("args", r"nothing is called|must be |no crafting recipe makes|no recipe for|makes nothing of|not an order|no such order|what to fetch|is no fuel"),
    ("time", r"out of time|gave up waiting"),
    ("unreachable", r"that could be got|no way to|stuck on the way|nowhere a body can stand|keeps changing|could not come to|does not open"
                    r"|out of reach|not in sight|no face to put"),
    ("unseen", r"has been seen within|nobody has seen|no .* (found )?within \d+ blocks|no chest within|no furnace"),
]


def classify(words):
    for kind, pattern in _WORDS:
        if re.search(pattern, str(words)):
            return kind
    return "other"


def lacks(words):
    """What an error of 'craft' says is missing: {kind: how many}, each kind as the mod's orders take it."""
    at = str(words).find(": missing ")
    if at < 0:
        return {}
    # (What stands in brackets after an ore's name are only examples of it.)
    rest = re.sub(r"(ore:\S+) \(.*?(?:\[.*?\]).*?\)(?=,|$| \()", r"\1", str(words)[at + 10:])
    out = {}
    for m in re.finditer(r"(?:^|, )(\d+) (?:(ore:[^\s,]+)|[^\[]*?\[([^\]]+)\])", rest):
        kind = m.group(2) or m.group(3)
        # (Of a tool the mod says how often it is wanted: one serves for all.)
        out[kind] = 1 if "craftingTool" in kind or "metatool" in kind else out.get(kind, 0) + int(m.group(1))
    return out


class Failed(Exception):
    """The world stood in the way. kind: one of KINDS; lacks: what it would take; answer: the mod's own answer."""

    def __init__(self, why, kind=None, lacks=None, answer=None):
        super().__init__(why)
        self.why = str(why)
        self.kind = kind or classify(why)
        self.lacks = lacks or {}
        self.answer = answer or {}
