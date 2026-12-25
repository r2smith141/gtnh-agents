"""The mod's own orders one after another, each {"order": name, ...}; an order with "anyway" may fail."""


async def run(body, orders, times=1):
    answers = []
    for _ in range(times):
        for o in orders:
            o = dict(o)
            name, anyway = o.pop("order"), o.pop("anyway", False)
            body.say(name)
            answers = (answers + [await (body.attempt if anyway else body.order)(name, **o)])[-20:]
            body.got(answers=answers)
    return {}
