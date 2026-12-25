package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.Vec3;

import com.philipxjm.agents.sight.Sight;

/**
 * A way for a body from where it is to a goal: A* over the places a player can be (standing on something, afloat in
 * water, on a ladder), joined by what a player can do between them (walk, step, jump a block, drop, swim, climb, open
 * a door). What a place is and whether a move is clear come from the blocks' own collision boxes ({@link Terrain}),
 * so a path crosses slabs, stairs, fences and machines as they are. A search runs a few milliseconds a tick; one that
 * runs out of nodes gives the way to the nearest place it found, and whoever walks it searches again from there.
 */
final class Pathfinder {

    /** How a place is reached from the one before it. */
    static final int START = 0, WALK = 1, JUMP = 2, DROP = 3, DIAGONAL = 4, SWIM = 5, UP = 6, DOWN = 7, OUT = 8;
    static final String[] MOVES = { "start", "walk", "jump", "drop", "diagonal", "swim", "climb", "descend", "climb out" };
    /** What a place is. */
    static final int STAND = 0, FLOAT = 1, CLING = 2;
    /** A place nobody has seen, on open ground, thought to be fit to walk: never walked to, only looked at from the last place seen. */
    static final int GUESS = 3;

    /** Ticks a block: at a walk, and the rest as measured of a body in the game. */
    static final double T_WALK = 4.63D, T_SWIM = 9D, T_UP = 8.5D, T_DOWN = 6.7D, T_JUMP = 5D, T_DOOR = 10D;
    private static final double EPS = 1e-3D;
    private static final int[] DX = { 1, -1, 0, 0 }, DZ = { 0, 0, 1, -1 };

    static final class Node {

        final int x, y, z, kind;
        /** Where the feet are: the top of what is stood on; a little under the surface afloat. */
        final double feet;
        double g = Double.MAX_VALUE, h;
        Node from;
        int move;
        boolean closed;
        /** For a drop: to be made from a standstill at the edge, there being nothing past the landing to stop on. */
        boolean careful;
        /** For a guess: how many of them the way has come through to it. */
        int blind;
        /** For a place inside a hollow block (a cauldron, a hopper): how high its rim is on each side. Such a place is climbed out of, and never gone to. */
        double[] rim;

        Node(int x, int y, int z, int kind, double feet) {
            this.x = x;
            this.y = y;
            this.z = z;
            this.kind = kind;
            this.feet = feet;
        }

        @Override
        public String toString() {
            return MOVES[move] + " " + x + " " + y + " " + z;
        }
    }

    interface Goal {

        boolean met(Node n);

        /** No more than the ticks still to go from a place. */
        double left(Node n);
    }

    /** Within a range of a point (y null: of a column). */
    static Goal near(final double gx, final Double gy, final double gz, final double range) {
        return new Goal() {

            @Override
            public boolean met(Node n) {
                double dx = n.x + 0.5D - gx, dz = n.z + 0.5D - gz, dy = gy == null ? 0D : n.feet - gy;
                return dx * dx + dy * dy + dz * dz <= range * range;
            }

            @Override
            public double left(Node n) {
                double dy = gy == null ? 0D : gy - n.feet;
                return flat(n.x + 0.5D - gx, n.z + 0.5D - gz, range) + Math.max(0D, Math.abs(dy) - range) * (dy > 0D ? 4D : 2D);
            }
        };
    }

    static final double[][] OFF = { { 0D, 0D }, { 0.2D, 0D }, { -0.2D, 0D }, { 0D, 0.2D }, { 0D, -0.2D } };

    /** Where a block can be touched: within the arm of the eye, and in its sight. */
    static Goal reach(final EntityPlayerMP p, final int bx, final int by, final int bz) {
        return reach(p, bx, by, bz, false);
    }

    /** The same; with 'beside', never from on top of the block (it is to be broken, and nothing under it would catch who stood on it). */
    static Goal reach(final EntityPlayerMP p, final int bx, final int by, final int bz, final boolean beside) {
        return reach(p, bx, by, bz, beside, -1, -1);
    }

