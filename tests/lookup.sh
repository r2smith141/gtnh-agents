#!/bin/sh
# Looking recipes up against going through them all, on made-up ones: ./lookup.sh [crafting recipes, machine recipes, questions] (JAVA_HOME: a JDK)
cd "$(dirname "$0")/.." && out=$(mktemp -d) && src=src/main/java/com/philipxjm/agents \
    && "${JAVA_HOME:+$JAVA_HOME/bin/}javac" -nowarn -d "$out" $(find tests/stubs -name '*.java') $src/Recipes.java $src/Machines.java $src/Spec.java $src/Lookup.java $src/Pieces.java $src/AgentLog.java tests/LookupTest.java \
    && cd "$out" && "${JAVA_HOME:+$JAVA_HOME/bin/}java" -cp "$out" com.philipxjm.agents.LookupTest "${1:-10000}" "${2:-40000}" "${3:-40}"
