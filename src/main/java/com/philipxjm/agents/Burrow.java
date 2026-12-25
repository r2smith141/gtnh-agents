package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;

import net.minecraft.block.Block;
import net.minecraft.block.BlockFalling;
import net.minecraft.block.material.Material;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.world.World;

/**
 * A way through what is in the way: where the pathfinder finds no way on foot, a search over whole cells whose steps
 * may break the blocks before them (a tunnel, a stair down to an ore, up through leaves) and, with blocks to spare,
 * build a pillar under the feet. What a step costs is the time it takes with the tools carried. It never breaks what
 * holds something (a chest, a machine), nor what wants a better tool than is carried (an ore, a casing: broken so, it
 * is lost), nor a block with lava against it, nor anything of what somebody has built ({@link Built}: a house is gone
 * round or in by its door, never through its wall), and it never opens the floor it lands on.
 */
final class Burrow {

    static final float INF = Float.MAX_VALUE;
    private static final float WALK = 5F, AIM = 6F, PUT = 16F, WET = 80F;
    /**
     * What a cell is to the search. THIN is a thing that stands in the way and breaks like any block, but is no floor
     * to it: a slab, a carpet, a cloud of the Nether, which hold a body up inside their own cell, where this search,
     * reckoning in whole cells, has no place for one (the way on foot knows them as they are).
     */
    private static final byte OPEN = 1, SOLID = 2, FIXED = 3, WATER = 4, LAVA = 5, THIN = 6;
    private static final int[] DX = { 1, -1, 0, 0 }, DZ = { 0, 0, 1, -1 };

    interface Goal {

        boolean met(int x, int y, int z);

        /** How many cells are left to go, at the least. */
        double left(int x, int y, int z);
    }

    /** Where a block can be touched from: beside it at the height of the feet or the head, on it, or under it. */
    static Goal touch(final World w, final int tx, final int ty, final int tz) {
        return touch(w, tx, ty, tz, false);
    }

    /** The same; with 'beside', not from on top of it (it is to be broken, and nothing under it would catch who stood on it). */
    static Goal touch(final World w, final int tx, final int ty, final int tz, final boolean beside) {
        return new Goal() {

            @Override
            public boolean met(int x, int y, int z) {
                int dy = ty - y, man = Math.abs(tx - x) + Math.abs(tz - z);
                if (man == 1) return dy == 0 || dy == 1;
                if (man != 0) return false;
                if (dy == -1) return !beside;
                if (dy == 2) return true;
                if (dy < 2 || dy > 5) return false;
                // Higher over the head: with nothing between.
                for (int yy = y + 2; yy < ty; yy++) {
                    Block b = Sight.block(w, x, yy, z);
                    if (b == null || !b.isAir(w, x, yy, z) && b.getCollisionBoundingBoxFromPool(w, x, yy, z) != null) return false;
                }
                return true;
            }

            @Override
            public double left(int x, int y, int z) {
                int dy = ty - y;
                return Math.max(0, Math.abs(tx - x) + Math.abs(tz - z) + (dy > 1 ? dy - 1 : dy < 0 ? -dy : 0) - 1);
            }
        };
    }

