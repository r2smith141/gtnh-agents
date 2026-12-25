#!/usr/bin/env python3
"""Quests shared in the quest book's party (Party.java), and what agents do there by its buttons (Claims.java).

    tests/party.py <server directory> [port]

Starts and stops the server by itself (run-headless.sh) and plays in a new world each time (PartyTest-...);
it deletes nothing. Forge, BetterQuesting with the pack's config/betterquesting and what those need are enough: no full pack.
"Boss" stands for the player: owner of the party, away at first. (An agent by that name, for want of a client.)
"""
import base64, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request, uuid

server = sys.argv[1]
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25670
WORLD, failed = time.strftime("PartyTest-%m%d-%H%M%S"), []
BOOK = os.path.join(server, WORLD, "betterquesting")


def quest(high, low):
    return uuid.UUID(int=(high % 2**64) << 64 | low % 2**64)


DIRT = quest(0, 0)  # "Your First Night": carry 8 dirt
CLAIMED = quest(-6502977507987861941, -7688742850291984857)
ALONE = quest(6030998045467231653, -5633785243568862283)
UNCLAIMED, LATER = quest(0, 1204), quest(0, 2)
HAND_IN, TICK = quest(0, 474), quest(0, 1866)  # "Upgrade 2.0": 256 cobblestone; "Options For Finding Zinc": a box, after it


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        return json.load(e)


def console(*lines):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:600]), flush=True)
    if not ok:
        failed.append(what)


def until(what, test, seconds):
    """Checked again and again till it is so."""
    begun = time.time()
    while True:
        got = test()
        if got is True or time.time() - begun > seconds:
            return check("%s (%.0f s)" % (what, time.time() - begun), got is True, got)
        time.sleep(0.5)


def who(name):
    d = bytearray(hashlib.md5(("Agent:" + name).encode()).digest())
    d[6], d[8] = d[6] & 0x0F | 0x30, d[8] & 0x3F | 0x80
    return str(uuid.UUID(bytes=bytes(d)))


def complete(q, name):
    console("bq_admin complete %s %s" % (base64.urlsafe_b64encode(q.bytes).decode(), who(name)))


def state(name, q):
    return ask("quests", name=name, id=q.hex).get("state")


def done(name, *qs):
    got = [state(name, q) for q in qs]
    return all(s == "done" for s in got) or got


def within(name):
    r = ask("party", name=name)
    p = r.get("party")
    return isinstance(p, dict) and any(m.startswith(name + " (") for m in p["members"]) or r


def kept(name):
    """Quest -> whether its reward is claimed, as the book has it on the disk."""
    path = os.path.join(BOOK, "QuestProgress", who(name) + ".json")
    if not os.path.isfile(path):
        return {}
    out = {}
    for q in json.load(open(path, encoding="utf-8"))["questProgress:9"].values():
        for e in q.get("completed:9", {}).values():
            out[quest(q["questIDHigh:4"], q["questIDLow:4"])] = bool(e.get("claimed:1"))
    return out


def book():
    """The quests as the book has them, by id."""
    db = json.load(open(BOOK + "/QuestDatabase.json", encoding="utf-8"))
    return {quest(q["questIDHigh:4"], q["questIDLow:4"]): q for q in db["questDatabase:9"].values()}


def unlock(quests, q):
    """The quests before it done for all: the book finishes a quest, and pays one, only for whom it is open."""
    for before in quests[q]["preRequisites:9"].values():
        for name in ("Boss", "Ada", "Bram"):
            complete(quest(before["questIDHigh:4"], before["questIDLow:4"]), name)


def carried(name):
    return json.dumps(ask("state", name=name).get("inventory"), sort_keys=True)


def save():
    console("save-all")
    time.sleep(4)


def start():
    # (By its whole path: Windows would take the bash of its own Linux, which knows no /c/.)
    p = subprocess.Popen([shutil.which("bash"), "run-headless.sh"], cwd=server)
    for _ in range(240):
        time.sleep(0.5)
        try:
            if ask("agents").get("ok"):
                return p
        except OSError:
            if p.poll() is not None:
                break
    sys.exit("the server did not come up: see logs/console.log")


def stop(p):
    console("stop")
    p.wait(90)


