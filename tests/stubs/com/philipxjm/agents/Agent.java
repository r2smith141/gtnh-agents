package com.philipxjm.agents;

final class Agent {

    static java.util.Map<String, Object> yes() {
        return new java.util.LinkedHashMap<>();
    }

    static String blockName(net.minecraft.block.Block b) {
        return "";
    }

    static String stack(net.minecraft.item.ItemStack st) {
        return st.stackSize + " " + Spec.key(st);
    }
}