    /** The same for a face of it, or for a place on it that means a side to GregTech's tools ({@link Agent#grid}); -1: any. */
    static Goal reach(final EntityPlayerMP p, final int bx, final int by, final int bz, final boolean beside, final int side, final int toward) {
        return new Goal() {

            private double far(Node n) {
                double ex = n.x + 0.5D, ey = n.feet + (n.kind == FLOAT ? 1.2D : Terrain.EYE), ez = n.z + 0.5D;
                double dx = ex - Math.max(bx, Math.min(ex, bx + 1)), dy = ey - Math.max(by, Math.min(ey, by + 1)), dz = ez - Math.max(bz, Math.min(ez, bz + 1));
                return Math.sqrt(dx * dx + dy * dy + dz * dz);
            }

            @Override
            public boolean met(Node n) {
                if (far(n) > 3.8D) return false;
                if (n.x == bx && n.z == bz && (n.y == by || n.y + 1 == by)) return false; // in it, not at it
                if (beside && n.x == bx && n.z == bz && n.y == by + 1) return false;
                // (Nor where another stands: two bodies do not come to rest in one place.)
                for (Object o : p.worldObj.playerEntities) {
                    net.minecraft.entity.player.EntityPlayer q = (net.minecraft.entity.player.EntityPlayer) o;
                    if (q != p && Terrain.floor(q.posX) == n.x && Terrain.floor(q.posZ) == n.z && Math.abs(q.posY - n.feet) < 2D && Agent.aware(p, q)) return false;
                }
                // In sight from the middle of the place and from a little off it each way: a body does not come to
                // rest on the very middle, and a sight had by a hair there is none.
                for (double[] o : OFF) {
                    Vec3 eye = Vec3.createVectorHelper(n.x + 0.5D + o[0], n.feet + Terrain.EYE, n.z + 0.5D + o[1]);
                    if ((toward < 0 ? Agent.sight(p.worldObj, eye, bx, by, bz, 4.3D, side, null, p) : Agent.grid(p.worldObj, eye, bx, by, bz, 4.3D, side, toward, p.inventory.getCurrentItem(), null, p)) == null) return false;
                }
                return true;
            }

            @Override
            public double left(Node n) {
                return Math.max(0D, far(n) - 3.8D) * T_WALK;
            }
        };
    }

    private static double flat(double dx, double dz, double range) {
        dx = Math.abs(dx);
        dz = Math.abs(dz);
        double octile = Math.max(dx, dz) + (Math.sqrt(2D) - 1D) * Math.min(dx, dz);
        return Math.max(0D, octile - range * 1.01D) * T_WALK;
    }

    private static final class Entry implements Comparable<Entry> {

        final Node node;
        final double f;

        Entry(Node node, double f) {
            this.node = node;
            this.f = f;
        }

        @Override
        public int compareTo(Entry o) {
            return f != o.f ? Double.compare(f, o.f) : Double.compare(node.h, o.node.h);
        }
    }

    final Terrain t;
    private final Goal goal;
    private final double maxFall;
    private final int limit;
    private final Map<Long, Node> nodes = new HashMap<>();
    private final PriorityQueue<Entry> open = new PriorityQueue<>();
    private final Map<Long, Node> guesses = new HashMap<>();
    /** The columns that were come to and looked at in vain: not guessed at again. Null: nothing is guessed at. */
    private final java.util.Set<Long> tried;
    /** What a walk over unseen ground is reckoned at, against a seen one's: a way round that is seen is worth a little more. */
    private static final double BLIND = 1.25D;
    /** A way that has come so far through guesses is good enough to set out on: it is reckoned again long before. */
    private static final int FAR = 48;
    private static final Node NONE = new Node(0, 0, 0, 0, 0D);

    final Node start;
    /** The goal when found; till then the place nearest it. */
    Node best;
    boolean found, over;
    int expanded;

    Pathfinder(EntityPlayerMP p, Goal goal, double maxFall, int limit) {
        this(p, goal, maxFall, limit, false);
    }

    /** With 'portals', a portal is a place like another (for one who means to go through it); else it is kept out of. */
    Pathfinder(EntityPlayerMP p, Goal goal, double maxFall, int limit, boolean portals) {
        this(p, goal, maxFall, limit, portals, null);
    }

