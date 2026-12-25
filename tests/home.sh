#!/bin/sh
# The agents' homes by geometry alone: ./home.sh [a world's gtnhagents-placed.txt] (JAVA_HOME: a JDK)
cd "$(dirname "$0")/.." && out=$(mktemp -d) && "$JAVA_HOME/bin/javac" -d "$out" src/main/java/com/philipxjm/agents/Home.java tests/HomeTest.java \
    && "$JAVA_HOME/bin/java" -cp "$out" com.philipxjm.agents.HomeTest "$@"