    /**
     * Out from under the ground: a cell with the sky over the head and the ground about it no higher than a step (the
     * bottom of a shaft sees the sky too, and is no way out).
     */
    static Goal open(final World w) {
        return new Goal() {

            /** The ground's height in each column asked about, as far as it has been seen. */
            private final Map<Long, Integer> tops = new HashMap<>();

            /**
             * How high the ground is thought to be: what was seen of the column, or of the nearest one that was seen,
             * or where the ground of such a world mostly lies. Under a roof that was seen it is over the roof.
             */
            private int top(int x, int z) {
                Integer got = tops.get(key(x, 0, z));
                if (got != null) return got;
                int t = Scan.top(w, x, z);
                for (int d = 4; t == 0 && d <= 16; d += 4) for (int f = 2; f < 6; f++) t = Math.max(t, Scan.top(w, x + Skill.FX[f] * d, z + Skill.FZ[f] * d));
                if (t == 0) t = w.provider.getAverageGroundLevel();
                tops.put(key(x, 0, z), t);
                return t;
            }

            @Override
            public boolean met(int x, int y, int z) {
                // (A world under a roof, the Nether, has no open to come out into: its caverns are all the open there is.)
                if (w.provider.hasNoSky) return true;
                if (y <= top(x, z)) return false;
                // (Not seen yet, over where the ground is thought to end: come to, and then looked at.)
                if (!Sight.known(w, x, y + 1, z)) return true;
                if (!Sight.sky(w, x, y + 1, z)) return false;
                int level = 0;
                for (int dx = -1; dx <= 1; dx++) for (int dz = -1; dz <= 1; dz++) if ((dx != 0 || dz != 0) && Scan.top(w, x + dx, z + dz) <= y) level++;
                return level >= 6;
            }

            @Override
            public double left(int x, int y, int z) {
                return w.provider.hasNoSky ? 0 : Math.max(0, top(x, z) + 1 - y);
            }
        };
    }

    /** A cell to stand in. */
    static Goal cell(final int tx, final int ty, final int tz) {
        return new Goal() {

            @Override
            public boolean met(int x, int y, int z) {
                return x == tx && y == ty && z == tz;
            }

            @Override
            public double left(int x, int y, int z) {
                return Math.abs(tx - x) + Math.abs(ty - y) + Math.abs(tz - z);
            }
        };
    }

    /** One step of a way: the cells to break (in order), a block to put under the feet with a jump, the cell come to. */
    static final class Step {

        final int x, y, z;
        final int[][] digs;
        final boolean pillar;
        /** How far the body falls in this step, in cells (more than 3 hurts). */
        int drop;

        Step(int x, int y, int z, int[][] digs, boolean pillar) {
            this.x = x;
            this.y = y;
            this.z = z;
            this.digs = digs;
            this.pillar = pillar;
        }

        boolean plain() {
            return digs.length == 0 && !pillar;
        }
    }

    static final class Plan {

        final List<Step> steps = new ArrayList<>();
        /** Whether the way ends at the goal (or at the nearest the search came). */
        boolean found;
        /** How many blocks of somebody's building stood round the nearest the search came to the goal (and were not broken). */
        int spared;
        int looked;
        float cost;
        /** About how many ticks the way takes: the walking, digging and building alone, without what makes a way dear for other reasons. */
        float time;
        /** How far the nearest the search came is from the goal (by the goal's own count). */
        double left;
    }

    /** A place in the queue: a node as dear as it was when it was put there. */
    private static final class Entry implements Comparable<Entry> {

        final Node node;
        final float f;

        Entry(Node node, float f) {
            this.node = node;
            this.f = f;
        }

        @Override
        public int compareTo(Entry o) {
            return Float.compare(f, o.f);
        }
    }

    private static final class Node {

        final int x, y, z;
        float g = INF, f;
        Node from;
        Step step;
        boolean closed;

        Node(int x, int y, int z) {
            this.x = x;
            this.y = y;
            this.z = z;
        }
    }

    private final EntityPlayerMP p;
    private final World w;
    private final Goal goal;
    /** Blocks to spare for pillars. */
    private final int spare;
    private final Map<Long, Byte> kinds = new HashMap<>();
    private final Map<Integer, Float> times = new HashMap<>();
    private final Map<Long, Node> nodes = new HashMap<>();
    private final PriorityQueue<Entry> open = new PriorityQueue<>();
    private float weight = WALK;

    /** The deepest drop taken: 3 does not hurt; deeper is for when there is no other way down. */
    private int fall = 3;
    /** Whether a pillar may be raised where somebody has built (a scaffold, taken down again by who raised it). */
    private boolean raise;
    /**
     * Called now and then in a long search, by one who can let the server go on meanwhile (a routine, which waits a
     * tick when it has reckoned its share of this one): a search of many thousand cells is seconds long, and the
     * server stands still for whoever does not.
     */
    private Runnable breath;
    /** The blocks in the way that were left standing for being part of what somebody built. */
    private final List<int[]> sparedAt = new ArrayList<>();

