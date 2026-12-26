package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import net.minecraft.block.Block;
import net.minecraft.block.BlockCactus;
import net.minecraft.block.BlockDoor;
import net.minecraft.block.BlockFarmland;
import net.minecraft.block.BlockFenceGate;
import net.minecraft.block.material.Material;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.Blocks;
import net.minecraft.util.AxisAlignedBB;
import net.minecraft.world.World;

/**
 * The world as a body meets it: for each block the boxes the game's own collision code would stop a player on, and
 * what else matters to someone walking (water, a ladder, a door, something that burns). Nothing here knows block
 * names beyond that; a slab, a fence, a chest and a mod's machine are all whatever boxes they say they are. Read once
 * and kept, so a view is good for one search and then thrown away.
 */
final class Terrain {

    /** A player's box: 0.6 wide, 1.8 high. */
    static final double HALF = 0.3D, HEIGHT = 1.8D, EYE = 1.62D;
    private static final double EPS = 1e-4D;

    /** (UNLOADED: not in a chunk that is loaded, or never seen.) */
    static final int EMPTY = 1, WATER = 2, HAZARD = 4, LADDER = 8, DOOR = 16, UNLOADED = 32, SLOW = 64, TENDER = 128;

    /** Blocks no agent walks into or stands on, beyond the plain ones (lava, fire, cactus, web): from the config. */
    static final Set<Block> AVOID = new HashSet<>();

    private static final java.util.Map<Block, Boolean> HURTS = new java.util.IdentityHashMap<>();

    /**
     * What later versions of the game brought that hurts or holds a body walking into or onto it, and mods bring back
     * to this one: a sweet berry bush (it slows and pricks, and the healing of the pricks eats a body hungry), a
     * magma block.
     */
    private static boolean hurts(Block b) {
        Boolean known = HURTS.get(b);
        if (known == null) {
            String name = String.valueOf(Block.blockRegistry.getNameForObject(b))
                .toLowerCase(java.util.Locale.ROOT);
            known = name.endsWith("berry_bush") || name.endsWith(":magma") || name.endsWith("magma_block");
            HURTS.put(b, known);
        }
        return known;
    }

    private static Block quick;
    private static boolean sought;

    /**
     * Quicksand (Biomes O' Plenty's: the other sort of its mud). It looks like ground and holds nobody up: a body goes
     * into it as into a cobweb, sinks, cannot jump, and smothers once its eyes are under.
     */
    static boolean quicksand(Block b, int meta) {
        if (!sought) {
            sought = true;
            Object o = Block.blockRegistry.getObject("BiomesOPlenty:mud");
            quick = o == Blocks.air ? null : (Block) o;
        }
        return b == quick && b != null && meta == 1;
    }

    /** The cell of quicksand a body is in, the highest first; null with none. */
    static int[] caught(EntityPlayerMP p) {
        AxisAlignedBB b = p.boundingBox;
        for (int y = floor(b.maxY - 1e-3D); y >= floor(b.minY + 1e-3D); y--) for (int x = floor(b.minX + 1e-3D); x <= floor(b.maxX - 1e-3D); x++) for (int z = floor(b.minZ + 1e-3D); z <= floor(b.maxZ - 1e-3D); z++)
            if (p.worldObj.blockExists(x, y, z) && quicksand(p.worldObj.getBlock(x, y, z), p.worldObj.getBlockMetadata(x, y, z))) return new int[] { x, y, z };
        return null;
    }

    static final class Cell {

        int flags;
        /** The collision boxes, six numbers each, in world coordinates. */
        double[] boxes;
        /** The top of the highest box under a body standing at the middle of the column; NaN with none there. */
        double top = Double.NaN;
        Block block;

        boolean is(int flag) {
            return (flags & flag) != 0;
        }
    }

