package com.philipxjm.agents;

import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import net.minecraft.block.Block;
import net.minecraft.block.BlockBush;
import net.minecraft.world.World;
import net.minecraft.world.chunk.Chunk;

/** The loaded chunks a search has come to, and which blocks are the same whatever stands about them: so that the world itself is asked for little ({@link Together#world}). */
final class Land {

    private final World world;
    private final Map<Long, Chunk> chunks = new HashMap<>();

    Land(World world) {
        this.world = world;
    }

    /** Another tick: chunks may have come and gone. */
    void anew() {
        chunks.clear();
    }

    /** The chunk of a column; null if it is not loaded. */
    Chunk at(int x, int z) {
        final int cx = x >> 4, cz = z >> 4;
        long k = (long) cx << 32 | cz & 0xFFFFFFFFL;
        Chunk c = chunks.get(k);
        if (c == null && !chunks.containsKey(k)) chunks.put(
            k,
            c = Together.world(
                () -> world.getChunkProvider()
                    .chunkExists(cx, cz) ? world.getChunkFromChunkCoords(cx, cz) : null));
        return c;
    }

    private static final int OTHER = 0, CUBE = 1, NOTHING = 2;
    private static final Map<Block, Integer> SHAPES = new ConcurrentHashMap<>();

    /** Whether a block is a whole cube to a body, always. */
    static boolean cube(Block b) {
        return shape(b) == CUBE;
    }

    /** Whether a block is a plant that is nothing to a body, always. */
    static boolean nothing(Block b) {
        return shape(b) == NOTHING;
    }

    private static int shape(Block b) {
        Integer s = SHAPES.get(b);
        if (s == null) SHAPES.put(b, s = reckon(b));
        return s;
    }

    private static int reckon(Block b) {
        if (b instanceof BlockBush) return own(b.getClass(), BlockBush.class) || b.getMaterial()
            .blocksMovement() ? OTHER : NOTHING;
        if (!b.getMaterial()
            .blocksMovement() || own(b.getClass(), Block.class)) return OTHER;
        return b.getBlockBoundsMinX() == 0D && b.getBlockBoundsMinY() == 0D && b.getBlockBoundsMinZ() == 0D && b.getBlockBoundsMaxX() == 1D && b.getBlockBoundsMaxY() == 1D && b.getBlockBoundsMaxZ() == 1D ? CUBE : OTHER;
    }

    /** Whether a class (up to the one given) says for itself what a body meets in it. */
    private static boolean own(Class<?> c, Class<?> upTo) {
        try {
            for (; c != null && c != upTo; c = c.getSuperclass()) for (java.lang.reflect.Method m : c.getDeclaredMethods()) switch (m.getName()) {
                case "addCollisionBoxesToList":
                case "func_149743_a":
                case "getCollisionBoundingBoxFromPool":
                case "func_149668_a":
                case "setBlockBoundsBasedOnState":
                case "func_149719_a":
                case "isLadder":
                    return true;
                default:
            }
            return false;
        } catch (Throwable e) {
            return true; // (A class that names what a server has not: asked each time.)
        }
    }
}