def setting(path, pattern, line):
    s = open(path, encoding="utf-8").read()
    s, n = re.subn(pattern, line, s)
    if not n:
        s = re.sub(r"(?m)^agents \{\n", "agents {\n    %s\n" % line.strip(), s)
    open(path, "w", encoding="utf-8", newline="\n").write(s)


setting(server + "/server.properties", r"(?m)^level-name=.*", "level-name=" + WORLD)
setting(server + "/config/gtnhagents.cfg", r"(?m)^ *S:party=.*", "    S:party=Boss")
setting(server + "/config/gtnhagents.cfg", r"(?m)^ *S:claims=.*", "    S:claims=Ada")
os.makedirs(BOOK)
json.dump({"parties:9": {"0:10": {"partyID:3": 0, "properties:10": {"betterquesting:10": {"name:8": "New Party"}},
           "members:9": {"0:10": {"uuid:8": who("Boss"), "status:8": "OWNER"}}}}}, open(BOOK + "/QuestingParties.json", "w"))
json.dump({"nameCache:9": {"0:10": {"name:8": "Boss", "uuid:8": who("Boss"), "isOP:1": 0}}}, open(BOOK + "/NameCache.json", "w"))

p = start()
try:
    complete(CLAIMED, "Boss"), complete(CLAIMED, "Boss"), complete(UNCLAIMED, "Boss"), complete(ALONE, "Ada")
    time.sleep(1)
    ask("spawn", name="Ada")
    until("an agent is taken into the party of a player who is away", lambda: within("Ada"), 15)
    until("what the party had done is done for it", lambda: done("Ada", CLAIMED, UNCLAIMED), 5)
    check("what it had done alone is wiped", state("Ada", ALONE) != "done", state("Ada", ALONE))
    ask("spawn", name="Bram")
    until("a second agent too", lambda: within("Bram"), 15)
    # (The book makes a player's list of open quests every 10 s, and looks at what is carried only as that changes:
    # a thing that comes before the first list is not counted, for a player no more than for an agent.)
    time.sleep(12)
    console("give Ada minecraft:dirt 8")
    until("what one does is done for both", lambda: done("Ada", DIRT) is True and done("Bram", DIRT), 20)
    ask("spawn", name="Cora")
    until("a later agent too, with that quest done", lambda: within("Cora") is True and done("Cora", DIRT), 15)
    save()
    cora, boss = kept("Cora"), kept("Boss")
    check("the rewards from before count as claimed for who joined", all(cora.get(q) for q in (CLAIMED, UNCLAIMED, DIRT)), str(cora))
    check("the owner's rewards are untouched", boss.get(CLAIMED) is True and boss.get(UNCLAIMED) is False and not boss.get(DIRT), str(boss))
    ask("spawn", name="Boss")
    until("the owner finds the agents' quest done on coming back", lambda: done("Boss", DIRT), 15)
    save()
    check("with its reward still to claim", kept("Boss").get(DIRT) is False, str(kept("Boss")))
    complete(LATER, "Boss")
    until("a quest finished for one alone reaches the others", lambda: done("Ada", LATER) is True and done("Bram", LATER), 75)
    save()
finally:
    stop(p)

path = BOOK + "/QuestingParties.json"
parties = json.load(open(path, encoding="utf-8"))
members = parties["parties:9"]["0:10"]["members:9"]
check("the party is kept over a stop, all four in it", len(members) == 4, members)
left = [m for m in members.values() if m["uuid:8"] != who("Cora")]
parties["parties:9"]["0:10"]["members:9"] = {"%d:10" % i: m for i, m in enumerate(left)}
json.dump(parties, open(path, "w", encoding="utf-8"))

