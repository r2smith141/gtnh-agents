package com.philipxjm.agents;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import net.minecraft.block.Block;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.world.World;

import com.philipxjm.agents.sight.Sight;

/**
 * What is told of a block besides its name and its meta: its number in a hand, how hard it is, what it keeps. Only the
 * world knows, and it may be asked only while the block is as it was seen ({@link Sight#fresh}). Were the answer another
 * one afterwards, it would tell that the block has changed, which nobody has seen. So what a kind of block was once found
 * to be is told of all of that kind, whether they still stand or not.
 *
 * What is left: a kind of which no block was asked about since the server's start while it stood as seen; and a block
 * whose number is in its tile entity (a GregTech machine), of which {@link Sight} keeps only the block and the meta.
 */
final class Looks {

    private Looks() {}

    /** The number of a kind whose blocks have not all the same one (the upper half of a tall flower). */
    private static final int VARIES = Integer.MIN_VALUE;
    private static final Map<Long, Integer> NUMBERS = new ConcurrentHashMap<>();
    private static final Map<Long, Float> HARD = new ConcurrentHashMap<>();
    private static final Map<Long, String> TILES = new ConcurrentHashMap<>();

    private static long kind(Block b, int meta) {
        return (long) Block.getIdFromBlock(b) << 32 | meta & 0xFFFFFFFFL;
    }

    /** A block that was seen with this meta, as the item it would be in a hand; null for what is no item. */
    static ItemStack stack(World w, int x, int y, int z, Block b, int meta) {
        boolean fresh = Sight.fresh(w, x, y, z);
        if (b.hasTileEntity(meta)) return fresh ? Spec.stack(w, x, y, z, b) : Spec.stack(b, meta);
        Integer known = NUMBERS.get(kind(b, meta));
        if (fresh) {
            ItemStack st = Spec.stack(w, x, y, z, b);
            if (st == null) return null;
            if (known == null) NUMBERS.put(kind(b, meta), st.getItemDamage());
            else if (known != VARIES && known != st.getItemDamage()) NUMBERS.put(kind(b, meta), VARIES);
            return st;
        }
        ItemStack st = Spec.stack(b, meta);
        if (st != null && known != null && known != VARIES) st.setItemDamage(known);
        return st;
    }

    /** How hard a block is that was seen with this meta; null if that is not known of its kind. */
    static Float hardness(World w, int x, int y, int z, Block b, int meta) {
        if (!Sight.fresh(w, x, y, z)) return HARD.get(kind(b, meta));
        float h = b.getBlockHardness(w, x, y, z);
        HARD.put(kind(b, meta), h);
        return h;
    }

    /** What keeps the things in a block that was seen with this meta; null for a plain block. */
    static String tile(World w, int x, int y, int z, Block b, int meta) {
        if (!Sight.fresh(w, x, y, z)) return TILES.get(kind(b, meta));
        TileEntity te = w.getTileEntity(x, y, z);
        if (te == null) return null;
        TILES.put(kind(b, meta), te.getClass().getName());
        return te.getClass().getName();
    }
}
