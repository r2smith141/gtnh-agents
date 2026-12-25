package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedList;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.concurrent.ConcurrentHashMap;

import net.minecraft.block.Block;
import net.minecraft.block.material.Material;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.Blocks;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.util.AxisAlignedBB;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.world.World;

import com.philipxjm.agents.sight.Sight;

/**
 * Out of a fluid that drags a body down (crude oil): a body's own doing, before whatever it was at. Nobody rises in it,
 * not by swimming and not by the one step up a bank, so a puddle let into the ground holds a body as a pool does. The
 * way out is on the level: to where there is none of it, or into the bank, dug at the height of the feet, and the
 * place left behind shut with a block, so that what ran in after the body dries up. Goes by what has been seen.
 */
final class Mire extends Skill {

    /** What it costs in ticks to wade on by a cell, and to walk one. */
    private static final int WADE = 55, WALK = 6;
    /** What it is worth, in ticks, to keep the head over it. */
    private static final int BREATH = 2000;
    private static final int FAR = 24, TRIES = 14, UP = 8;

    Mire() {
        super("mire");
        drives = true;
        wading = true;
    }

    // ---------------------------------------------------------------------------------------------- which it is

    private static final Map<Block, Boolean> DRAGS = new ConcurrentHashMap<>();

    /** A body that is nobody's: moved by nothing but what the fluid asked does to it. */
    private static final class Probe extends Entity {

        Probe(World w) {
            super(w);
        }

        @Override
        protected void entityInit() {}

        @Override
        protected void readEntityFromNBT(NBTTagCompound tag) {}

        @Override
        protected void writeEntityToNBT(NBTTagCompound tag) {}
    }

    /**
     * Whether a fluid counts as water and yet drags down who is in it. It is asked itself, once for each kind: a body
     * on its way up is given to it, and must still be on its way up after. (Asked for a place under the world, where
     * nothing it may do to its surroundings does anything.)
     */
    static boolean drags(World w, Block b) {
        if (b.getMaterial() != Material.water || b == Blocks.water || b == Blocks.flowing_water) return false;
        Boolean known = DRAGS.get(b);
        if (known == null) {
            known = false;
            try {
                Probe p = new Probe(w);
                p.motionY = 0.1D;
                b.onEntityCollidedWithBlock(w, 0, -64, 0, p);
                known = p.motionY < 0.06D;
            } catch (RuntimeException | LinkageError e) {
                AgentLog.info(Agent.blockName(b) + " does not say what it does to a body in it (" + e + "): taken for water");
            }
            DRAGS.put(b, known);
            if (known) AgentLog.info(Agent.blockName(b) + " drags down who is in it: kept out of");
        }
        return known;
    }

    /** Whether any part of a body is in such a fluid. */
    static boolean in(EntityPlayerMP p) {
        World w = p.worldObj;
        AxisAlignedBB b = p.boundingBox;
        for (int x = Terrain.floor(b.minX + 1e-3D); x <= Terrain.floor(b.maxX - 1e-3D); x++) for (int y = Terrain.floor(b.minY + 1e-3D); y <= Terrain.floor(b.maxY - 1e-3D); y++) for (int z = Terrain.floor(b.minZ + 1e-3D); z <= Terrain.floor(b.maxZ - 1e-3D); z++)
            if (w.blockExists(x, y, z) && drags(w, w.getBlock(x, y, z))) return true;
        return false;
    }

    /** Whether one is known to lie against a cell. */
    static boolean by(World w, int x, int y, int z) {
        for (int f = 0; f < 6; f++) if (bad(w, x + FX[f], y + FY[f], z + FZ[f])) return true;
        return false;
    }

    private static boolean bad(World w, int x, int y, int z) {
        Block b = Sight.block(w, x, y, z);
        return b != null && drags(w, b);
    }

    // ---------------------------------------------------------------------------------------------- out of it

    private static final class Spot {

        final int x, y, z, cost;
        final Spot from;

        Spot(int x, int y, int z, int cost, Spot from) {
            this.x = x;
            this.y = y;
            this.z = z;
            this.cost = cost;
            this.from = from;
        }
    }

    /** The cells to wade through, and the way (a face) the bank is dug at their end; -1 with nothing to dig. */
    private List<Spot> way;
    private int bank = -1;

