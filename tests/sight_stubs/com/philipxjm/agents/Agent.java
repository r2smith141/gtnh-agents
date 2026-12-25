package com.philipxjm.agents;

import java.util.LinkedHashMap;
import java.util.Map;

final class Agent {

    static double r(double v) {
        return v;
    }

    static String blockName(net.minecraft.block.Block b) {
        return b.name;
    }

    static Map<String, Object> yes() {
        return new LinkedHashMap<>();
    }
}
