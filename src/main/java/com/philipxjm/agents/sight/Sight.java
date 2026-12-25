package com.philipxjm.agents.sight;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;

import net.minecraft.block.Block;
import net.minecraft.block.material.Material;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.Blocks;
import net.minecraft.util.AxisAlignedBB;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.util.Vec3;
import net.minecraft.world.World;
import net.minecraft.world.chunk.Chunk;
import net.minecraft.world.chunk.storage.ExtendedBlockStorage;

/**
 * THE REFEREE. What the agents have seen of the world, and the only thing they may know of it: lines are cast from each
 * agent's eyes, and the cells a line passes and the block it ends on are written down as they were then. Whatever finds
 * blocks, reckons a way or reports the ground reads this, not the world; what no line has come to is not known.
 *
 * What is seen by one is known to all of them (one map a dimension), and it is kept with the world.
 *
 * This package is not to be loosened to make a task pass, and no agent may edit it. If something fails for not having
 * been seen, that is a true result.
 *
 * What it does not do: it takes no account of the dark (a cave without a torch is seen as by day), and an agent is
 * held to look all round itself, not only where its head is turned.
 */
public final class Sight {

    /** How far an eye sees, in blocks. */
    public static int range = 96;
    /** How far a living thing is heard, through walls. */
    public static int hearing = 16;
    /** How long an agent looks about in a tick, in microseconds. */
    public static int micros = 700;

    /** How near a thing must be to be looked over cell by cell: a little more than an arm. */
    private static final int NEAR = 6;
    /** How many lines go round the whole sphere (a power of two): about one to a block's face at the range's end. */
    private static final int LINES = 1 << 17;
    /** What leaves and water take of a line before it is lost in them. */
    private static final int MURK = 24;
    private static final double GOLDEN = Math.PI * (3D - Math.sqrt(5D));

    private Sight() {}

    // ------------------------------------------------------------------------------------------------ the map

    private static final char UNSEEN = 0, AIR = 1;

    /** Sixteen cells cubed: what is known of each (a number of the palette), or, while all of it is air, only which. */
    private static final class Section {

        final long[] air = new long[64];
        volatile char[] kinds;
        /** The kinds (numbers over AIR) ever written here, some of them maybe gone since: what is not among them is not here. */
        private char[] had = {};

        /** Whether anything here may be of a kind that is not ruled out. */
        boolean any(boolean[] out) {
            for (char v : had) if (!out[v]) return true;
            return false;
        }

        void had(char v) {
            for (char h : had) if (h == v) return;
            char[] more = java.util.Arrays.copyOf(had, had.length + 1);
            more[had.length] = v;
            had = more;
        }

        char get(int i) {
            char[] k = kinds;
            if (k != null) return k[i];
            return (air[i >> 6] >>> (i & 63) & 1L) != 0L ? AIR : UNSEEN;
        }

        void put(int i, char v) {
            char[] k = kinds;
            if (k == null) {
                if (v == AIR) {
                    air[i >> 6] |= 1L << (i & 63);
                    return;
                }
                k = new char[4096];
                for (int j = 0; j < 4096; j++) if ((air[j >> 6] >>> (j & 63) & 1L) != 0L) k[j] = AIR;
                k[i] = v;
                had(v);
                kinds = k;
                return;
            }
            if (k[i] == v) return;
            if (v > AIR) had(v);
            k[i] = v;
        }
    }

    private static final class Last {

        final long key;
        final Section[] sections;

        Last(long key, Section[] sections) {
            this.key = key;
            this.sections = sections;
        }
    }

    /** What is known of one dimension. */
    private static final class Known {

        final Map<Long, Section[]> chunks = new ConcurrentHashMap<>();
        /** The chunk asked for last, with its key: one thing, for those who ask at the same time. */
        volatile Last last;

        Section[] chunk(int cx, int cz) {
            long k = (long) cx << 32 | cz & 0xFFFFFFFFL;
            Last l = last;
            if (l != null && l.key == k) return l.sections;
            Section[] s = chunks.get(k);
            if (s != null) last = new Last(k, s);
            return s;
        }

        char get(int x, int y, int z) {
            if (y < 0 || y > 255) return UNSEEN;
            Section[] c = chunk(x >> 4, z >> 4);
            Section s = c == null ? null : c[y >> 4];
            return s == null ? UNSEEN : s.get((y & 15) << 8 | (z & 15) << 4 | x & 15);
        }