    final World world;
    private final EntityPlayerMP body;
    private final Map<Long, Cell> cells = new HashMap<>();
    private final List<AxisAlignedBB> scratch = new ArrayList<>();
    private static final Cell VOID = new Cell(), NOWHERE = new Cell();
    static {
        VOID.flags = EMPTY;
        VOID.block = Blocks.air;
        NOWHERE.flags = UNLOADED;
        NOWHERE.block = Blocks.air;
    }

    /** Set by {@link #free}: a door a hand can open stood in the box asked about (and was looked through). */
    boolean sawDoor;
    int doorX, doorY, doorZ;
    /** Set when anything asked about lay in a chunk that is not loaded. */
    boolean sawUnloaded;
    /**
     * Whether a portal is a place to walk into. It is not, to one who only means to get by: a body that stands a few
     * seconds in one is in another world. To one who means to go through, or has just come out of one, it is.
     */
    private final boolean portals;

    Terrain(EntityPlayerMP body) {
        this(body, false);
    }

    Terrain(EntityPlayerMP body, boolean portals) {
        this.world = body.worldObj;
        this.body = body;
        this.portals = portals;
    }

    /**
     * Whether water bears a body: it is in it, or held up at its face. This pack has columns of bubbles over soul sand
     * (Et Futurum's), and one lifts a body till its feet are at the water's top, where the game says it is in no
     * water: it neither lands there nor sinks back.
     */
    static boolean afloat(EntityPlayerMP p) {
        if (p.isInWater()) return true;
        if (p.onGround) return false;
        int x = floor(p.posX), y = floor(p.boundingBox.minY - 0.3D), z = floor(p.posZ);
        return p.worldObj.blockExists(x, y, z) && p.worldObj.getBlock(x, y, z).getMaterial() == Material.water;
    }

    /** Whether any part of a body is in a portal. */
    static boolean inPortal(EntityPlayerMP p) {
        World w = p.worldObj;
        AxisAlignedBB b = p.boundingBox;
        for (int x = floor(b.minX + EPS); x <= floor(b.maxX - EPS); x++) for (int y = floor(b.minY + EPS); y <= floor(b.maxY - EPS); y++) for (int z = floor(b.minZ + EPS); z <= floor(b.maxZ - EPS); z++)
            if (w.blockExists(x, y, z) && w.getBlock(x, y, z).getMaterial() == Material.portal) return true;
        return false;
    }

    static long key(int x, int y, int z) {
        return ((long) (x & 0x3FFFFFF) << 38) | ((long) (z & 0x3FFFFFF) << 12) | (y & 0xFFFL);
    }

    Cell cell(int x, int y, int z) {
        if (y < 0 || y > 255) return VOID;
        long k = key(x, y, z);
        Cell c = cells.get(k);
        if (c == null) cells.put(k, c = read(x, y, z));
        if (c == NOWHERE) sawUnloaded = true;
        return c;
    }

