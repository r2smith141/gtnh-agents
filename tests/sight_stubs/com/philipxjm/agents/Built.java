package com.philipxjm.agents;

import net.minecraft.world.World;

final class Built {

    static boolean kept(World w, int x, int y, int z) {
        return Math.floorMod(x * 7 + y + z * 3, 11) == 0;
    }

    static boolean owned(World w, int x, int y, int z) {
        return false;
    }
}