        /** A chunk to write in, begun if nothing was known of it. */
        Section[] open(int cx, int cz) {
            Section[] c = chunk(cx, cz);
            if (c == null) chunks.put((long) cx << 32 | cz & 0xFFFFFFFFL, c = new Section[16]);
            return c;
        }

        void put(int x, int y, int z, char v) {
            Section[] c = open(x >> 4, z >> 4);
            Section s = c[y >> 4];
            if (s == null) c[y >> 4] = s = new Section();
            s.put((y & 15) << 8 | (z & 15) << 4 | x & 15, v);
        }
    }

    private static final Map<Integer, Known> SEEN = new ConcurrentHashMap<>();

    /** Each kind of block met (its id and its meta) by a number of its own, from 2 up. */
    private static final Map<Long, Character> NUMBERS = new HashMap<>();
    private static volatile Block[] blocks = new Block[1024];
    private static volatile int[] metas = new int[1024];
    /** What a line of sight meets in each ({@link #lets}); 0: not asked yet. */
    private static byte[] let = new byte[1024];
    private static int kinds = 2;

    private static char number(Block b, int meta) {
        if (b == Blocks.air) return AIR;
        long key = (long) Block.getIdFromBlock(b) << 32 | meta & 0xFFFFFFFFL;
        Character c = NUMBERS.get(key);
        if (c != null) return c;
        if (kinds >= 65535) return number(Blocks.stone, 0);
        if (kinds >= blocks.length) {
            int[] m = java.util.Arrays.copyOf(metas, metas.length * 2);
            blocks = java.util.Arrays.copyOf(blocks, blocks.length * 2);
            metas = m;
            let = java.util.Arrays.copyOf(let, let.length * 2);
        }
        blocks[kinds] = b;
        metas[kinds] = meta;
        NUMBERS.put(key, (char) kinds);
        return (char) kinds++;
    }

    private static Known of(World w) {
        Known k = SEEN.get(w.provider.dimensionId);
        if (k == null) SEEN.put(w.provider.dimensionId, k = new Known());
        return k;
    }

    // ------------------------------------------------------------------------------------------------ what is known

    /** Whether a cell has been seen. */
    public static boolean known(World w, int x, int y, int z) {
        return of(w).get(x, y, z) != UNSEEN;
    }

    /** The block a cell held when it was last seen; null if it never was. */
    public static Block block(World w, int x, int y, int z) {
        char c = of(w).get(x, y, z);
        return c == UNSEEN ? null : c == AIR ? Blocks.air : blocks[c];
    }

    /** Its meta when it was last seen (0 where it never was). */
    public static int meta(World w, int x, int y, int z) {
        char c = of(w).get(x, y, z);
        return c <= AIR ? 0 : metas[c];
    }

    /** Whether a cell was seen and still holds what was seen in it: only then may the world itself be asked of it. */
    public static boolean fresh(World w, int x, int y, int z) {
        char c = of(w).get(x, y, z);
        if (c == UNSEEN || !w.blockExists(x, y, z)) return false;
        Block b = w.getBlock(x, y, z);
        return c == AIR ? b == Blocks.air : b == blocks[c] && w.getBlockMetadata(x, y, z) == metas[c];
    }

    /** The same, of a cell in a chunk that is at hand. */
    public static boolean fresh(World w, Chunk in, int x, int y, int z) {
        char c = of(w).get(x, y, z);
        if (c == UNSEEN) return false;
        Block b = in.getBlock(x & 15, y, z & 15);
        return c == AIR ? b == Blocks.air : b == blocks[c] && in.getBlockMetadata(x & 15, y, z & 15) == metas[c];
    }

    /** The first cell seen to hold something, from a height down, in a column; -1 with none. */
    public static int down(World w, int x, int y, int z) {
        Section[] c = of(w).chunk(x >> 4, z >> 4);
        if (c == null) return -1;
        int col = (z & 15) << 4 | x & 15;
        for (y = Math.min(255, y); y >= 0; y--) {
            Section s = c[y >> 4];
            if (s == null || s.kinds == null) {
                y &= ~15; // nothing but air, or nothing, known of all of it
                continue;
            }
            if (s.get((y & 15) << 8 | col) > AIR) return y;
        }
        return -1;
    }