    private Cell read(int x, int y, int z) {
        if (!world.blockExists(x, y, z)) return NOWHERE;
        // (What has not been seen is as what is not loaded: no place to go, and maybe one to look at from nearer by.)
        Block b = Sight.block(world, x, y, z);
        if (b == null) return NOWHERE;
        if (b == Blocks.air) return VOID;
        if (!Sight.fresh(world, x, y, z)) return remembered(b, Sight.meta(world, x, y, z), x, y, z);
        Cell c = new Cell();
        c.block = b;
        Material m = b.getMaterial();
        if (Mire.drags(world, b)) c.flags |= HAZARD; // (crude oil: water to the game, and nobody swims in it)
        else if (m == Material.water) c.flags |= WATER;
        else if (m.isLiquid()) c.flags |= HAZARD; // lava, and whatever else a mod pours
        if (m == Material.fire || m == Material.web || b instanceof BlockCactus || AVOID.contains(b) || hurts(b) || quicksand(b, Sight.meta(world, x, y, z))) c.flags |= HAZARD;
        if (m == Material.portal && !portals) c.flags |= HAZARD;
        if (b == Blocks.soul_sand) c.flags |= SLOW;
        if (b instanceof BlockFarmland) c.flags |= TENDER;
        try {
            if (b.isLadder(world, x, y, z, body)) c.flags |= LADDER;
        } catch (RuntimeException e) {
            // A mod's block that cannot say: not a ladder.
        }
        scratch.clear();
        try {
            b.addCollisionBoxesToList(world, x, y, z, AxisAlignedBB.getBoundingBox(x, y, z, x + 1, y + 1, z + 1), scratch, body);
        } catch (RuntimeException e) {
            // A block that cannot say what it is to walk into is a wall.
            scratch.clear();
            scratch.add(AxisAlignedBB.getBoundingBox(x, y, z, x + 1, y + 1, z + 1));
        }
        if ((b instanceof BlockDoor && m != Material.iron) || b instanceof BlockFenceGate) {
            // A hand opens it: nothing to a search, a thing to do for whoever walks the path.
            c.flags |= DOOR | EMPTY;
            return c;
        }
        if (scratch.isEmpty()) {
            c.flags |= EMPTY;
            return c;
        }
        c.boxes = new double[scratch.size() * 6];
        int i = 0;
        for (AxisAlignedBB box : scratch) {
            c.boxes[i++] = box.minX;
            c.boxes[i++] = box.minY;
            c.boxes[i++] = box.minZ;
            c.boxes[i++] = box.maxX;
            c.boxes[i++] = box.maxY;
            c.boxes[i++] = box.maxZ;
            boolean under = box.maxX > x + 0.5D - HALF + EPS && box.minX < x + 0.5D + HALF - EPS && box.maxZ > z + 0.5D - HALF + EPS && box.minZ < z + 0.5D + HALF - EPS;
            if (under && !(c.top >= box.maxY)) c.top = box.maxY;
        }
        return c;
    }

    /** What was seen in a place that holds something else by now: as much of it as is known without asking the world. */
    private Cell remembered(Block b, int meta, int x, int y, int z) {
        Cell c = new Cell();
        c.block = b;
        Material m = b.getMaterial();
        if (Mire.drags(world, b)) c.flags |= HAZARD | EMPTY;
        else if (m == Material.water) c.flags |= WATER | EMPTY;
        else if (m.isLiquid() || m == Material.fire || m == Material.web || m == Material.portal || quicksand(b, meta)) c.flags |= HAZARD | EMPTY;
        else if (!m.blocksMovement()) c.flags |= EMPTY;
        else {
            c.boxes = new double[] { x, y, z, x + 1, y + 1, z + 1 };
            c.top = y + 1;
        }
        return c;
    }

    /**
     * Whether a box is free of everything a body collides with. Doors a hand opens count as open (and are noted);
     * anything in an unloaded chunk counts as solid.
     */
    boolean free(double x0, double y0, double z0, double x1, double y1, double z1) {
        int ax = floor(x0 + EPS), bx = floor(x1 - EPS), az = floor(z0 + EPS), bz = floor(z1 - EPS);
        // (One lower: a fence's box stands half a block into the cell above it.)
        int ay = floor(y0 + EPS) - 1, by = floor(y1 - EPS);
        for (int x = ax; x <= bx; x++) for (int z = az; z <= bz; z++) for (int y = ay; y <= by; y++) {
            Cell c = cell(x, y, z);
            if (c.is(UNLOADED)) {
                if (y == ay) continue; // (under the box itself: nothing of it is known to stand up into it)
                return false;
            }
            if (c.is(DOOR)) {
                if (y > ay || c.block instanceof BlockFenceGate) {
                    sawDoor = true;
                    doorX = x;
                    doorY = y;
                    doorZ = z;
                }
                continue;
            }
            double[] b = c.boxes;
            if (b == null) continue;
            for (int i = 0; i < b.length; i += 6)
                if (b[i + 3] > x0 + EPS && b[i] < x1 - EPS && b[i + 4] > y0 + EPS && b[i + 1] < y1 - EPS && b[i + 5] > z0 + EPS && b[i + 2] < z1 - EPS) return false;
        }
        return true;
    }