    /** With 'tried' (columns not to be guessed at), ways over open ground nobody has seen are reckoned too; without, none are. */
    Pathfinder(EntityPlayerMP p, Goal goal, double maxFall, int limit, boolean portals, java.util.Set<Long> tried) {
        this.tried = tried;
        // (A body that stands in a portal, come out of it this moment, has to walk out of it: no cooldown runs while it stands there.)
        this.t = new Terrain(p, portals || Terrain.inPortal(p));
        this.goal = goal;
        this.maxFall = maxFall;
        this.limit = limit;
        this.start = locate(p);
        if (start == null) {
            over = true;
            return;
        }
        start.g = 0D;
        start.h = goal.left(start);
        best = start;
        open.add(new Entry(start, start.h));
    }

    /** Where a body's place is looked for, from the cell its feet are in. */
    private static final int[] DRY = { 0, -1, -2, -3 }, WADING = { 0, 1, -1, -2, -3 };

    /** The place a body is at: the one its feet are in, or (on an edge, in the air) the nearest by. */
    private Node locate(EntityPlayerMP p) {
        int x = Terrain.floor(p.posX), y = Terrain.floor(p.boundingBox.minY + 0.01D), z = Terrain.floor(p.posZ);
        Node at = null;
        double least = Double.MAX_VALUE;
        // (In water over what is lower than a block, soul sand or mud, the feet are in its cell and the body swims in the one above.)
        for (int dy : Terrain.afloat(p) ? WADING : DRY) for (int dx = -1; dx <= 1; dx++) for (int dz = -1; dz <= 1; dz++) {
            Node n = node(x + dx, y + dy, z + dz);
            if (n == null || at != null && at.y != n.y) continue;
            double ox = n.x + 0.5D - p.posX, oz = n.z + 0.5D - p.posZ, d = ox * ox + oz * oz;
            if (d < 1.3D * 1.3D && d < least) {
                least = d;
                at = n;
            }
        }
        return at;
    }

    /** What a body can be at with its feet in a cell, or null. */
    Node node(int x, int y, int z) {
        long k = Terrain.key(x, y, z);
        Node n = nodes.get(k);
        if (n == null) nodes.put(k, n = make(x, y, z));
        return n == NONE ? null : n;
    }

    private Node make(int x, int y, int z) {
        if (y < 1 || y > 254) return NONE;
        double f = t.stand(x, y, z);
        if (!Double.isNaN(f)) {
            Node n = new Node(x, y, z, STAND, f);
            n.rim = t.rim(x, f, z);
            return n;
        }
        Terrain.Cell c = t.cell(x, y, z);
        if (c.is(Terrain.UNLOADED) || c.is(Terrain.HAZARD)) return NONE;
        if (!c.is(Terrain.WATER) && !c.is(Terrain.LADDER)) return NONE;
        if (!t.bodyFree(x, y, z) || t.any(Terrain.HAZARD, x + 0.2D, y, z + 0.2D, x + 0.8D, y + Terrain.HEIGHT, z + 0.8D)) return NONE;
        return c.is(Terrain.WATER) ? new Node(x, y, z, FLOAT, y + 0.4D) : new Node(x, y, z, CLING, y);
    }

    /** Search for no longer than the time given. True once the search is over (found or not). */
    boolean step(long nanos) {
        long end = System.nanoTime() + nanos;
        while (!over) {
            Entry e = open.poll();
            if (e == null) {
                over = true;
                break;
            }
            Node n = e.node;
            if (n.closed || e.f > n.g + n.h + 1e-9D) continue;
            n.closed = true;
            expanded++;
            if (n.h < best.h) best = n;
            // (Of a guess the goal is not asked: it would look at the world from where nobody has been.)
            if (n.kind == GUESS ? n.blind >= FAR || n.h <= 0D : goal.met(n)) {
                best = n;
                found = over = true;
                break;
            }
            if (expanded >= limit) {
                over = true;
                break;
            }
            expand(n);
            if (System.nanoTime() > end) break;
        }
        return over;
    }

