#!/bin/sh
# Vision and the searches for blocks, this version against an older one, in made-up worlds without the game: what is known
# after each walk must be the same cell by cell. ./sight_same.sh [the older commit] [worlds] (JAVA_HOME: a JDK)
# It shows nothing of how fast either is in the game, nor of blocks that other mods bring.
old=${1:-31d787f} n=${2:-6}
cd "$(dirname "$0")/.." && out=$(mktemp -d) && at=src/main/java/com/philipxjm/agents && trap 'rm -rf "$out"' EXIT || exit 1
mkdir -p "$out/src/old/sight" "$out/src/new/sight" && cp $at/Scan.java "$out/src/new/" && cp $at/sight/Sight.java "$out/src/new/sight/" \
    && git show "$old:$at/Scan.java" > "$out/src/old/Scan.java" && git show "$old:$at/sight/Sight.java" > "$out/src/old/sight/Sight.java" || exit 1
for v in old new; do
    "${JAVA_HOME:+$JAVA_HOME/bin/}javac" -nowarn -d "$out/$v" $(find tests/sight_stubs -name '*.java') "$out/src/$v/Scan.java" "$out/src/$v/sight/Sight.java" tests/SightTest.java || exit 1
done
run() { v=$1; shift; "${JAVA_HOME:+$JAVA_HOME/bin/}java" -cp "$out/$v" com.philipxjm.agents.SightTest "$@"; }
world() {
    mkdir -p "$out/w/old$1" "$out/w/new$1"
    run old $1 "$out/old$1.txt" "$out/w/old$1" 2> /dev/null & o=$!
    run new $1 "$out/new$1.txt" "$out/w/new$1" 2>&1 | grep '^seed'
    wait $o && [ -s "$out/old$1.txt" ] && cmp -s "$out/old$1.txt" "$out/new$1.txt" && echo "world $1: the same" && return 0
    echo "world $1: NOT the same"; diff "$out/old$1.txt" "$out/new$1.txt" | head -6; return 1
}
# (Two worlds at a time, each with both versions.)
bad=0 i=1
while [ $i -le "$n" ]; do
    world $i & one=$!
    [ $i -lt "$n" ] && { world $((i + 1)) || bad=1; }
    wait $one || bad=1
    i=$((i + 2))
done
for v in old new old new; do printf '%s: ' $v; run $v time; done
exit $bad
