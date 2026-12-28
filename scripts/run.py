#!/usr/bin/env python3
"""Routines for the agents' bodies.

  python scripts/run.py --port N serve                          the runner, till it is stopped (one a server)
  python scripts/run.py --port N routines                       what there is to run
  python scripts/run.py --port N bodies | runs
  python scripts/run.py --port N start Ada gather '{"what": "ore:logWood", "count": 8}'     [--job j3] [--wait 50] [--team TEAM]
                                                                (who is reserved for a team is started only with that --team)
  python scripts/run.py --port N wait r7 [seconds] | stop r7
  python scripts/run.py --port N order state '{"name": "Ada"}'  one order straight to the mod

Every one of them needs --port, the control port of the server that is meant: none is guessed. A token: GTNH_TOKEN."""
import argparse
import asyncio
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gtnh import Broken, Line  # noqa: E402
from gtnh.runner import HERE, Runner, lasting  # noqa: E402


def kept(port, body, team):
    """Why this body is not to be started by this team: another has it for itself. (`python -m scheduler reserve NAME --team TEAM`)"""
    try:
        told = json.loads((HERE.parent / "brain" / "worlds" / f"127.0.0.1-{port}" / "scheduler.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if body not in (told.get("reserved") or ()):
        return None
    whose = (told.get("for") or {}).get(body)
    if whose is None:
        print(f"{body} is reserved, and it is not said for whom: is that you?", file=sys.stderr)
    return f"NOT STARTED: {body} is reserved for {whose}. Take another; --team {whose} if that is you" if whose and whose != team else None


async def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, required=True, help="the control port of the server that is meant")
    p.add_argument("--job")
    p.add_argument("--team")
    p.add_argument("--minutes", type=float)
    p.add_argument("--wait", type=float)
    p.add_argument("do")
    p.add_argument("rest", nargs="*")
    a = p.parse_args()
    token, rest = os.environ.get("GTNH_TOKEN", ""), a.rest
    if a.do == "serve":
        (HERE / "runs").mkdir(exist_ok=True)
        return await Runner(a.port, token, log=HERE / "runs" / f"{a.port}.jsonl").serve()
    if a.do == "start" and rest and (why := kept(a.port, rest[0], a.team)):
        sys.exit(why)
    line = await Line.open(a.port + (1000 if a.do == "order" else 2000), token)

    async def ask(order, **args):
        print(json.dumps(r := await line.order(order, **{k: v for k, v in args.items() if v is not None}), indent=1, ensure_ascii=False))
        return r

    if a.do == "order":
        await ask(rest[0], **json.loads(rest[1] if len(rest) > 1 else "{}"))
    elif a.do == "start":
        r = await ask("start", body=rest[0], routine=rest[1] if len(rest) > 1 else None, args=json.loads(rest[2]) if len(rest) > 2 else None, job=a.job, minutes=a.minutes)
        if a.wait and r["ok"]:
            await ask("wait", run=r["run"], seconds=a.wait)
    elif a.do in ("wait", "stop"):
        await ask(a.do, run=rest[0], **({"seconds": float(rest[1]) if len(rest) > 1 else 50} if a.do == "wait" else {}))
    else:
        await ask(a.do)


if __name__ == "__main__":
    try:
        lasting(main())
    except KeyboardInterrupt:
        pass
    except (Broken, ConnectionError) as e:
        sys.exit(f"nobody there: {e}")