    /** Whether a body with its feet at the given height at the middle of a column is free. */
    boolean bodyFree(int x, double feet, int z) {
        return free(x + 0.5D - HALF, feet, z + 0.5D - HALF, x + 0.5D + HALF, feet + HEIGHT, z + 0.5D + HALF);
    }

    /** Whether any cell a box touches has the flag. */
    boolean any(int flag, double x0, double y0, double z0, double x1, double y1, double z1) {
        int ax = floor(x0 + EPS), bx = floor(x1 - EPS), az = floor(z0 + EPS), bz = floor(z1 - EPS), ay = floor(y0 + EPS), by = floor(y1 - EPS);
        for (int x = ax; x <= bx; x++) for (int z = az; z <= bz; z++) for (int y = ay; y <= by; y++) if (cell(x, y, z).is(flag)) return true;
        return false;
    }

    /**
     * The height a body's feet are at when it stands at the middle of a column with its feet in the given layer: the
     * top of what is under it there (the block below, or a low thing in the layer itself: a slab, a carpet). NaN where
     * there is nothing to stand on, no room for the body, the head would be under water, or it would hurt.
     */
    double stand(int x, int y, int z) {
        Cell c = cell(x, y, z), below = cell(x, y - 1, z);
        // (What holds a body up in the layer itself, as mud it sinks into does, holds it whatever may be under that.)
        if (c.is(UNLOADED) || below.is(UNLOADED) && !(c.top >= y)) return Double.NaN;
        if (c.top >= y + 1 - EPS) return Double.NaN; // filled: a floor for the layer above
        double f = Double.NaN;
        Cell on = null;
        if (c.top >= y) {
            f = c.top;
            on = c;
        }
        if (below.top >= y - EPS && !(f >= below.top)) {
            f = Math.max(below.top, y);
            on = below;
        }
        if (on == null || on.is(HAZARD)) return Double.NaN;
        if (!bodyFree(x, f, z)) return Double.NaN;
        if (any(HAZARD, x + 0.5D - HALF, f, z + 0.5D - HALF, x + 0.5D + HALF, f + HEIGHT, z + 0.5D + HALF)) return Double.NaN;
        if (cell(x, floor(f + EYE), z).is(WATER)) return Double.NaN;
        return f;
    }

    private static final int[] WX = { 1, -1, 0, 0 }, WZ = { 0, 0, 1, -1 };

    /**
     * The side (0 to 3: +x, -x, +z, -z) on which a body at the middle of a column has something to walk into, as a
     * ladder's climber must; -1 with nothing on any side.
     */
    int wall(int x, double feet, int z) {
        for (int d = 0; d < 4; d++) {
            double cx = x + 0.5D + WX[d] * 0.3D, cz = z + 0.5D + WZ[d] * 0.3D;
            boolean door = sawDoor;
            boolean open = free(cx - HALF, feet + 0.1D, cz - HALF, cx + HALF, feet + HEIGHT - 0.1D, cz + HALF);
            sawDoor = door;
            if (!open) return d;
        }
        return -1;
    }

    static int wallX(int side) {
        return WX[side];
    }

    static int wallZ(int side) {
        return WZ[side];
    }

    /** What the body stands on at a place {@link #stand} gave: for what walking there costs. */
    Cell under(int x, double feet, int z) {
        Cell c = cell(x, floor(feet + EPS), z);
        return c.top >= feet - EPS && c.top <= feet + EPS ? c : cell(x, floor(feet - EPS * 2), z);
    }

    static int floor(double v) {
        int i = (int) v;
        return v < i ? i - 1 : i;
    }
}