    /** Whether everything from a cell up to the end of sight (or of the world) was seen to be open. */
    public static boolean sky(World w, int x, int y, int z) {
        Known k = of(w);
        for (int yy = y; yy <= Math.min(255, y + 48); yy++) {
            char c = k.get(x, yy, z);
            if (c == UNSEEN) return false;
            if (c != AIR && blocks[c].getMaterial().blocksMovement()) return false;
        }
        return true;
    }

    public interface Visitor {

        /** 'kind': a number of its own for each block and meta, under {@link #kinds}. */
        void at(int x, int y, int z, Block b, int meta, int kind);
    }

    /** How many kinds of block have been met: over the number of each. */
    public static int kinds() {
        return kinds;
    }

    /** Everything seen in a chunk between two heights, but the air and the kinds that are ruled out (by their numbers; the visitor may rule out more as it goes). */
    public static void each(World w, int cx, int cz, int y0, int y1, boolean[] out, Visitor v) {
        Section[] c = of(w).chunk(cx, cz);
        if (c == null) return;
        for (int ly = Math.max(0, y0) >> 4; ly <= Math.min(255, y1) >> 4; ly++) {
            char[] k = c[ly] == null ? null : c[ly].kinds;
            if (k == null || !c[ly].any(out)) continue;
            for (int i = 0; i < 4096; i++) {
                char n = k[i];
                if (n <= AIR || out[n]) continue;
                int y = ly << 4 | i >> 8;
                if (y >= y0 && y <= y1) v.at(cx << 4 | i & 15, y, cz << 4 | i >> 4 & 15, blocks[n], metas[n], n);
            }
        }
    }

    // ------------------------------------------------------------------------------------------------ the eyes

    private static final class Eye {

        double x, y, z;
        int next, still, ticks;
        /** The cell the eye was in at the last look at what is near, and for how many ticks since. */
        int cx, cy, cz, since;
        double turn, tilt;
    }

    private static final Map<UUID, Eye> EYES = new HashMap<>();
    /** How many lines all the agents have cast far out: how much looking the time given to it comes to. */
    private static long lines;

    public static long lines() {
        return lines;
    }

    private static final java.util.Random DICE = new java.util.Random();

    /** An agent looks about: called for each one alive, each tick. */
    public static void look(EntityPlayerMP p) {
        look(p, micros * 1000L);
    }

    /** The first look round of one who has just come: longer than a tick's. */
    public static void arrive(EntityPlayerMP p) {
        look(p, 15_000_000L);
    }

    private static void look(EntityPlayerMP p, long nanos) {
        Eye e = EYES.get(p.getUniqueID());
        if (e == null) EYES.put(p.getUniqueID(), e = new Eye());
        double x = p.posX, y = p.posY + p.getEyeHeight(), z = p.posZ;
        boolean moved = Math.abs(x - e.x) + Math.abs(y - e.y) + Math.abs(z - e.z) > 0.3D;
        if (moved) {
            e.x = x;
            e.y = y;
            e.z = z;
            e.still = 0;
        }
        // (What is near, on the move: at once in each new cell, and in the same one after some ticks more. One who falls
        // is in another with every tick.)
        e.since++;
        int cx = floor(x), cy = floor(y), cz = floor(z);
        Look at = new Look(p.worldObj, cx, cy, cz);
        if (moved ? cx != e.cx || cy != e.cy || cz != e.cz || e.since >= 5 : e.ticks++ % 10 == 0) {
            near(p, at);
            e.cx = cx;
            e.cy = cy;
            e.cz = cz;
            e.since = 0;
        }
        // (One who has stood long in a place has seen what there is from it: only what changes is new.)
        if (e.still >= 2 * LINES) nanos /= 8;
        long end = System.nanoTime() + nanos;
        for (int i = 0; i < LINES; i++) {
            if ((i & 15) == 15 && System.nanoTime() > end) break;
            if (e.next == 0) {
                e.turn = DICE.nextDouble() * 2D * Math.PI;
                e.tilt = DICE.nextDouble();
            }
            // (The lines of a round in an order that spreads them, so that a part of one is a look at everything.)
            int j = e.next * 0x9E3779B1 & LINES - 1;
            e.next = e.next + 1 & LINES - 1;
            e.still = Math.min(e.still + 1, 2 * LINES);
            lines++;
            double up = 1D - 2D * (j + e.tilt) / LINES, flat = Math.sqrt(Math.max(0D, 1D - up * up)), turn = j * GOLDEN + e.turn;
            cast(at, x, y, z, Math.cos(turn) * flat, up, Math.sin(turn) * flat, range, null);
        }
    }