    /** The way to the goal (to the nearest place found, when the goal was not): the start first. */
    List<Node> path() {
        List<Node> out = new ArrayList<>();
        for (Node n = best; n != null; n = n.from) out.add(n);
        Collections.reverse(out);
        for (Node n : out) if (n.move == DROP) {
            Node past = n.kind == STAND ? node(2 * n.x - n.from.x, n.y, 2 * n.z - n.from.z) : null;
            n.careful = !(n.from.feet - n.feet <= 1.3D && past != null && past.kind == STAND && Math.abs(past.feet - n.feet) <= 0.5D);
        }
        return out;
    }

    // ------------------------------------------------------------------------------------------------ the moves

    private void offer(Node from, Node to, int move, double cost) {
        if (to.closed || to.rim != null || from.g + cost >= to.g - 1e-9D) return;
        to.g = from.g + cost;
        to.from = from;
        to.move = move;
        to.h = goal.left(to);
        open.add(new Entry(to, to.g + to.h));
    }

    private boolean water(Node n) {
        return t.cell(n.x, Terrain.floor(n.feet + EPS), n.z).is(Terrain.WATER);
    }

    /** What a block's walk costs from or onto a place: slower through water and over soul sand. */
    private double pace(Node n) {
        if (n.kind != STAND) return 1D;
        return water(n) ? 2D : t.under(n.x, n.feet, n.z).is(Terrain.SLOW) ? 2.5D : 1D;
    }

    /** Whether a cell is, as far as is known, no hindrance to a body. */
    private boolean maybeFree(int x, int y, int z) {
        Terrain.Cell c = t.cell(x, y, z);
        return c.is(Terrain.UNLOADED) || c.boxes == null && !c.is(Terrain.HAZARD) && !c.is(Terrain.WATER);
    }

    /**
     * The guesses beside a place: unseen ground a step up, level, or a step down, under the open (with nothing seen
     * over it: what is unseen inside a hill is rock). Only what was seen is asked of, never the world.
     */
    private void guess(Node n) {
        for (int d = 0; d < 4; d++) {
            int x = n.x + DX[d], z = n.z + DZ[d];
            if (tried.contains(Terrain.key(x, 0, z))) continue;
            int top = Sight.down(t.world, x, 255, z);
            for (int y = n.y + 1; y >= n.y - 1; y--) {
                double cost = T_WALK * BLIND + 2D * Math.abs(y - n.y);
                if (n.kind == GUESS) {
                    Node m = node(x, y, z);
                    if (m != null) { // back on seen ground
                        offer(n, m, WALK, cost);
                        continue;
                    }
                }
                if (top >= y || y < 2 || y > 253) continue;
                Terrain.Cell under = t.cell(x, y - 1, z);
                boolean ground = under.is(Terrain.UNLOADED);
                if (!ground && !t.cell(x, y, z).is(Terrain.UNLOADED) && !t.cell(x, y + 1, z).is(Terrain.UNLOADED)) continue;
                if (!ground && (!(under.top >= y - EPS) || under.is(Terrain.HAZARD)) || !maybeFree(x, y, z) || !maybeFree(x, y + 1, z)) continue;
                long k = Terrain.key(x, y, z);
                Node m = guesses.get(k);
                if (m == null) guesses.put(k, m = new Node(x, y, z, GUESS, y));
                double was = m.g;
                offer(n, m, WALK, cost);
                if (m.g < was) m.blind = n.blind + 1;
            }
        }
    }