    private Burrow(EntityPlayerMP p, Goal goal, int spare) {
        this.p = p;
        this.w = p.worldObj;
        this.goal = goal;
        this.spare = spare;
    }

    static long key(int x, int y, int z) {
        return ((long) (x + 30000000) << 36) | ((long) (z + 30000000) << 10) | (y & 1023);
    }

    /** What was refused on the way of late (a block left standing, a cell not come into): gone round. */
    private java.util.function.LongPredicate leave = k -> false, avoid = k -> false;

    private final java.util.Set<Long> hollows = new java.util.HashSet<>();

    private byte kind(int x, int y, int z) {
        long k = key(x, y, z);
        Byte got = kinds.get(k);
        if (got != null) return got;
        byte v;
        if (leave.test(k)) v = FIXED;
        else if (y < 0 || y > 255) v = FIXED;
        else {
            Block b = Sight.block(w, x, y, z);
            // What was never seen is taken for rock, and found out when it is come to: that it is a cave, or lava, or
            // an ore no tool carried breaks, nobody knows before. (Of the bedrock everyone does.)
            if (b == null) {
                v = y <= 4 || w.provider.hasNoSky && y >= 123 || Built.spared(w, x, y, z) ? FIXED : SOLID;
                kinds.put(k, v);
                return v;
            }
            // (By what was last seen there, whether or not it is there still: that is found out on the way.)
            Material m = b.getMaterial();
            int meta = Sight.meta(w, x, y, z);
            if (m == Material.air) v = OPEN;
            // (A portal with them: no way leads through one, and its frame is not broken from about it.)
            else if (m == Material.lava || m == Material.fire || m == Material.portal) v = LAVA;
            else if (Mire.drags(w, b)) v = LAVA; // (no way leads through it either, nor is it let in)
            else if (m.isLiquid()) v = WATER;
            else if (Terrain.quicksand(b, meta)) v = THIN; // (dug out, and no floor)
            else {
                Terrain.Kind is = Terrain.kind(w, b, meta, x, y, z, p);
                if (is.boxes.length == 0 && m != Material.web) v = OPEN;
                else {
                    // (Glass is no way through: in this pack it cuts the hand that breaks it, to the death.)
                    v = b.hasTileEntity(meta) || is.hard < 0F || kept(b) || m == Material.glass ? FIXED : SOLID;
                    // (What takes a better tool than is carried is left standing: broken, it would be lost. Plain rock
                    // and earth, which any pick or a hand gets, are what a way is broken through.)
                    if (v == SOLID && b.getHarvestLevel(meta) > 0 && !Inv.best(p, b, meta, x, y, z).harvests) v = FIXED;
                    // (And what somebody built is gone round, never through.)
                    if (v == SOLID && Built.spared(w, x, y, z)) {
                        v = FIXED;
                        if (sparedAt.size() < 4096) sparedAt.add(new int[] { x, y, z });
                    }
                    if (Terrain.hollow(is)) hollows.add(k);
                    if (v == SOLID && is.boxes.length > 0 && is.high() <= 0.5D + 1e-3D) v = THIN;
                }
            }
        }
        kinds.put(k, v);
        return v;
    }

    /** What is not broken to get by, though it could be: what somebody made and uses. */
    static boolean kept(Block b) {
        return b == net.minecraft.init.Blocks.crafting_table || b == net.minecraft.init.Blocks.bed
            || b instanceof net.minecraft.block.BlockDoor
            || b instanceof net.minecraft.block.BlockLadder
            || b instanceof net.minecraft.block.BlockRailBase
            || b == net.minecraft.init.Blocks.farmland;
    }

    /** The time to break a block with the best of what is carried. */
    private float time(int x, int y, int z) {
        Block b = Sight.block(w, x, y, z);
        boolean seen = b != null && Sight.fresh(w, x, y, z);
        if (!seen) b = net.minecraft.init.Blocks.stone;
        int id = Block.getIdFromBlock(b) << 16 | (seen ? Sight.meta(w, x, y, z) : 0) & 0xFFFF;
        Float got = times.get(id);
        if (got != null) return got;
        int t = Inv.fit(p, b, seen ? Sight.meta(w, x, y, z) : 0, x, y, z, Inv.WORN).ticks();
        float v = t > 600 ? INF : t + AIM;
        times.put(id, v);
        return v;
    }