    /** What is about the body, cell by cell: what touches it is felt, and the rest within an arm's length looked at. */
    public static void near(EntityPlayerMP p) {
        near(p, new Look(p.worldObj, floor(p.posX), floor(p.posY + p.getEyeHeight()), floor(p.posZ)));
    }

    private static void near(EntityPlayerMP p, Look at) {
        World w = p.worldObj;
        AxisAlignedBB b = p.boundingBox;
        for (int x = floor(b.minX - 0.05D); x <= floor(b.maxX + 0.05D); x++) for (int z = floor(b.minZ - 0.05D); z <= floor(b.maxZ + 0.05D); z++)
            for (int y = floor(b.minY - 0.05D); y <= floor(b.maxY + 0.05D); y++) feel(w, x, y, z);
        double ex = p.posX, ey = p.posY + p.getEyeHeight(), ez = p.posZ;
        int cx = floor(ex), cy = floor(ey), cz = floor(ez);
        for (int x = cx - NEAR; x <= cx + NEAR; x++) for (int y = cy - NEAR; y <= cy + NEAR; y++) for (int z = cz - NEAR; z <= cz + NEAR; z++) {
            double dx = x + 0.5D - ex, dy = y + 0.5D - ey, dz = z + 0.5D - ez;
            if (dx * dx + dy * dy + dz * dz > NEAR * NEAR) continue;
            // The middle of each side of it that is turned to the eye.
            if (x != cx) to(at, ex, ey, ez, dx > 0D ? x + 0.01D : x + 0.99D, y + 0.5D, z + 0.5D);
            if (y != cy) to(at, ex, ey, ez, x + 0.5D, dy > 0D ? y + 0.01D : y + 0.99D, z + 0.5D);
            if (z != cz) to(at, ex, ey, ez, x + 0.5D, y + 0.5D, dz > 0D ? z + 0.01D : z + 0.99D);
        }
        // Straight up, for whether there is a sky.
        cast(at, ex, ey, ez, 0D, 1D, 0D, range, null);
    }

    /** A look at the top of a block, from where the body is: whoever sets a foot there looks first. */
    public static void glance(EntityPlayerMP p, int x, int y, int z) {
        double ex = p.posX, ey = p.posY + p.getEyeHeight(), ez = p.posZ;
        Look at = new Look(p.worldObj, floor(ex), floor(ey), floor(ez));
        to(at, ex, ey, ez, x + 0.5D, y + 0.99D, z + 0.5D);
        // (And its far side, over the edge the body stands at.)
        to(at, ex, ey, ez, x + (x + 0.5D > ex ? 0.9D : 0.1D), y + 0.99D, z + (z + 0.5D > ez ? 0.9D : 0.1D));
    }

    private static void feel(World w, int x, int y, int z) {
        if (y < 0 || y > 255 || !w.blockExists(x, y, z)) return;
        of(w).put(x, y, z, number(w.getBlock(x, y, z), w.getBlockMetadata(x, y, z)));
    }

    private static void to(Look at, double ex, double ey, double ez, double x, double y, double z) {
        double dx = x - ex, dy = y - ey, dz = z - ez, d = Math.sqrt(dx * dx + dy * dy + dz * dz);
        if (d > 1e-6D) cast(at, ex, ey, ez, dx / d, dy / d, dz / d, d, null);
    }

    /** Whether a block is in an agent's sight as it stands now. */
    public static boolean inView(EntityPlayerMP p, int x, int y, int z) {
        double ex = p.posX, ey = p.posY + p.getEyeHeight(), ez = p.posZ;
        int[] want = { x, y, z };
        Look from = new Look(p.worldObj, floor(ex), floor(ey), floor(ez));
        double[] at = { 0.5D, 0.05D, 0.95D };
        for (double fx : at) for (double fy : at) for (double fz : at) {
            double dx = x + fx - ex, dy = y + fy - ey, dz = z + fz - ez, d = Math.sqrt(dx * dx + dy * dy + dz * dz);
            if (d > range) continue;
            if (d < 1e-6D || cast(from, ex, ey, ez, dx / d, dy / d, dz / d, d, want)) return true;
        }
        return false;
    }