    @Override
    Map<String, Object> run() throws Exception {
        World w = w();
        int[] was = null;
        for (int tries = 0; tries < TRIES; tries++) {
            if (!in(p())) break;
            sink();
            Sight.near(p());
            int[] c = cell();
            if (!look(c)) return Agent.no("no way out of it is seen");
            boolean there = true;
            Spot last = way.get(way.size() - 1);
            // (The last cells, on a line with the bank, are waded while it is dug: there is breath for little.)
            int upTo = way.size();
            // (Only what has been seen from here is dug from here. The rest is come to first.)
            if (bank >= 0 && seen(last, bank)) while (upTo > 1 && way.size() - upTo < 3 && way.get(upTo - 2).y == last.y && ahead(way.get(upTo - 2), last)) upTo--;
            for (int i = 0; i < upTo && there; i++) there = wade(way.get(i).x, way.get(i).y, way.get(i).z);
            if (!there || bank < 0) continue;
            c = new int[] { last.x, last.y, last.z };
            int nx = c[0] + FX[bank], nz = c[2] + FZ[bank];
            // (The head's cell first: it lets nothing in till the feet's is open too, or less.)
            boolean open = true;
            try {
                for (int up = 1; up >= 0 && open; up--) if (!open(w, nx, c[1] + up, nz)) {
                    a.forward = 1F; // (it looks at what it digs, and so goes to it)
                    open = ok(dig(nx, c[1] + up, nz, false, 4));
                }
            } finally {
                a.forward = 0F;
            }
            if (!open || !wade(nx, c[1], nz)) continue;
            // (What was dug out lies here, and may be all there is to shut the place with.)
            for (int i = 0; i < 15 && Inv.count(p(), fill()) == 0; i++) pause();
            shut(c[0], c[1], c[2]);
            shut(c[0], c[1] + 1, c[2]);
            // (What ran in after the body dries up by and by, now that nothing feeds it.)
            for (int i = 0; i < 200 && in(p()); i++) pause();
        }
        if (in(p())) return Agent.no("still in it");
        up();
        return Agent.yes();
    }

    /** The bank of a pool dug into and shut behind is a hole with no way on: opened up, if the open is near over it. */
    private void up() {
        int[] c = cell();
        Burrow.Goal open = Burrow.open(w());
        if (bank < 0 || w().provider.hasNoSky || open.met(c[0], c[1], c[2]) || Scan.top(w(), c[0], c[2]) - c[1] > UP) return;
        wading = false;
        tunnel(open, "the open", 600);
        wading = true;
    }

    /** Whether the bank by a cell has been seen where it is to be dug. */
    private boolean seen(Spot s, int f) {
        return Sight.block(w(), s.x + FX[f], s.y, s.z + FZ[f]) != null && Sight.block(w(), s.x + FX[f], s.y + 1, s.z + FZ[f]) != null;
    }

    /** Whether a cell lies on the line that leads through the last one into the bank. */
    private boolean ahead(Spot s, Spot last) {
        int dx = last.x - s.x, dz = last.z - s.z;
        return dx * FZ[bank] == dz * FX[bank] && dx * FX[bank] + dz * FZ[bank] >= 0;
    }

    private void shut(int x, int y, int z) {
        if (!bad(w(), x, y, z) || Inv.count(p(), fill()) == 0) return;
        try {
            land();
            if (faceFor(w(), a.eye(), x, y, z, a.reach() - 0.2D) != null) place(x, y, z, fill(), -1);
        } catch (Failed e) {
            // (Not to be shut: the next bank is dug, further from it.)
        }
    }

    /**
     * Down till something bears: a block put under the feet on the way, where one goes down. Who goes in from the edge
     * so stays with the head over it, and has all the breath the digging takes.
     */
    private void sink() {
        // (Asked twice: a body just come in counts as standing still, till it has moved.)
        for (int i = 0, still = 0; i < 100 && (still = settled() ? still + 1 : 0) < 3; i++) {
            EntityPlayerMP p = p();
            if (!under(Terrain.floor(p.posX), Terrain.floor(p.boundingBox.minY + 1e-3D) - 1, Terrain.floor(p.posZ))) pause();
        }
    }

    /** A block put into a cell of it that is to be stood on, from where the body is; false if none goes down there. */
    private boolean under(int x, int y, int z) {
        World w = w();
        EntityPlayerMP p = p();
        if (!bad(w, x, y, z) || Inv.count(p, fill()) == 0 || p.boundingBox.intersectsWith(AxisAlignedBB.getBoundingBox(x, y, z, x + 1D, y + 1D, z + 1D))) return false;
        MovingObjectPosition hit = faceFor(w, a.eye(), x, y, z, a.reach() - 0.2D);
        if (hit == null || !Inv.hold(a, fill())) return false;
        a.look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
        a.sneak = true;
        try {
            Packets.place(a.handler, hit.blockX, hit.blockY, hit.blockZ, hit.sideHit, p.inventory.getCurrentItem(), (float) (hit.hitVec.xCoord - hit.blockX), (float) (hit.hitVec.yCoord - hit.blockY),
                (float) (hit.hitVec.zCoord - hit.blockZ));
            Packets.swing(a.handler);
            pause();
        } finally {
            a.sneak = false;
        }
        Sight.near(p);
        return !bad(w, x, y, z);
    }