    private boolean floor(int x, int y, int z) {
        byte k = kind(x, y, z);
        // (A cauldron, a hopper is none: whoever steps on it stands in it.)
        return (k == SOLID || k == FIXED) && !hollows.contains(key(x, y, z));
    }

    /**
     * Whether a cell is ground to come down on that was seen to be there: under the last air that was seen of a shaft
     * or a cave the bottom may be a long way off, and under a block it is dug out from under one's own feet. (Where
     * the ground is not seen, a step cut beside the body goes down as well, and is looked into before it is taken.)
     */
    private boolean ground(int x, int y, int z) {
        return floor(x, y, z) && Sight.known(w, x, y, z);
    }

    /** What it costs to have a cell free for the body: nothing if it is; the breaking of it; INF if it may not be. */
    private float pass(int x, int y, int z) {
        byte k = kind(x, y, z);
        if (k == OPEN) return 0F;
        if (k == WATER) return 8F;
        if (k != SOLID && k != THIN) return INF;
        float t = time(x, y, z);
        if (t == INF) return INF;
        // Never a block with lava against it; and water against it is let in only at a price.
        for (int f = 0; f < 6; f++) {
            byte n = kind(x + Skill.FX[f], y + Skill.FY[f], z + Skill.FZ[f]);
            if (n == LAVA) return INF;
            if (n == WATER) t += WET;
        }
        // What lies on it comes down, and is broken in its turn.
        for (int up = 1; up <= 6 && y + up < 256; up++) {
            if (kind(x, y + up, z) != SOLID || !(Sight.block(w, x, y + up, z) instanceof BlockFalling)) break;
            t += time(x, y + up, z) == INF ? 60F : time(x, y + up, z) + 12F;
        }
        return t;
    }

    private boolean solid(int x, int y, int z) {
        byte k = kind(x, y, z);
        return k == SOLID || k == THIN;
    }

    private Node node(int x, int y, int z) {
        long k = key(x, y, z);
        Node n = nodes.get(k);
        if (n == null) nodes.put(k, n = new Node(x, y, z));
        return n;
    }

    /** What a drop costs: nothing much down to three cells, dear beyond (it hurts: a way without is taken if there is one). */
    private static float fallen(int k) {
        return 3F * k + (k > 3 ? 400F * (k - 3) : 0F);
    }

    private void drop(Node from, int x, int y, int z, float cost, int k, int... digs) {
        // (Not down onto tilled earth: what grows there is trodden out by who lands on it.)
        if (Sight.block(w, x, y - 1, z) instanceof net.minecraft.block.BlockFarmland) return;
        Node n = node(x, y, z);
        to(from, x, y, z, cost, false, digs);
        if (n.from == from && n.step != null) n.step.drop = k;
    }

    private void to(Node from, int x, int y, int z, float cost, boolean pillar, int... digs) {
        if (cost >= INF || avoid.test(key(x, y, z))) return;
        Node n = node(x, y, z);
        float g = from.g + cost;
        if (n.closed || g >= n.g) return;
        List<int[]> d = new ArrayList<>();
        for (int i = 0; i + 2 < digs.length; i += 3) if (solid(digs[i], digs[i + 1], digs[i + 2])) d.add(new int[] { digs[i], digs[i + 1], digs[i + 2] });
        n.g = g;
        n.f = g + weight * (float) goal.left(x, y, z);
        n.from = from;
        n.step = new Step(x, y, z, d.toArray(new int[0][]), pillar);
        open.add(new Entry(n, n.f));
    }

    private static float sum(float... c) {
        float s = 0F;
        for (float v : c) {
            if (v >= INF) return INF;
            s += v;
        }
        return s;
    }