    // ------------------------------------------------------------------------------------------------ a line

    private static final byte CLEAR = 1, STOP = 2, SHAPE = 3, LEAVES = 4, WATER = 5;
    private static final Map<Block, Byte> LETS = new IdentityHashMap<>();

    /** What a line of sight meets in a block. */
    private static byte lets(Block b) {
        Byte got = LETS.get(b);
        if (got != null) return got;
        Material m = b.getMaterial();
        byte v;
        if (m == Material.air) v = CLEAR;
        // (By what it is made of before what it says of itself: on a server, leaves say no one sees through them.)
        else if (m == Material.leaves) v = LEAVES;
        else if (m == Material.water) v = WATER;
        else if (m == Material.lava) v = STOP;
        else if (m == Material.glass || m == Material.ice || m == Material.plants || m == Material.vine || m == Material.web || m == Material.fire || m == Material.portal) v = CLEAR;
        else if (m.isLiquid() || b.isOpaqueCube()) v = STOP;
        else v = SHAPE; // a slab, a fence, a machine: as far as its shape is in the way
        LETS.put(b, v);
        return v;
    }

    /** A chunk as it is while an agent looks: the world's part of it, and what is known of it (null till something is). */
    private static final class Column {

        final ExtendedBlockStorage[] world;
        Section[] known;

        Column(ExtendedBlockStorage[] world) {
            this.world = world;
        }
    }

    /**
     * One agent's look in one tick, thrown away after it: the world stands still meanwhile, so what a line has met with
     * and written down need not be asked or written again for the next. It holds nothing that a line did not come to.
     */
    private static final class Look {

        private static final Column NONE = new Column(null);

        final World w;
        final Known seen;
        /** The chunks come to, about the eye's own; NONE: not loaded. */
        private final Column[] columns;
        private final int side, west, north;
        /** The cells about the eye (sixteen cubed, from this corner) that a line has come to, each by what it is to a line; 0: none has yet. */
        final byte[] met = new byte[4096];
        final int x0, y0, z0;

        Look(World w, int x, int y, int z) {
            this.w = w;
            seen = of(w);
            int far = (range >> 4) + 2;
            side = 2 * far + 1;
            west = (x >> 4) - far;
            north = (z >> 4) - far;
            columns = new Column[side * side];
            x0 = x - NEAR - 1;
            y0 = y - NEAR - 1;
            z0 = z - NEAR - 1;
        }

        /** A chunk by its place; null if it is not loaded. */
        Column column(int cx, int cz) {
            int i = cx - west, j = cz - north;
            boolean kept = i >= 0 && i < side && j >= 0 && j < side;
            Column c = kept ? columns[j * side + i] : null;
            if (c == null) {
                Chunk in = w.getChunkProvider()
                    .chunkExists(cx, cz) ? w.getChunkFromChunkCoords(cx, cz) : null;
                c = in == null ? NONE : new Column(in.getBlockStorageArray());
                if (kept) columns[j * side + i] = c;
            }
            return c == NONE ? null : c;
        }

        /** Write down what stands in a cell; what it is to a line. */
        byte see(Column c, int x, int y, int z, ExtendedBlockStorage s, Block b) {
            Section[] all = c.known;
            if (all == null) all = c.known = seen.open(x >> 4, z >> 4);
            Section k = all[y >> 4];
            if (k == null) all[y >> 4] = k = new Section();
            int i = (y & 15) << 8 | (z & 15) << 4 | x & 15;
            if (b == Blocks.air) {
                k.put(i, AIR);
                return CLEAR;
            }
            int meta = s.getExtBlockMetadata(x & 15, y & 15, z & 15);
            char n = k.get(i);
            // (Mostly it stands there as it was seen before.)
            if (n <= AIR || blocks[n] != b || metas[n] != meta) {
                n = number(b, meta);
                k.put(i, n);
                // (With no numbers left, one stands for many: each is asked for itself.)
                if (n <= AIR || blocks[n] != b) return lets(b);
            }
            byte v = let[n];
            return v != 0 ? v : (let[n] = lets(b));
        }
    }