    /** To the middle of a cell on the level (or below it: it is sunk to); false if it is not come to. */
    private boolean wade(int x, int y, int z) {
        EntityPlayerMP p = p();
        try {
            for (int i = 0; i < 200; i++) {
                double dx = x + 0.5D - p.posX, dz = z + 0.5D - p.posZ, h = Math.sqrt(dx * dx + dz * dz);
                if (h < 0.18D) {
                    a.forward = 0F;
                    if (p.onGround) return Terrain.floor(p.posY + 0.2D) == y;
                } else {
                    p.rotationYaw = (float) (Math.atan2(-dx, dz) * 180D / Math.PI);
                    p.rotationPitch = 0F;
                    a.forward = h < 0.5D && !in(p) ? 0.4F : 1F;
                }
                a.strafe = 0F;
                a.jump = a.sneak = a.sprint = false;
                pause();
            }
            return false;
        } finally {
            a.forward = 0F;
        }
    }

    /** Whether a body goes into a cell: seen, and nothing in it to stop or to burn it. */
    private static boolean open(World w, int x, int y, int z) {
        Block b = Sight.block(w, x, y, z);
        if (b == null) return false;
        Material m = b.getMaterial();
        return !m.blocksMovement() && m != Material.lava && m != Material.fire && m != Material.portal && m != Material.web;
    }

    /** The cheapest way out from a cell; false if there is none. */
    private boolean look(int[] c) {
        World w = w();
        boolean over = !bad(w, c[0], c[1] + 1, c[2]);
        Map<Long, Integer> best = new HashMap<>();
        PriorityQueue<Spot> q = new PriorityQueue<>((s, t) -> Integer.compare(s.cost, t.cost));
        q.add(new Spot(c[0], c[1], c[2], 0, null));
        Spot end = null;
        int least = Integer.MAX_VALUE;
        bank = -1;
        while (!q.isEmpty()) {
            Spot s = q.poll();
            if (s.cost >= least) break;
            Integer had = best.get(Terrain.key(s.x, s.y, s.z));
            if (had != null && had <= s.cost) continue;
            best.put(Terrain.key(s.x, s.y, s.z), s.cost);
            if (!bad(w, s.x, s.y, s.z) && !bad(w, s.x, s.y + 1, s.z)) {
                end = s;
                bank = -1;
                break;
            }
            for (int f = 2; f < 6; f++) {
                int x = s.x + FX[f], y = s.y, z = s.z + FZ[f];
                if (Math.abs(x - c[0]) > FAR || Math.abs(z - c[2]) > FAR) continue;
                if (open(w, x, y, z) && open(w, x, y + 1, z)) {
                    int cost = s.cost + (bad(w, x, y, z) || bad(w, x, y + 1, z) ? WADE : WALK);
                    int fall = 0;
                    while (fall < 24 && open(w, x, y - 1, z) && (bad(w, x, y - 1, z) || fall < 3)) {
                        y--;
                        fall++;
                    }
                    if (!open(w, x, y - 1, z) && !burns(w, x, y - 1, z)) q.add(new Spot(x, y, z, cost + 10 * fall + (over && fall > 0 && bad(w, x, y + 1, z) ? BREATH : 0), s));
                    continue;
                }
                int dug = dug(x, y, z, f);
                if (dug >= 0 && s.cost + dug + 2 * WADE < least) {
                    least = s.cost + dug + 2 * WADE;
                    end = s;
                    bank = f;
                }
            }
        }
        if (end == null) return false;
        LinkedList<Spot> l = new LinkedList<>();
        for (Spot s = end; s != null; s = s.from) l.addFirst(s);
        way = new ArrayList<>(l);
        return true;
    }

    private static boolean burns(World w, int x, int y, int z) {
        Block b = Sight.block(w, x, y, z);
        return b != null && (b.getMaterial() == Material.lava || b.getMaterial() == Material.fire);
    }

    /** The ticks it takes to dig a place for a body into the bank, come to by a face; -1 if none is to be dug there. */
    private int dug(int x, int y, int z, int f) {
        World w = w();
        int t = 0;
        // (A floor to it: rock, or what nobody has seen.)
        if (open(w, x, y - 1, z)) return -1;
        for (int up = 0; up < 2; up++) {
            if (!open(w, x, y + up, z)) {
                if (Sight.block(w, x, y + up, z) != null && !Burrow.breakable(p(), x, y + up, z)) return -1;
                int one = Sight.block(w, x, y + up, z) == null ? 40 : Inv.best(p(), Sight.block(w, x, y + up, z), Sight.meta(w, x, y + up, z), x, y + up, z)
                    .ticks();
                if (one > 1200) return -1;
                t += one + 10;
            }
            // (And nothing but the way come by lets any fluid into it.)
            for (int g = 0; g < 6; g++) {
                if (g == (f ^ 1) || g == 0 && up == 1 || g == 1 && up == 0) continue;
                Block b = Sight.block(w, x + FX[g], y + up + FY[g], z + FZ[g]);
                if (b != null && b.getMaterial()
                    .isLiquid()) return -1;
            }
        }
        return t;
    }
}
