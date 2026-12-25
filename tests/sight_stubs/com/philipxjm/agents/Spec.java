package com.philipxjm.agents;

import net.minecraft.block.Block;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;

/** "name" or "name@meta", with | between; "~" before it: not by name alone. What has a tile entity is by its place, too. */
final class Spec {

    private final String words;

    Spec(String words) {
        this.words = words;
    }

    boolean byName() {
        return !words.startsWith("~");
    }

    boolean matches(World w, int x, int y, int z, Block b, int meta) {
        return matches(b, meta) && (byName() || !b.hasTileEntity(meta) || (x + y + z) % 3 == 0);
    }

    boolean matches(Block b, int meta) {
        for (String o : (byName() ? words : words.substring(1)).split("\\|")) if (o.equals(b.name) || o.equals(b.name + "@" + meta)) return true;
        return false;
    }

    static ItemStack stack(World w, int x, int y, int z, Block b) {
        return null;
    }

    static ItemStack stack(Block b, int meta) {
        return null;
    }

    static String label(ItemStack st) {
        return "";
    }
}
