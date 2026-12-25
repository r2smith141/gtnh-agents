"""Go to the store and put away what is carried, but for what is to be kept."""
from gtnh import Failed


async def run(body, store, keep=()):
    await body.come_to(store)
    body.say("putting things away")
    a = await body.attempt("stow", near=store, radius=16, except_="|".join(keep) or None)
    body.got(put=a.get("put", {}))
    if a.get("ok") is False:
        raise Failed(a["error"], a["kind"], answer=a)
    await body.pocket(store)
    return {}
