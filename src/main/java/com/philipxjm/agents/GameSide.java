package com.philipxjm.agents;

/** What the mod does in a player's own game: on a dedicated server, nothing. */
public class GameSide {

    public void init() {}

    /** The board, or the agents' tasks, as the server sent it (called on a network thread). */
    public void heard(String json) {}
}