    private void expand(Node n) {
        int x = n.x, y = n.y, z = n.z;
        for (int d = 0; d < 4; d++) {
            int nx = x + DX[d], nz = z + DZ[d];
            float head = pass(nx, y + 1, nz), feet = pass(nx, y, nz);
            if (head < INF && feet < INF) {
                if (floor(nx, y - 1, nz)) {
                    to(n, nx, y, nz, sum(WALK, head, feet), false, nx, y + 1, nz, nx, y, nz);
                    // A step cut down into the floor, if what is under it holds.
                    if (floor(nx, y - 2, nz)) to(n, nx, y - 1, nz, sum(WALK + 2F, head, feet, pass(nx, y - 1, nz)), false, nx, y + 1, nz, nx, y, nz, nx, y - 1, nz);
                } else if (kind(nx, y - 1, nz) == OPEN || kind(nx, y - 1, nz) == WATER) {
                    // Off an edge: down to the first floor, three cells at the most (deeper only where that is let).
                    for (int k = 1; k <= fall; k++) {
                        byte c = kind(nx, y - k, nz);
                        if (c != OPEN && c != WATER) break;
                        if (ground(nx, y - k - 1, nz)) {
                            drop(n, nx, y - k, nz, sum(WALK + fallen(k) + (c == WATER ? 8F : 0F), head, feet), k, nx, y + 1, nz, nx, y, nz);
                            break;
                        }
                    }
                }
            }
            // A step up onto what stands there: room over the head for the jump, and room on it.
            if (floor(nx, y, nz)) {
                float over = pass(x, y + 2, z), in = pass(nx, y + 1, nz), top = pass(nx, y + 2, nz);
                to(n, nx, y + 1, nz, sum(WALK + 4F, over, in, top), false, x, y + 2, z, nx, y + 1, nz, nx, y + 2, nz);
            }
        }
        // Straight down, if what is under the floor holds: or through the floor (the leaves of a tree's top, a
        // ledge) and down the open air under it to the first thing that does.
        if (kind(x, y - 1, z) == SOLID) for (int k = 1; k <= fall; k++) {
            if (ground(x, y - k - 1, z)) {
                drop(n, x, y - k, z, sum(4F + (k > 1 ? fallen(k) : 0F), pass(x, y - 1, z)), k, x, y - 1, z);
                break;
            }
            byte c = kind(x, y - k - 1, z);
            if (c != OPEN && c != WATER) break;
        }
        // Straight up on a block put under the feet.
        // (And up again from the top of that: a pillar as high as there are blocks to spare.)
        int built = 0;
        for (Node b = n; b != null && b.step != null && b.step.pillar; b = b.from) built++;
        if (spare > built && (built > 0 || floor(x, y - 1, z)) && kind(x, y, z) == OPEN && (raise || !Built.kept(w, x, y, z))) to(n, x, y + 1, z, sum(PUT, pass(x, y + 2, z)), true, x, y + 2, z);
    }

    /**
     * The way from a cell to a goal: the steps of it, or of the way to the nearest the search came within the number
     * of cells it may look at (found false).
     */
    static Plan plan(EntityPlayerMP p, int sx, int sy, int sz, Goal goal, int spare, int limit) {
        return plan(p, sx, sy, sz, goal, spare, limit, 3);
    }

    /** The same, with drops of up to so many cells taken (more than 3 hurts: for where there is no way down else). */
    static Plan plan(EntityPlayerMP p, int sx, int sy, int sz, Goal goal, int spare, int limit, int fall) {
        return plan(p, sx, sy, sz, goal, spare, limit, fall, false);
    }

    /** The same; with 'raise', a pillar may be built up where somebody has built too (a scaffold to be taken down again). */
    static Plan plan(EntityPlayerMP p, int sx, int sy, int sz, Goal goal, int spare, int limit, int fall, boolean raise) {
        return plan(p, sx, sy, sz, goal, spare, limit, fall, raise, null, k -> false, k -> false);
    }