p = start()
try:
    for _ in range(60):
        if {"Ada", "Cora"} <= {a["name"] for a in ask("agents").get("agents", [])}:
            break
        time.sleep(0.5)
    until("after a restart the agents are in the party still", lambda: within("Ada"), 15)
    time.sleep(8)
    r = ask("party", name="Cora")
    check("one that was put out stays out", r.get("party") == "none", r)
    r = ask("party", name="Cora", accept=0)
    check("and cannot accept what it was not sent", r.get("ok") is False and "no invitation" in r.get("error", ""), r)

    quests = book()
    r = ask("tick", name="Bram", id=TICK.hex)
    check("a box is not ticked before its quest is open", r.get("ok") is False and "locked" in r.get("error", ""), r)
    unlock(quests, HAND_IN)
    time.sleep(1)
    r = ask("handin", name="Bram", id=HAND_IN.hex)
    check("who carries nothing hands nothing in", r.get("ok") is True and r["taken"] == [] and r["tasks"].startswith("0 of 1"), r)
    r = ask("claim", name="Ada", id=HAND_IN.hex)
    check("no reward for a quest not done", r.get("ok") is False and "not done" in r.get("error", ""), r)
    console("give Bram minecraft:cobblestone 64", "give Bram minecraft:cobblestone 64", "give Bram minecraft:cobblestone 64", "give Bram minecraft:cobblestone 64",
            "give Bram minecraft:cobblestone 10")
    time.sleep(1)
    r = ask("handin", name="Bram", id=HAND_IN.hex)
    check("any agent hands in, and no more than is taken", r.get("ok") is True and r["taken"] == ["256 Cobblestone [minecraft:cobblestone@0]"] and r["tasks"].startswith("1 of 1"), r)
    until("which counts for the others", lambda: done("Bram", HAND_IN) is True and done("Ada", HAND_IN) is True and done("Boss", HAND_IN), 15)
    had = carried("Bram")
    r = ask("claim", name="Bram", id=HAND_IN.hex)
    check("an agent not named in the config gets no reward", r.get("ok") is False and "only Ada" in r.get("error", "") and carried("Bram") == had, r)
    r = ask("claim", name="Bram")
    check("nor the list of them", r.get("ok") is False, r)
    r = ask("claim", name="Ada")
    check("the one named is told what waits", HAND_IN.hex.lstrip("0") in [w["id"] for w in r.get("waiting", [])], r)
    had = carried("Ada")
    r = ask("claim", name="Ada", id=HAND_IN.hex)
    check("where there is a choice it has to choose", r.get("ok") is False and "choice" in r.get("error", "") and carried("Ada") == had, r)
    r = ask("claim", name="Ada", id=HAND_IN.hex, choice=3)
    check("among those there are", r.get("ok") is False and carried("Ada") == had, r)
    r = ask("claim", name="Ada", id=HAND_IN.hex, choice=1)
    check("and gets both the choice and the rest", r.get("ok") is True and len(r["got"]) == 2 and carried("Ada") != had, r)
    had = carried("Ada")
    r = ask("claim", name="Ada", id=HAND_IN.hex, choice=1)
    check("once", r.get("ok") is False and carried("Ada") == had, r)
    r = ask("tick", name="Bram", id=TICK.hex)
    check("any agent ticks a box", r.get("ok") is True and r["tasks"].startswith("1 of 1"), r)
    until("which counts for the others too", lambda: done("Ada", TICK), 15)
    r = ask("tick", name="Bram", id=HAND_IN.hex)
    check("a quest that is done is not done again", r.get("ok") is False and "done already" in r.get("error", ""), r)

    # The quests that pay without being asked: things only for the one who may have them.
    pays = [i for i, q in quests.items() if q["properties:10"]["betterquesting:10"].get("autoClaim:1")
            and any(w["rewardID:8"] != "bq_standard:questcompletion" for w in q["rewards:9"].values())]
    check("the book has such a quest", len(pays) > 0)
    ada, bram = carried("Ada"), carried("Bram")
    for q in pays:
        unlock(quests, q)
        complete(q, "Ada"), complete(q, "Bram")
    until("what pays by itself pays the one named", lambda: carried("Ada") != ada, 25)
    time.sleep(3)
    check("and nobody else", carried("Bram") == bram, carried("Bram"))
    save()
    got, bobs = kept("Ada"), kept("Bram")
    check("the book has it so on the disk", got.get(HAND_IN) is True and bobs.get(HAND_IN) is False and kept("Boss").get(HAND_IN) is False,
          [str(k.get(HAND_IN)) for k in (got, bobs, kept("Boss"))])
finally:
    stop(p)
print("%d failed" % len(failed) if failed else "all well")
sys.exit(bool(failed))