    /**
     * One line from an eye: each cell it comes to is seen, till something stops it. With 'want', nothing is written
     * down: whether the line came to that cell.
     */
    private static boolean cast(Look at, double ex, double ey, double ez, double dx, double dy, double dz, double far, int[] want) {
        int x = floor(ex), y = floor(ey), z = floor(ez);
        int sx = dx > 0D ? 1 : -1, sy = dy > 0D ? 1 : -1, sz = dz > 0D ? 1 : -1;
        double tx = dx == 0D ? Double.MAX_VALUE : ((dx > 0D ? x + 1 : x) - ex) / dx, ty = dy == 0D ? Double.MAX_VALUE : ((dy > 0D ? y + 1 : y) - ey) / dy,
            tz = dz == 0D ? Double.MAX_VALUE : ((dz > 0D ? z + 1 : z) - ez) / dz;
        double ax = dx == 0D ? Double.MAX_VALUE : Math.abs(1D / dx), ay = dy == 0D ? Double.MAX_VALUE : Math.abs(1D / dy), az = dz == 0D ? Double.MAX_VALUE : Math.abs(1D / dz);
        Column c = null;
        int ccx = 0, ccz = 0, murk = MURK;
        while (y >= 0 && y <= 255) {
            // (What another line of this look has come to already is written down, and known for what it is.)
            int i = x - at.x0, j = y - at.y0, k = z - at.z0;
            i = want == null && ((i | j | k) & ~15) == 0 ? j << 8 | k << 4 | i : -1;
            byte lets = i < 0 ? 0 : at.met[i];
            if (lets == 0 || lets == SHAPE) {
                if (c == null || ccx != x >> 4 || ccz != z >> 4) {
                    ccx = x >> 4;
                    ccz = z >> 4;
                    c = at.column(ccx, ccz);
                    if (c == null) return false;
                }
                ExtendedBlockStorage s = c.world[y >> 4];
                Block b = s == null ? Blocks.air : s.getBlockByExtId(x & 15, y & 15, z & 15);
                if (lets == 0) {
                    if (want == null) lets = at.see(c, x, y, z, s, b);
                    else if (x == want[0] && y == want[1] && z == want[2]) return true;
                    else lets = b == Blocks.air ? CLEAR : lets(b);
                    if (i >= 0) at.met[i] = lets;
                }
                if (lets == SHAPE && struck(at.w, b, x, y, z, ex, ey, ez, dx, dy, dz, far)) return false;
            }
            if (lets == STOP) return false;
            if (lets == LEAVES && (murk -= 6) <= 0) return false;
            if (lets == WATER && (murk -= 1) <= 0) return false;
            double t;
            if (tx <= ty && tx <= tz) {
                t = tx;
                x += sx;
                tx += ax;
            } else if (ty <= tz) {
                t = ty;
                y += sy;
                ty += ay;
            } else {
                t = tz;
                z += sz;
                tz += az;
            }
            if (t > far) return false;
        }
        return false;
    }

    private static boolean struck(World w, Block b, int x, int y, int z, double ex, double ey, double ez, double dx, double dy, double dz, double far) {
        try {
            MovingObjectPosition hit = b.collisionRayTrace(w, x, y, z, Vec3.createVectorHelper(ex, ey, ez), Vec3.createVectorHelper(ex + dx * (far + 2D), ey + dy * (far + 2D), ez + dz * (far + 2D)));
            return hit != null;
        } catch (RuntimeException e) {
            return true; // what cannot say is not seen through
        }
    }

    private static int floor(double v) {
        int i = (int) v;
        return v < i ? i - 1 : i;
    }

    // ------------------------------------------------------------------------------------------------ kept with the world

    private static final int FORMAT = 1;
    private static File file;
    private static volatile boolean writing;

