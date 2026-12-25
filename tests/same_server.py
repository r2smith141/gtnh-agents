"""Whether the server on a control port is the one in a folder, asked before a test wipes a board or an inventory there.
Nothing is changed by the asking but one line in the server's console ("list"). The server of the game that is played is
refused whatever else is so."""
import re
import sys
import time
from pathlib import Path

PLAYED = (25660, 26660, 27660)  # the ports of the game that is played: control, the scripts' line, the runner
ANY = 25620                     # what the mod takes when it is told no port, so whose server it is nobody can say
UP, DOWN = "control API on ", "control API failed to start"
LOGS = ("console.log", "latest.log", "fml-server-latest.log")


def settings(server):
    """{(section, key): value} of the mod's config in a server's folder."""
    out, section = {}, None
    for line in (Path(server) / "config" / "gtnhagents.cfg").read_text(encoding="utf-8", errors="replace").splitlines():
        if m := re.match(r"\s*\"?(\w+)\"?\s*\{", line):
            section = m[1]
        elif m := re.match(r"\s*[SIBD]:\"?([\w.]+)\"?=(.*)", line):
            out[section, m[1]] = m[2].strip()
    return out


def played(port, server, told):
    """Why this is the server of the game that is played, or None."""
    if port in PLAYED or told.get(("control", "port")) in map(str, PLAYED):
        return "port %d is that of the game that is played" % (port if port in PLAYED else int(told["control", "port"]))
    if port == ANY:
        return "port %d is the one the mod takes by itself, so it may be anybody's: give the test's server another" % port
    if part := next((p for p in Path(server).resolve().parts if re.match(r"play(\b|[-_ ])", p, re.I)), None):
        return "%s is the folder of the game that is played" % part
    if told.get(("agents", "party")) and told.get(("agents", "claims")):
        return "its agents are in %s's party and %s claims rewards for them: that is a game that is played" % (told["agents", "party"], told["agents", "claims"])
    return None


def sizes(server):
    return {f: f.stat().st_size for n in LOGS if (f := Path(server) / "logs" / n).exists()}


def since(file, start):
    with open(file, "rb") as f:
        f.seek(start if start <= file.stat().st_size else 0)
        return f.read().decode("utf-8", "replace")


def other(port, server, wait=15):
    """Why the server on `port` is not (known to be) the one in `server`, in words; None if it is, and may be used."""
    server = Path(server)
    if why := played(port, server, {}):
        return why
    try:
        told = settings(server)
        lines = (server / "logs" / "gtnhagents.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as e:
        return "%s is no server's folder with the mod in it (%s)" % (server, e)
    if why := played(port, server, told):
        return why
    if told.get(("control", "port")) != str(port):
        return "the server in %s is set to port %s, not %d" % (server, told.get(("control", "port")), port)
    # (Of two servers set to one port only the first gets it, and the other's log says so.)
    last = next((s for s in reversed(lines) if UP in s or DOWN in s), "")
    if not re.search(re.escape(UP) + r"\S+:%d\b" % port, last):
        return "the server in %s has not got port %d: its log's last word on it is \"%s\"" % (server, port, last)
    # That it runs now, and is not the leavings of one that did: its console answers.
    before = sizes(server)
    with open(server / "console.in", "a", newline="\n") as f:
        f.write("list\n")
    end = time.monotonic() + wait
    while time.monotonic() < end:
        time.sleep(.25)
        if any("players online" in since(f, before.get(f, 0)) for f in sizes(server)):
            return None
    return "the server in %s does not answer at its console: it is not running" % server


def joins(ask, name, server, wait=10):
    """An agent sent away, if it is there, and called: whether the log in that folder tells of its coming."""
    log = Path(server) / "logs" / "gtnhagents.log"
    ask("despawn", name=name)
    start = log.stat().st_size
    a = ask("spawn", name=name)
    if a.get("ok") is False:
        sys.exit("%s does not come: %s (agents.max?)" % (name, a.get("error")))
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if " %s joined " % name in since(log, start):
            return True
        time.sleep(.25)
    ask("despawn", name=name)
    return False