    /** The same, with a breath taken now and then (see {@link #breath}), and round blocks and cells that are closed for now. */
    static Plan plan(EntityPlayerMP p, int sx, int sy, int sz, Goal goal, int spare, int limit, int fall, boolean raise, Runnable breath,
        java.util.function.LongPredicate leave, java.util.function.LongPredicate avoid) {
        // A way not found within the cells that may be looked at is looked for again more straight at the goal (a
        // way out from deep under, or round a lode that cannot be broken, is else a ball of every way as long).
        Plan best = null;
        int looked = 0;
        for (float keen = 1F; keen <= 9F; keen *= 3F) {
            Plan plan = plan(p, sx, sy, sz, goal, spare, limit, keen, fall, raise, breath, leave, avoid);
            looked += plan.looked;
            if (best == null || plan.found || plan.left < best.left) best = plan;
            if (plan.found) break;
        }
        best.looked = looked;
        return best;
    }

    private static Plan plan(EntityPlayerMP p, int sx, int sy, int sz, Goal goal, int spare, int limit, float keen, int fall, boolean raise, Runnable breath,
        java.util.function.LongPredicate leave, java.util.function.LongPredicate avoid) {
        Burrow s = new Burrow(p, goal, spare);
        s.leave = leave;
        s.avoid = avoid;
        s.fall = fall;
        s.raise = raise;
        s.breath = breath;
        Plan plan = new Plan();
        Node start = s.node(sx, sy, sz);
        // What a cell on the way costs, by the look of the straight line: so that a long tunnel is not searched as
        // a ball of every tunnel as long.
        double left = goal.left(sx, sy, sz);
        s.weight = WALK;
        if (left > 6) {
            float stone = 0F;
            int n = 0;
            for (int d = 1; d <= 3; d++) for (int f = 0; f < 6; f++) {
                int x = sx + Skill.FX[f] * d, y = sy + Skill.FY[f] * d, z = sz + Skill.FZ[f] * d;
                if (s.kind(x, y, z) == SOLID && s.time(x, y, z) < INF) {
                    stone += s.time(x, y, z);
                    n++;
                }
            }
            if (n >= 9) s.weight = Math.max(WALK, 0.8F * stone / n);
        }
        s.weight *= keen;
        start.g = 0F;
        start.f = s.weight * (float) left;
        s.open.add(new Entry(start, start.f));
        Node best = start;
        double bestLeft = left;
        while (!s.open.isEmpty() && plan.looked < limit) {
            Node n = s.open.poll().node;
            if (n.closed) continue;
            n.closed = true;
            plan.looked++;
            if (breath != null && (plan.looked & 7) == 0) breath.run();
            double l = goal.left(n.x, n.y, n.z);
            if (goal.met(n.x, n.y, n.z)) {
                best = n;
                plan.found = true;
                break;
            }
            if (l < bestLeft) {
                bestLeft = l;
                best = n;
            }
            s.expand(n);
        }
        plan.cost = best.g;
        plan.left = bestLeft;
        // (Those by the nearest the search came to the goal: what kept it from coming nearer.)
        for (int[] c : s.sparedAt) if (Math.abs(c[0] - best.x) + Math.abs(c[1] - best.y) + Math.abs(c[2] - best.z) <= 4) plan.spared++;
        for (Node n = best; n != null && n.step != null; n = n.from) plan.steps.add(n.step);
        Collections.reverse(plan.steps);
        for (Step t : plan.steps) {
            plan.time += t.pillar ? WALK + PUT : WALK;
            for (int[] d : t.digs) plan.time += s.time(d[0], d[1], d[2]);
        }
        return plan;
    }

    /** Whether a block on a way is one a way is broken through, now that it is looked at (or it is not seen yet). */
    static boolean breakable(EntityPlayerMP p, int x, int y, int z) {
        byte k = new Burrow(p, null, 0).kind(x, y, z);
        return k == SOLID || k == THIN || k == OPEN;
    }

    /** Whether breaking a block would let lava in, as far as anyone can see. */
    static boolean lavaBy(World w, int x, int y, int z) {
        for (int f = 0; f < 6; f++) {
            Block b = Sight.block(w, x + Skill.FX[f], y + Skill.FY[f], z + Skill.FZ[f]);
            if (b != null && b.getMaterial() == Material.lava) return true;
        }
        return false;
    }
}