    /** What was seen before, read again: at the server's start. */
    public static void load(File world) throws IOException {
        SEEN.clear();
        EYES.clear();
        NUMBERS.clear();
        LETS.clear();
        blocks = new Block[1024];
        metas = new int[1024];
        let = new byte[1024];
        kinds = 2;
        file = world == null ? null : new File(world, "gtnhagents-seen.dat");
        if (file == null || !file.isFile()) return;
        try (DataInputStream in = new DataInputStream(new BufferedInputStream(new GZIPInputStream(Files.newInputStream(file.toPath())), 1 << 16))) {
            if (in.readInt() != FORMAT) return;
            int n = in.readInt();
            char[] now = new char[n];
            now[AIR] = AIR;
            for (int i = 2; i < n; i++) {
                Block b = (Block) Block.blockRegistry.getObject(in.readUTF());
                int meta = in.readInt();
                // (A block the pack no longer has: not known any more.)
                now[i] = b == null || b == Blocks.air ? UNSEEN : number(b, meta);
            }
            for (int d = in.readInt(); d > 0; d--) {
                Known k = new Known();
                SEEN.put(in.readInt(), k);
                for (int c = in.readInt(); c > 0; c--) {
                    long key = in.readLong();
                    Section[] all = new Section[16];
                    int mask = in.readInt();
                    for (int y = 0; y < 16; y++) if ((mask >> y & 1) != 0) {
                        Section s = all[y] = new Section();
                        if (in.readBoolean()) {
                            char[] cells = new char[4096];
                            for (int i = 0; i < 4096; i++) {
                                char v = cells[i] = now[in.readChar()];
                                if (v > AIR && (i == 0 || v != cells[i - 1])) s.had(v);
                            }
                            s.kinds = cells;
                        } else for (int i = 0; i < 64; i++) s.air[i] = in.readLong();
                    }
                    k.chunks.put(key, all);
                }
            }
        }
    }

    /** Kept, now ('wait': the server is stopping) or by a thread of its own while the server goes on. */
    public static void save(boolean wait) {
        final File to = file;
        if (to == null) return;
        if (!wait) {
            if (writing) return;
            writing = true;
            Thread t = new Thread(() -> {
                try {
                    write(to);
                } finally {
                    writing = false;
                }
            }, "gtnhagents-seen");
            t.setDaemon(true);
            t.start();
            return;
        }
        write(to);
    }

    private static final Object PEN = new Object();

    private static void write(File to) {
        synchronized (PEN) {
            File tmp = new File(to.getPath() + ".tmp");
            try {
                // (The sections first, as they stand; then the palette, which only grows, is sure to hold all they name.)
                List<Object[]> dims = new ArrayList<>();
                for (Map.Entry<Integer, Known> d : SEEN.entrySet()) dims.add(new Object[] { d.getKey(), new ArrayList<>(d.getValue().chunks.entrySet()) });
                java.io.ByteArrayOutputStream body = new java.io.ByteArrayOutputStream(1 << 20);
                int top = 1;
                try (DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new GZIPOutputStream(body), 1 << 16))) {
                    out.writeInt(dims.size());
                    for (Object[] d : dims) {
                        out.writeInt((Integer) d[0]);
                        @SuppressWarnings("unchecked")
                        List<Map.Entry<Long, Section[]>> chunks = (List<Map.Entry<Long, Section[]>>) d[1];
                        out.writeInt(chunks.size());
                        for (Map.Entry<Long, Section[]> c : chunks) {
                            Section[] all = c.getValue().clone();
                            int mask = 0;
                            for (int y = 0; y < 16; y++) if (all[y] != null) mask |= 1 << y;
                            out.writeLong(c.getKey());
                            out.writeInt(mask);
                            for (Section s : all) if (s != null) {
                                char[] cells = s.kinds == null ? null : s.kinds.clone();
                                out.writeBoolean(cells != null);
                                if (cells == null) for (long l : s.air) out.writeLong(l);
                                else for (char v : cells) {
                                    top = Math.max(top, v);
                                    out.writeChar(v);
                                }
                            }
                        }
                    }
                }
                Block[] b = blocks;
                int[] m = metas;
                try (DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new GZIPOutputStream(Files.newOutputStream(tmp.toPath())), 1 << 16))) {
                    out.writeInt(FORMAT);
                    out.writeInt(top + 1);
                    for (int i = 2; i <= top; i++) {
                        out.writeUTF(String.valueOf(Block.blockRegistry.getNameForObject(b[i])));
                        out.writeInt(m[i]);
                    }
                    try (DataInputStream in = new DataInputStream(new GZIPInputStream(new java.io.ByteArrayInputStream(body.toByteArray())))) {
                        byte[] buf = new byte[1 << 16];
                        for (int n; (n = in.read(buf)) > 0;) out.write(buf, 0, n);
                    }
                }
                Files.move(tmp.toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING);
            } catch (IOException | RuntimeException e) {
                System.err.println("[gtnhagents] what was seen could not be kept: " + e);
            }
        }
    }
}