    private void expand(Node n) {
        if (tried != null && (n.kind == STAND || n.kind == GUESS)) guess(n);
        if (n.kind == GUESS) return;
        for (int d = 0; d < 4; d++) side(n, DX[d], DZ[d]);
        if (n.kind == STAND) for (int dx = -1; dx <= 1; dx += 2) for (int dz = -1; dz <= 1; dz += 2) {
            Node m = node(n.x + dx, n.y, n.z + dz);
            if (m == null || m.kind != STAND || Math.abs(m.feet - n.feet) > 0.01D) continue;
            double x0 = n.x + 0.5D + Math.min(dx, 0) - Terrain.HALF, z0 = n.z + 0.5D + Math.min(dz, 0) - Terrain.HALF, w = 1D + 2D * Terrain.HALF;
            t.sawDoor = false;
            // (The body cuts both corners: all four columns clear, and no door to open on the way.)
            if (!t.free(x0, n.feet, z0, x0 + w, n.feet + Terrain.HEIGHT, z0 + w) || t.sawDoor) continue;
            if (t.any(Terrain.HAZARD, x0, n.feet - 0.5D, z0, x0 + w, n.feet + Terrain.HEIGHT, z0 + w)) continue;
            offer(n, m, DIAGONAL, T_WALK * Math.sqrt(2D) * Math.max(pace(n), pace(m)));
        }
        if (n.kind == STAND) {
            // (On a floor a body sinks into, under a block of water, a bank is more than a jump up: it swims up first.)
            Node m = node(n.x, n.y + 1, n.z);
            if (m != null && m.kind == FLOAT) offer(n, m, SWIM, T_SWIM);
        }
        if (n.kind == FLOAT) for (int dy = -1; dy <= 1; dy += 2) {
            Node m = node(n.x, n.y + dy, n.z);
            if (m != null && m.kind == FLOAT) offer(n, m, SWIM, T_SWIM * (dy < 0 ? 3D : 1D));
        }
        if (t.cell(n.x, n.y, n.z).is(Terrain.LADDER)) {
            Node m = node(n.x, n.y + 1, n.z);
            // (A ladder is climbed by walking into what it hangs on: one with nothing behind it is no way up.)
            if (m != null && m.kind == CLING && t.wall(n.x, n.y, n.z) >= 0) offer(n, m, UP, T_UP);
        }
        if (n.kind == CLING) {
            Node m = node(n.x, n.y - 1, n.z);
            if (m != null && m.kind != FLOAT) offer(n, m, DOWN, T_DOWN);
        }
    }

    /** The one place a step to a side leads to: up a block, level, or down as far as a fall may go. */
    private void side(Node n, int dx, int dz) {
        int tx = n.x + dx, tz = n.z + dz;
        int down = (int) Math.ceil(Math.max(maxFall, 12D)) + 1;
        for (int ty = n.y + 1; ty >= n.y - down; ty--) {
            Node m = node(tx, ty, tz);
            if (m == null) {
                if (ty <= n.y && !t.bodyFree(tx, ty, tz)) return; // a wall, or a floor there is no standing on
                continue;
            }
            if (move(n, m) || ty <= n.y) return;
        }
    }

    /** Out of a hollow block, over its rim: a jump on the spot, across, and down on the other side. */
    private boolean out(Node n, Node m) {
        double top = 0D;
        for (int d = 0; d < 4; d++) if (Terrain.wallX(d) == m.x - n.x && Terrain.wallZ(d) == m.z - n.z) top = Math.max(n.rim[d], m.feet);
        if (top <= 0D || m.kind == CLING || top - n.feet > 1.2D || top - m.feet > maxFall + EPS) return false;
        double ax = Math.min(n.x, m.x) + 0.5D - Terrain.HALF, az = Math.min(n.z, m.z) + 0.5D - Terrain.HALF;
        double bx = Math.max(n.x, m.x) + 0.5D + Terrain.HALF, bz = Math.max(n.z, m.z) + 0.5D + Terrain.HALF;
        double mx = m.x + 0.5D, mz = m.z + 0.5D;
        t.sawDoor = false;
        if (!t.free(n.x + 0.5D - Terrain.HALF, n.feet, n.z + 0.5D - Terrain.HALF, n.x + 0.5D + Terrain.HALF, top + Terrain.HEIGHT, n.z + 0.5D + Terrain.HALF)) return false;
        if (!t.free(ax, top, az, bx, top + Terrain.HEIGHT, bz) || !t.free(mx - Terrain.HALF, m.feet, mz - Terrain.HALF, mx + Terrain.HALF, top + Terrain.HEIGHT, mz + Terrain.HALF)) return false;
        if (t.sawDoor || t.any(Terrain.HAZARD, ax, Math.min(n.feet, m.feet), az, bx, top + Terrain.HEIGHT, bz)) return false;
        if (m.kind == STAND && t.under(m.x, m.feet, m.z).is(Terrain.TENDER)) return false;
        offer(n, m, OUT, T_WALK + T_JUMP + 3D);
        return true;
    }

    private boolean move(Node n, Node m) {
        if (m.rim != null) return false;
        double f = n.feet, f2 = m.feet, rise = f2 - f;
        int kind;
        double cost;
        if (rise > 1D + EPS) return false;
        if (rise > 0.5D + EPS) {
            // Up a block: a jump from the ground; off a ladder's top by walking on; out of water by the hop a bank gives.
            if (m.kind != STAND || t.under(m.x, m.feet, m.z).is(Terrain.TENDER)) return false;
            kind = n.kind == STAND ? JUMP : n.kind == FLOAT ? SWIM : WALK;
            cost = (n.kind == FLOAT ? T_SWIM : T_WALK * pace(n)) + T_JUMP;
        } else if (rise >= -0.6D - EPS) {
            if (n.kind == FLOAT || m.kind == FLOAT) {
                kind = SWIM;
                cost = T_SWIM * (m.kind == FLOAT && t.cell(m.x, m.y + 1, m.z).is(Terrain.WATER) ? 3D : 1D); // under water: only when it must
            } else {
                kind = WALK;
                cost = T_WALK * Math.max(pace(n), pace(m)) + (m.kind == CLING ? 2D : 0D);
            }
        } else {
            double fall = -rise;
            boolean soft = m.kind != STAND || water(m);
            if (fall > (soft ? Math.max(maxFall, 12D) : maxFall) + EPS) return false;
            if (m.kind == STAND && t.under(m.x, m.feet, m.z).is(Terrain.TENDER)) return false;
            if (m.kind == FLOAT && t.cell(m.x, m.y + 1, m.z).is(Terrain.WATER)) return false; // onto the surface, not under it
            kind = DROP;
            cost = T_WALK * pace(n) + 3D + 2D * fall + (m.kind == FLOAT ? T_SWIM : 0D);
        }
        // Room for it: to rise where it stands, to cross at the higher of the two, to fall in the column it comes to.
        double top = Math.max(f, f2);
        double ax = Math.min(n.x, m.x) + 0.5D - Terrain.HALF, az = Math.min(n.z, m.z) + 0.5D - Terrain.HALF;
        double bx = Math.max(n.x, m.x) + 0.5D + Terrain.HALF, bz = Math.max(n.z, m.z) + 0.5D + Terrain.HALF;
        t.sawDoor = false;
        if (n.rim != null && rise <= 0.5D + EPS) return out(n, m);
        if (rise > 0.5D + EPS && !t.free(n.x + 0.5D - Terrain.HALF, f, n.z + 0.5D - Terrain.HALF, n.x + 0.5D + Terrain.HALF, f2 + Terrain.HEIGHT, n.z + 0.5D + Terrain.HALF)) return false;
        if (!t.free(ax, top, az, bx, top + Terrain.HEIGHT, bz)) {
            // (Under a bank that hangs over the water a body floats lower: with its head against it, it still swims out.)
            double low = Math.max(n.kind == FLOAT ? n.y : f, m.kind == FLOAT ? m.y : f2);
            if (kind != SWIM || rise > 0.5D + EPS || low >= top || !t.free(ax, low, az, bx, low + Terrain.HEIGHT, bz)) return false;
            top = low;
        }
        if (t.any(Terrain.HAZARD, ax, top, az, bx, top + Terrain.HEIGHT, bz)) return false;
        boolean door = t.sawDoor;
        if (kind == DROP) {
            // (A door stood in at the top is stepped out of and down, as off a house's sill; one in the way of the
            // fall itself is not fallen through.)
            t.sawDoor = false;
            double mx0 = m.x + 0.5D - Terrain.HALF, mz0 = m.z + 0.5D - Terrain.HALF, mx1 = m.x + 0.5D + Terrain.HALF, mz1 = m.z + 0.5D + Terrain.HALF;
            if (!t.free(mx0, m.kind == STAND ? f2 : m.y, mz0, mx1, f, mz1)) return false;
            if (t.any(Terrain.HAZARD, mx0, f2, mz0, mx1, f + Terrain.HEIGHT, mz1)) return false;
            if (t.sawDoor) return false;
        }
        if (door) cost += T_DOOR;
        offer(n, m, kind, cost);
        return true;
    }
}
