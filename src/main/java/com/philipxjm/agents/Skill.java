package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.block.BlockFalling;
import net.minecraft.entity.item.EntityItem;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraft.util.AxisAlignedBB;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.util.Vec3;
import net.minecraft.world.World;

/**
 * A routine with the hands a skill is made of: go to where a block can be touched, break it with the best of what is
 * carried, pick up what fell, put a block down. Each is what a player does, by the same clicks.
 */
abstract class Skill extends Routine {

    /** Faces of a block: 0 bottom, 1 top, 2 north (-z), 3 south (+z), 4 west (-x), 5 east (+x); and the way each points. */
    static final int[] FX = { 0, 0, 0, 0, -1, 1 }, FY = { -1, 1, 0, 0, 0, 0 }, FZ = { 0, 0, -1, 1, 0, 0 };

    Skill(String what) {
        super(what);
    }

    /** The order says the player asked for what somebody built to be broken: what it names may be, and nothing else. */
    boolean built;
    /** The one block this order may break though it is part of what somebody built. */
    protected int[] grant;
    /** Set for one who is in a fluid that drags down: it digs its way out though that comes in after it. */
    boolean wading;
    /** Set while a scaffold is raised to put a block from: a pillar may then stand where somebody has built. */
    private boolean raising;

    /** Why a block the order would break is left alone (null if it need not be): built by somebody, and not asked for. */
    protected final String spared(int x, int y, int z) {
        return built ? null : Built.guard(w(), x, y, z);
    }

    /** An order about a place nobody has seen tells nothing of what is there. */
    protected final void mustHaveSeen(int x, int y, int z) {
        if (!Sight.known(w(), x, y, z)) throw new Failed(Agent.unseen(x, y, z));
    }

    protected final EntityPlayerMP p() {
        return a.player;
    }

    protected final World w() {
        return a.player.worldObj;
    }

    protected final void say(String doing) {
        this.doing = doing;
    }

    // ---------------------------------------------------------------------------------------------- going

    /** Walk to a goal. The answer is Navigate's (ok, or why not). */
    protected final Map<String, Object> go(Pathfinder.Goal goal, String words, int ticks, int nodes, boolean nearer) {
        Navigate n = new Navigate(goal, words, 3D, false, ticks);
        n.nodes = nodes;
        n.nearer = nearer;
        return sub(n);
    }

    /**
     * Go to a place far or near: on foot as far as a way goes; from under the ground, where none goes on, first out
     * into the open by breaking a way up; and in the open with the place near and no way to it, through what stands
     * between.
     */
    protected final Map<String, Object> travel(Pathfinder.Goal goal, double gx, Double gy, double gz, String words, int ticks) {
        int end = age + ticks;
        Map<String, Object> r = null;
        Burrow.Goal open = Burrow.open(w());
        List<String> did = new ArrayList<>();
        boolean out = false;
        for (int tries = 0; tries < 10 && age < end; tries++) {
            int[] c = cell();
            boolean shut = false;
            if (out || !open.met(c[0], c[1], c[2])) {
                // In a hole, or just out of one: is there a way on at all from here? (Not a step is walked till
                // there is: the nearest a body gets to the place may be the bottom of the hole.)
                r = go(goal, words, end - age, out ? 60000 : 3000, false);
                if (ok(r) || age >= end) {
                    if (!did.isEmpty()) r.put("did", did);
                    return r;
                }
                Object n = r.get("searched");
                shut = out || n instanceof Number && ((Number) n).intValue() < 2500;
            }
            if (!shut) {
                say("going to " + words);
                r = go(goal, words, end - age, 60000, true);
                if (ok(r) || age >= end) {
                    if (!did.isEmpty()) r.put("did", did);
                    return r;
                }
                did.add("walked as near as " + Agent.r(p().posX) + " " + Agent.r(p().posY) + " " + Agent.r(p().posZ));
            }
            land();
            c = cell();
            Map<String, Object> t;
            if (!out && !open.met(c[0], c[1], c[2])) {
                t = tunnel(open, "the open", end - age);
                out = ok(t);
                if (out) did.add("broke a way out into the open at " + Agent.r(p().posX) + " " + Agent.r(p().posY) + " " + Agent.r(p().posZ));
            } else {
                out = false;
                double dx = gx - p().posX, dz = gz - p().posZ;
                double far = Math.sqrt(dx * dx + dz * dz);
                if (far > 40D) {
                    // Far off, and no way on from here (a wall of rock, a pit all round): a way is broken to the
                    // ground some way on towards the place, and the walk taken up again from there.
                    int wx = Terrain.floor(p().posX + dx * 20D / far), wz = Terrain.floor(p().posZ + dz * 20D / far);
                    int top = Scan.top(w(), wx, wz, c[1]);
                    t = tunnel(Burrow.cell(wx, top > 0 ? top + 1 : Terrain.floor(p().posY), wz), "a way on towards " + words, end - age);
                    if (ok(t)) did.add("broke a way on to " + Agent.r(p().posX) + " " + Agent.r(p().posY) + " " + Agent.r(p().posZ));
                } else {
                    int seen = Scan.top(w(), Terrain.floor(gx), Terrain.floor(gz), c[1]);
                    int ty = gy != null ? Terrain.floor(gy) : seen > 0 ? seen + 1 : c[1];
                    t = tunnel(Burrow.cell(Terrain.floor(gx), ty, Terrain.floor(gz)), words, end - age);
                    if (ok(t)) {
                        Map<String, Object> m = Agent.yes();
                        m.put("arrived", true);
                        return m;
                    }
                }
            }
            if (!ok(t)) {
                // (A way broken part of the way has still brought the body on: from where it now stands the way on
                // foot is looked for again, and may be there. Only a try that moved nothing ends the journey.)
                int[] now = cell();
                if (now[0] != c[0] || now[1] != c[1] || now[2] != c[2]) {
                    did.add("broke a way as near as " + Agent.r(p().posX) + " " + Agent.r(p().posY) + " " + Agent.r(p().posZ));
                    out = false;
                    continue;
                }
                r.put("error", r.get("error") + "; and " + t.get("error"));
                if (!did.isEmpty()) r.put("did", did);
                return r;
            }
        }
        if (r != null && !did.isEmpty()) r.put("did", did);
        return r;
    }

    /** So near a thing to be used, on the level, no way is broken at all: there the ground is a camp's. */
    private static final int CAMP = 24;

    /**
     * Come to a thing that is used where it stands (a chest, a table, a furnace): on foot, and never by breaking a way
     * to it. What keeps a body from it there is mostly another body: the first try anew is for another place to use it
     * from, the next ones wait a little, each body for a time of its own. Only one shut in under the ground, and
     * further off than a camp is wide, breaks its way out into the open, and walks on from there.
     */
    protected final Map<String, Object> visit(Pathfinder.Goal goal, double gx, double gy, double gz, String words, int ticks) {
        int end = age + ticks;
        Burrow.Goal open = Burrow.open(w());
        Map<String, Object> r = null;
        boolean out = false;
        for (int tries = 0; tries < 3 && age < end; tries++) {
            if (tries > 0) {
                say("waiting for a way to " + words + " to come free");
                for (int i = 20 + (p().getEntityId() & 3) * 13; i > 0 && age < end; i--) pause();
            }
            say("going to " + words);
            int[] c = cell();
            boolean shut = false;
            if (!open.met(c[0], c[1], c[2])) {
                // (In a hole not a step is walked till there is a way on: the nearest a body gets may be the bottom of it.)
                r = go(goal, words, end - age, 3000, false);
                if (ok(r)) return r;
                Object n = r.get("searched");
                shut = n instanceof Number && ((Number) n).intValue() < 2500;
            }
            if (!shut && age < end) {
                r = go(goal, words, end - age, 60000, true);
                if (ok(r)) return r;
            }
            land();
            // (No way, tried twice, and nobody about who might move on: a third look finds none either.)
            boolean none = shut || String.valueOf(r.get("error")).startsWith("no way"), vain = tries > 0 && none && standing(gx, gy, gz) == null;
            if (age >= end || out && vain) break;
            if (out || !shut && !vain && tries < 2) continue;
            c = cell();
            double dx = gx - p().posX, dz = gz - p().posZ;
            // (Held up on a way that is there is not shut in.)
            if (!none || open.met(c[0], c[1], c[2]) || dx * dx + dz * dz <= CAMP * CAMP) {
                if (vain) break;
                continue;
            }
            AgentLog.info(a.name + " at " + c[0] + " " + c[1] + " " + c[2] + ": " + r.get("error") + "; a way is broken out into the open");
            Map<String, Object> t = tunnel(open, "the open", end - age);
            if (!ok(t)) {
                r.put("error", r.get("error") + "; nor is there a way out into the open: " + t.get("error"));
                break;
            }
            out = true;
            tries = -1; // (in the open: the walk from its beginning)
        }
        if (r == null) r = Agent.no("out of time on the way to " + words);
        String by = standing(gx, gy, gz);
        if (by != null) r.put("error", r.get("error") + "; by it " + by);
        AgentLog.info(a.name + " at " + Agent.r(p().posX) + " " + Agent.r(p().posY) + " " + Agent.r(p().posZ) + " did not come to " + words + ": " + r.get("error"));
        return r;
    }

    /** Who stands within an arm of a place, as far as this body knows, and where; null: nobody. */
    private String standing(double x, double y, double z) {
        List<String> who = new ArrayList<>();
        for (Object o : w().playerEntities) {
            net.minecraft.entity.player.EntityPlayer q = (net.minecraft.entity.player.EntityPlayer) o;
            if (q == p() || q.isDead || q.getDistanceSq(x, y, z) > 16D || !Agent.aware(p(), q)) continue;
            who.add(q.getCommandSenderName() + " at " + Terrain.floor(q.posX) + " " + Terrain.floor(q.boundingBox.minY + 0.01D) + " " + Terrain.floor(q.posZ));
        }
        return who.isEmpty() ? null : (who.size() == 1 ? "stands " : "stand ") + String.join(", ", who);
    }

    /**
     * Whether a body is caught when a block is taken from under it: something firm, or water, within so many blocks
     * below, and nothing that burns on the way down. (An ore in the roof of a cavern has thirty blocks of air and a
     * lake of lava under it: broken by one standing on it, it was that one's end.) What nobody has seen is no
     * ground to land on: under the last block of the rock there may be an old shaft, or a cave.
     */
    static boolean caught(World w, int x, int y, int z, int within) {
        for (int k = 1; k <= within; k++) {
            if (y - k < 0) return false;
            Block b = Sight.block(w, x, y - k, z);
            if (b == null) return false;
            net.minecraft.block.material.Material m = b.getMaterial();
            if (m == net.minecraft.block.material.Material.lava || m == net.minecraft.block.material.Material.fire || Mire.drags(w, b)) return false;
            if (m == net.minecraft.block.material.Material.water || firm(w, x, y - k, z)) return true;
        }
        return false;
    }

    /**
     * Whether the body stands on a block and on nothing else: its feet on the top of what the block is to a body (a
     * whole block under the feet, or a thin one in the feet's own cell: a cloud of the Nether holds a body up on a
     * sixteenth of itself), and no other block under any part of it.
     */
    protected final boolean on(int x, int y, int z) {
        return on(p(), x, y, z);
    }

    private static boolean on(net.minecraft.entity.player.EntityPlayer q, int x, int y, int z) {
        World w = q.worldObj;
        AxisAlignedBB b = q.boundingBox;
        boolean held = false;
        for (int cx = Terrain.floor(b.minX + 1e-3D); cx <= Terrain.floor(b.maxX - 1e-3D); cx++) for (int cz = Terrain.floor(b.minZ + 1e-3D); cz <= Terrain.floor(b.maxZ - 1e-3D); cz++)
            for (int cy = Terrain.floor(b.minY - 0.5D); cy <= Terrain.floor(b.minY + 0.01D); cy++) {
                AxisAlignedBB box = w.getBlock(cx, cy, cz).getCollisionBoundingBoxFromPool(w, cx, cy, cz);
                if (box == null || !(b.maxX > box.minX && b.minX < box.maxX && b.maxZ > box.minZ && b.minZ < box.maxZ) || Math.abs(b.minY - box.maxY) >= 0.05D) continue;
                if (cx == x && cy == y && cz == z) held = true;
                else return false;
            }
        return held;
    }

    /**
     * Whose fall it would be to break a block: the agent's own, or another's who stands on it, with no ground seen
     * under it to land on; null if nobody's. Who stands on sand or gravel stands on what that lies on, too: it comes
     * down when that is taken away, and what hangs over open air comes down at a touch beside it.
     */
    static String felled(EntityPlayerMP me, int x, int y, int z, int bear) {
        World w = me.worldObj;
        for (Object o : w.playerEntities) {
            net.minecraft.entity.player.EntityPlayer q = (net.minecraft.entity.player.EntityPlayer) o;
            if (q.isDead || q.capabilities.isFlying || Math.abs(q.posX - x - 0.5D) > 2.5D || Math.abs(q.posZ - z - 0.5D) > 2.5D || q.boundingBox.minY < y - 1 || q.boundingBox.minY > y + 16) continue;
            String who = q == me ? "the agent stands" : q.getCommandSenderName() + " stands";
            // (Its own fall as deep as the way that is dug has it; another's no deeper than does not hurt.)
            int within = q == me ? bear : 3;
            if (on(q, x, y, z) || q != me && over(q, x, y, z)) {
                if (!lands(q, x, y, z, within)) return who;
                continue;
            }
            int sx = Terrain.floor(q.posX), sy = Terrain.floor(q.boundingBox.minY - 0.05D), sz = Terrain.floor(q.posZ);
            if (!(Sight.block(w, sx, sy, sz) instanceof BlockFalling) || !on(q, sx, sy, sz)) continue;
            boolean beside = false;
            int low = sy;
            while (true) {
                beside |= Math.abs(sx - x) + Math.abs(low - y) + Math.abs(sz - z) == 1;
                if (!(Sight.block(w, sx, low - 1, sz) instanceof BlockFalling)) break;
                low--;
            }
            Block base = Sight.block(w, sx, low - 1, sz);
            boolean under = sx == x && sz == z && y < sy && y >= low - 1, hangs = beside && base != null && lets(base);
            if ((under || hangs) && !(caught(w, sx, under ? y : low, sz, within) && lands(q, sx, under ? y : low, sz, within))) return who;
        }
        return null;
    }

    /**
     * Whether a body is caught wherever it may come down when a block at a height is taken from under it: a body that
     * leans out from the edge of the block comes down beside it, in the shaft it leans over.
     */
    private static boolean lands(net.minecraft.entity.player.EntityPlayer q, int x, int y, int z, int within) {
        if (!caught(q.worldObj, x, y, z, within)) return false;
        AxisAlignedBB b = q.boundingBox;
        for (int cx = Terrain.floor(b.minX + 1e-3D); cx <= Terrain.floor(b.maxX - 1e-3D); cx++) for (int cz = Terrain.floor(b.minZ + 1e-3D); cz <= Terrain.floor(b.maxZ - 1e-3D); cz++)
            if (!firm(q.worldObj, cx, y, cz) && !caught(q.worldObj, cx, y, cz, within)) return false;
        return true;
    }

    /** Whether a body in the middle of a jump or a drop comes down on a block. */
    private static boolean over(net.minecraft.entity.player.EntityPlayer q, int x, int y, int z) {
        AxisAlignedBB b = q.boundingBox;
        if (q.onGround || q.isInWater() || b.minY < y + 0.5D || b.minY > y + 6D || b.maxX <= x || b.minX >= x + 1 || b.maxZ <= z || b.minZ >= z + 1) return false;
        for (int k = y + 1; k <= Terrain.floor(b.minY - 0.01D); k++) if (firm(q.worldObj, x, k, z)) return false;
        return true;
    }

    /** Whether nothing rests on what was last seen in a cell. */
    private static boolean lets(Block b) {
        return b.getMaterial() == net.minecraft.block.material.Material.air || b.getMaterial().isLiquid() || b.getMaterial() == net.minecraft.block.material.Material.fire;
    }

    /** Come to where a block can be touched, if it cannot be from here. */
    protected final Map<String, Object> reach(int x, int y, int z, int ticks, int nodes) {
        return reach(x, y, z, ticks, nodes, false);
    }

    /** The same; with 'beside', not to on top of it. */
    protected final Map<String, Object> reach(int x, int y, int z, int ticks, int nodes, boolean beside) {
        if (Agent.sight(w(), a.eye(), x, y, z, a.reach(), -1, null) != null && settled() && !(beside && on(x, y, z))) return Agent.yes();
        Map<String, Object> r = go(Pathfinder.reach(p(), x, y, z, beside), "within reach of the block at " + x + " " + y + " " + z, ticks, nodes, false);
        if (ok(r) && Agent.sight(w(), a.eye(), x, y, z, a.reach(), -1, null) == null) {
            // The place was chosen for the sight from its middle: a body come to rest off the middle may not see.
            int[] c = cell();
            sub(new Tasks.Walk(c[0] + 0.5D, c[2] + 0.5D, 0.1D, false, 40));
            land();
        }
        return r;
    }

    /**
     * Off an edge: a body at rest on the rim of a block, its middle over nothing, steps onto the block (its cell is
     * then one a body stands in, and a way can be reckoned from it).
     */
    protected final void foot() {
        land();
        EntityPlayerMP p = p();
        World w = w();
        int[] c = cell();
        if (!p.onGround || firm(w, c[0], c[1] - 1, c[2])) return;
        int bx = 0, bz = 0;
        double least = Double.MAX_VALUE;
        for (int dx = -1; dx <= 1; dx++) for (int dz = -1; dz <= 1; dz++) {
            int x = c[0] + dx, z = c[2] + dz;
            if (!firm(w, x, c[1] - 1, z) || firm(w, x, c[1], z) || firm(w, x, c[1] + 1, z)) continue;
            double ox = x + 0.5D - p.posX, oz = z + 0.5D - p.posZ, d = ox * ox + oz * oz;
            if (d < least) {
                least = d;
                bx = dx;
                bz = dz;
            }
        }
        if (least == Double.MAX_VALUE) return;
        sub(new Tasks.Walk(c[0] + bx + 0.5D, c[2] + bz + 0.5D, 0.12D, false, 40));
        land();
    }

    /** To the middle of the cell the body stands in: of the one that holds it, if it leans out over another. */
    private void centre() {
        foot();
        int[] c = cell();
        if (firm(w(), c[0], c[1] - 1, c[2]) || firm(w(), c[0], c[1], c[2])) sub(new Tasks.Walk(c[0] + 0.5D, c[2] + 0.5D, 0.12D, false, 40));
    }

    static boolean firm(World w, int x, int y, int z) {
        Block b = w.getBlock(x, y, z);
        return !b.isAir(w, x, y, z) && b.getCollisionBoundingBoxFromPool(w, x, y, z) != null;
    }

    protected final boolean settled() {
        EntityPlayerMP p = p();
        return (p.onGround || p.isOnLadder()) && Math.abs(p.motionX) + Math.abs(p.motionZ) < 0.05D;
    }

    // ---------------------------------------------------------------------------------------------- breaking

    /**
     * Break a block within reach with the best of what is carried. With 'drops' asked for, a block that would break
     * into nothing (stone by a hand) is not broken. Sand and gravel that fall into the place are broken too, up to
     * 'falls' of them. A block with lava against it is left standing: broken, it lets the lava out on whoever broke
     * it (and in the Nether, where an ore as often as not has lava behind it, the lava runs fast).
     */
    protected final Map<String, Object> dig(int x, int y, int z, boolean drops, int falls) {
        World w = w();
        Map<String, Object> r = null;
        for (int i = 0; i <= falls; i++) {
            Block b = w.getBlock(x, y, z);
            if (b.isAir(w, x, y, z) || b.getMaterial()
                .isLiquid()) break;
            if (i > 0 && !(b instanceof BlockFalling)) break;
            // (Nor the block somebody stands on, with no ground seen under it to land on.)
            String felled = felled(p(), x, y, z, a.bear);
            if (felled != null) return r != null ? r : Agent.no(felled + " on the " + Agent.blockName(b) + " at " + x + " " + y + " " + z + ", and no ground near has been seen under it: it is left standing (from beside it, with nobody on it, it can be broken)");
            if (Burrow.lavaBy(w, x, y, z)) return r != null ? r : Agent.no("lava lies against the " + Agent.blockName(b) + " at " + x + " " + y + " " + z + ": it is left standing (broken, it would let the lava out)");
            if (!wading && Mire.by(w, x, y, z)) return r != null ? r : Agent.no("oil, or the like of it, lies against the " + Agent.blockName(b) + " at " + x + " " + y + " " + z + ": it is left standing (broken, it would let it out, and nobody swims in that)");
            // (Held under water, or sinking, it is the fastest; else the good pick is spared.)
            Inv.Tool tool = adrift() || p().isInsideOfMaterial(net.minecraft.block.material.Material.water) ? Inv.best(p(), x, y, z) : Inv.fit(p(), x, y, z, worn);
            if (drops && !tool.harvests) throw new Failed(
                "nothing carried gets the drops of " + Agent.blockName(b) + " at " + x + " " + y + " " + z + " (it wants a " + b.getHarvestTool(w.getBlockMetadata(x, y, z)) + " of level "
                    + b.getHarvestLevel(w.getBlockMetadata(x, y, z)) + ")");
            if (tool.ticks() > 1200) throw new Failed(Agent.blockName(b) + " at " + x + " " + y + " " + z + " would take " + tool.ticks() + " ticks to break with what is carried");
            if (tool.slot >= 0) Inv.hold(a, tool.slot);
            r = sub(new Tasks.Dig(x, y, z, 1200, grant != null && grant[0] == x && grant[1] == y && grant[2] == z));
            if (!ok(r)) return r;
            spot(x + 0.5D, y + 0.5D, z + 0.5D, 2D); // (what falls out of it is seen as it falls)
            // (What stood on it comes down over the next ticks. And what was behind it is seen now.)
            pause(3);
            Sight.near(p());
            if (w.getBlock(x, y + 1, z) instanceof BlockFalling || !w.getEntitiesWithinAABB(net.minecraft.entity.item.EntityFallingBlock.class, AxisAlignedBB.getBoundingBox(x, y, z, x + 1, y + 3, z + 1))
                .isEmpty()) pause(12);
        }
        if (r != null && molten(x, y, z)) dam(x, y, z);
        return r != null ? r : Agent.yes();
    }

    /** A tool with no more uses left than this is spared where a better one is carried. */
    protected int worn = Inv.WORN;

    /** Whether there is lava in an opened cell, or against it, as far as is seen. */
    private boolean molten(int x, int y, int z) {
        Block b = w().getBlock(x, y, z);
        return b.getMaterial() == net.minecraft.block.material.Material.lava || gives(w(), x, y, z) && Burrow.lavaBy(w(), x, y, z);
    }

    /**
     * Shut a hole again that turned out to have lava behind it (nobody knows before the block is out): with what is
     * carried to fill with, from where the body stands, before the lava has run in. Whether it is shut.
     */
    private boolean dam(int x, int y, int z) {
        if (Inv.count(p(), fill()) == 0 || inCell(x, y, z) || faceFor(w(), a.eye(), x, y, z, a.reach() - 0.2D) == null) return false;
        say("lava behind the block at " + x + " " + y + " " + z + ": shutting the hole");
        try {
            put(x, y, z, fill(), -1, null);
        } catch (Failed f) {
            return false;
        }
        Sight.near(p());
        return !molten(x, y, z);
    }

    // ---------------------------------------------------------------------------------------------- picking up

    /** A dropped thing as it was when it was last seen. What becomes of it out of sight nobody knows till its place is looked at. */
    private static final class Dropped {

        final EntityItem item;
        ItemStack stack;
        double x, y, z;
        /** It lay still. */
        boolean still;

        Dropped(EntityItem item) {
            this.item = item;
        }
    }

    /** The dropped things seen in this order's course, by their entity ids: one that rolls out of sight is looked for where it was seen last. */
    private final java.util.Map<Integer, Dropped> spotted = new java.util.HashMap<>();

    private boolean visible(EntityItem e) {
        return !e.isDead && e.getEntityItem() != null && (within(e) || p().canEntityBeSeen(e));
    }

    /** Look for dropped things about a point: only those in sight now, or at the body, are found out; and those whose place was come to and is empty are given up. */
    private void spot(double x, double y, double z, double range) {
        for (Object o : w().getEntitiesWithinAABB(EntityItem.class, AxisAlignedBB.getBoundingBox(x - range, y - range - 12D, z - range, x + range, y + range, z + range))) {
            EntityItem e = (EntityItem) o;
            if (!visible(e) || Drops.anothers(e, p())) continue;
            Dropped d = spotted.computeIfAbsent(e.getEntityId(), k -> new Dropped(e));
            d.stack = e.getEntityItem().copy();
            d.x = e.posX;
            d.y = e.posY;
            d.z = e.posZ;
            d.still = e.onGround;
        }
        spotted.values().removeIf(d -> !visible(d.item) && !a.took.contains(d.item.getEntityId()) && bare(lies(d)));
    }

    /** Whether the body has come to the place where a thing should lie, and sees it (and so sees that it is empty, if the thing itself is not in sight). */
    private boolean bare(double[] at) {
        double far = p().getDistanceSq(at[0], at[1], at[2]);
        if (far < 1D || far > 6.25D) return far < 1D;
        Vec3 eye = a.eye();
        return w().rayTraceBlocks(eye, Vec3.createVectorHelper(at[0], at[1] + 0.2D, at[2])) == null;
    }

    /** Where a dropped thing should lie, going by where it was seen last and by what is known to be under that. */
    private double[] lies(Dropped d) {
        double[] at = { d.x, d.y, d.z };
        if (d.still) return at;
        int x = Terrain.floor(at[0]), y = Terrain.floor(at[1]), z = Terrain.floor(at[2]);
        at[1] = y;
        for (int n = 0; n < 40; n++) {
            Block under = Sight.block(w(), x, y - 1 - n, z);
            if (under == null || under.getMaterial().blocksMovement() || under.getMaterial().isLiquid()) break;
            at[1] = y - 1 - n;
        }
        return at;
    }

    /**
     * Pick up the items lying within a range of a point, or fallen from there (those the words name; all with null)
     * that were seen: each walked to, the nearest first. The number picked up.
     */
    protected final int collect(double x, double y, double z, double range, Spec only, int ticks) {
        int got = 0, end = age + ticks;
        List<Integer> skip = new ArrayList<>();
        a.took.clear();
        // (Thrown out of a broken block, an item is a few ticks landing.)
        pause(4);
        while (age < end) {
            EntityPlayerMP p = p();
            List<Dropped> items = new ArrayList<>();
            // (Those it took up, on its way past them too.)
            for (int id : a.took) {
                Dropped d = spotted.remove(id);
                if (d != null && (only == null || only.matches(d.stack))) got++;
            }
            a.took.clear();
            spot(x, y, z, range);
            for (Dropped d : spotted.values()) {
                if (skip.contains(d.item.getEntityId()) || Math.abs(d.x - x) > range || Math.abs(d.z - z) > range || d.y > y + range || d.y < y - range - 12D) continue;
                if (only != null && !only.matches(d.stack)) continue;
                if (Inv.room(p, d.stack) <= 0) continue;
                items.add(d);
            }
            if (items.isEmpty()) break;
            items.sort(Comparator.comparingDouble(d -> p.getDistanceSq(d.x, d.y, d.z)));
            Dropped d = items.get(0);
            EntityItem e = d.item;
            int id = e.getEntityId(), before = d.stack.stackSize;
            say("picking up " + Spec.label(d.stack));
            // (Still falling: where it comes to rest is where it is gone for, not the air it is passing through.)
            for (int i = 0; i < 80 && visible(e) && !e.onGround && (i < 12 || Math.abs(e.motionY) > 0.01D); i++) { // (at the top of its hop, too, it hangs still)
                pause();
                spot(x, y, z, range);
            }
            if (!within(e)) {
                double[] at = lies(d);
                double sx = d.x, sy = d.y, sz = d.z;
                Map<String, Object> r = go(Pathfinder.near(at[0], at[1], at[2], 0.9D), "the item at " + Agent.r(at[0]) + " " + Agent.r(at[1]) + " " + Agent.r(at[2]), 400, 4000, false);
                spot(x, y, z, range);
                // (No way on foot: from the top of a pillar, down through it. What fell down a shaft or into a cave is left
                // there: a way is dug for it no further than an arm or two, but from a pillar of one's own.)
                at = lies(d);
                int[] c = cell();
                int far = Math.abs(Terrain.floor(at[0]) - c[0]) + Math.abs(Terrain.floor(at[1] + 0.2D) - c[1]) + Math.abs(Terrain.floor(at[2]) - c[2]);
                boolean aloft = false;
                for (int[] b : raised) aloft |= b[0] == c[0] && b[1] == c[1] - 1 && b[2] == c[2];
                if (!ok(r) && !within(e) && spotted.containsKey(id) && (far <= 5 || aloft)) {
                    looks = 6000;
                    try {
                        r = tunnel(Burrow.cell(Terrain.floor(at[0]), Terrain.floor(at[1] + 0.2D), Terrain.floor(at[2])), "the item", 600);
                    } finally {
                        looks = 40000;
                    }
                    spot(x, y, z, range);
                }
                if (!within(e)) {
                    // (Not there any more: gone after again if it is seen from here, elsewhere than before.)
                    if (Math.abs(d.x - sx) + Math.abs(d.y - sy) + Math.abs(d.z - sz) < 0.5D) skip.add(id);
                    continue;
                }
            }
            // In reach of it: it is taken when its delay runs out.
            for (int i = 0; i < 50 && !a.took.contains(id) && !e.isDead && e.getEntityItem() != null && e.getEntityItem().stackSize == before; i++) pause();
            if (!a.took.contains(id)) {
                spotted.remove(id);
                if (!e.isDead) skip.add(id);
            }
        }
        for (int id : a.took) {
            Dropped d = spotted.remove(id);
            if (d != null && (only == null || only.matches(d.stack))) got++;
        }
        return got;
    }

    /** Whether an item is where the body takes it up of itself. */
    private boolean within(EntityItem e) {
        return p().boundingBox.expand(0.9D, 0.4D, 0.9D)
            .intersectsWith(e.boundingBox);
    }

    // ---------------------------------------------------------------------------------------------- putting down

    /** Whether a block can be put where another is: air, water, grass and the like give way. */
    protected static boolean gives(World w, int x, int y, int z) {
        Block b = w.getBlock(x, y, z);
        return b.isAir(w, x, y, z) || b.isReplaceable(w, x, y, z);
    }

    /** From an eye: the face of a neighbour of a cell that a block for the cell can be clicked onto. */
    static MovingObjectPosition faceFor(World w, Vec3 eye, int x, int y, int z, double reach) {
        return faceFor(w, eye, x, y, z, reach, null);
    }

    /** The same for an eye at a place its body ('self') only thinks of going to. */
    static MovingObjectPosition faceFor(World w, Vec3 eye, int x, int y, int z, double reach, net.minecraft.entity.Entity self) {
        for (int f = 0; f < 6; f++) {
            // The neighbour on the side opposite to the face clicked: its face f looks into the cell.
            int nx = x - FX[f], ny = y - FY[f], nz = z - FZ[f];
            if (ny < 0 || ny > 255 || self == null && !w.blockExists(nx, ny, nz)) continue;
            // (From where the body is not yet, by what has been seen.)
            Block nb = self == null ? w.getBlock(nx, ny, nz) : Sight.block(w, nx, ny, nz);
            if (nb == null) continue;
            if (nb.getMaterial() == net.minecraft.block.material.Material.air || nb.getMaterial()
                .isLiquid() || (self == null || Sight.fresh(w, nx, ny, nz) ? nb.isAir(w, nx, ny, nz) || nb.isReplaceable(w, nx, ny, nz) : nb.getMaterial().isReplaceable())) continue;
            MovingObjectPosition hit = Agent.sight(w, eye, nx, ny, nz, reach, f, null, self);
            if (hit != null) return hit;
        }
        return null;
    }

    /** Where a body can put a block into a cell: not in the cell, and with a face to click in sight. */
    static Pathfinder.Goal placing(final EntityPlayerMP p, final int x, final int y, final int z) {
        return new Pathfinder.Goal() {

            private double far(Pathfinder.Node n) {
                double dx = n.x - x, dy = n.feet + Terrain.EYE - (y + 0.5D), dz = n.z - z;
                return Math.sqrt(dx * dx + dy * dy + dz * dz);
            }

            @Override
            public boolean met(Pathfinder.Node n) {
                if (far(n) > 4.5D) return false;
                if (n.x == x && n.z == z && n.feet < y + 1 && n.feet + Terrain.HEIGHT > y) return false;
                for (Object o : p.worldObj.playerEntities) {
                    net.minecraft.entity.player.EntityPlayer q = (net.minecraft.entity.player.EntityPlayer) o;
                    if (q != p && Terrain.floor(q.posX) == n.x && Terrain.floor(q.posZ) == n.z && Math.abs(q.posY - n.feet) < 2D && Agent.aware(p, q)) return false;
                }
                // (In sight from the middle of the place and a little off it each way, as for a block to be touched.)
                for (double[] o : Pathfinder.OFF) if (faceFor(p.worldObj, Vec3.createVectorHelper(n.x + 0.5D + o[0], n.feet + Terrain.EYE, n.z + 0.5D + o[1]), x, y, z, 4.2D, p) == null) return false;
                return true;
            }

            @Override
            public double left(Pathfinder.Node n) {
                return Math.max(0D, far(n) - 3.5D) * Pathfinder.T_WALK;
            }
        };
    }

    /**
     * Put the block in an inventory slot into a cell: walked to where a face of a neighbour is in sight, the block
     * brought to hand, the face clicked (crouching, so that a chest or a machine clicked on is not opened instead).
     */
    protected final Map<String, Object> place(int x, int y, int z, Spec what, int side) {
        return place(x, y, z, what, side, null);
    }

    /** The same from a cell to stand in (what faces the one who puts it down, a machine, then faces that way). */
    protected final Map<String, Object> place(int x, int y, int z, Spec what, int side, int[] from) {
        int mark = raised.size();
        try {
            return put(x, y, z, what, side, from);
        } finally {
            // (No more water trodden, however it ended: refused, or called off in the middle.)
            if (stay) a.jump = false;
            if (raised.size() > mark) takeDown(mark);
        }
    }

    /** `place` only from where the agent stands: no step is taken, nothing is dug and no scaffold built for it. */
    protected boolean stay;

    private boolean afloat() {
        EntityPlayerMP p = p();
        return p.isInWater() && !p.onGround && !p.isOnLadder() && !p.handleLavaMovement();
    }

    /** On its feet and at rest; with 'stay' also afloat and nearly still (a current takes a swimmer along by 0.07 a tick, and it sinks by 0.1). */
    private boolean steady() {
        EntityPlayerMP p = p();
        return settled() || stay && afloat() && Math.abs(p.motionX) + Math.abs(p.motionZ) < 0.05D && Math.abs(p.motionY) < 0.15D;
    }

    /** So many ticks. With 'stay' a swimmer treads water meanwhile, or it would sink out of its cell, or rise out of it. */
    private void hold(int ticks, int[] c) {
        for (int i = 0; i < ticks; i++) {
            if (stay) a.jump = afloat() && p().posY < c[1] + 0.3D;
            pause();
        }
    }

    /** With 'stay': still in that cell, and at rest. Else nothing is put (a current took it along, and it would come back by digging). */
    private void mustStay(int[] c) {
        int[] now = cell();
        if (now[0] != c[0] || now[1] != c[1] || now[2] != c[2] || !steady())
            throw new Failed("the agent does not stand in the cell at " + c[0] + " " + c[1] + " " + c[2] + " but at " + now[0] + " " + now[1] + " " + now[2] + (steady() ? "" : ", moving or with nothing under its feet") + ": nothing was put");
    }

    private Map<String, Object> put(int x, int y, int z, Spec what, int side, int[] from) {
        World w = w();
        if (Inv.slot(p(), what) < 0) throw new Failed("no " + what + " is carried");
        mustHaveSeen(x, y, z);
        if (stay && from == null) from = cell();
        if (stay) mustStay(from);
        // A flower, a sapling, a mushroom in the cell: what a player sweeps away with a hand before building there
        // (nothing of somebody's garden, and nothing that holds anything).
        if (!stay && !gives(w, x, y, z) && w.getBlock(x, y, z)
            .getCollisionBoundingBoxFromPool(w, x, y, z) == null
            && !w.getBlock(x, y, z)
                .getMaterial()
                .isLiquid()
            && w.getTileEntity(x, y, z) == null
            && spared(x, y, z) == null) {
            Map<String, Object> r = reach(x, y, z, 600, 6000);
            if (ok(r)) r = dig(x, y, z, false, 0);
            if (!ok(r)) return r;
            pause(2);
        }
        if (!gives(w, x, y, z)) throw new Failed("there is " + Agent.blockName(w.getBlock(x, y, z)) + " at " + x + " " + y + " " + z + " already");
        MovingObjectPosition hit = side < 0 && from == null && settled() && !inCell(x, y, z) ? faceFor(w, a.eye(), x, y, z, a.reach() - 0.2D) : null;
        if (from != null) {
            int[] c = cell();
            if (c[0] != from[0] || c[1] != from[1] || c[2] != from[2] || !steady()) {
                Map<String, Object> r = travel(Pathfinder.near(from[0] + 0.5D, (double) from[1], from[2] + 0.5D, 0.3D), from[0] + 0.5D, (double) from[1], from[2] + 0.5D, "the cell at " + from[0] + " " + from[1] + " " + from[2], 1200);
                if (!ok(r)) return r;
                land();
            }
            hit = side < 0 ? faceFor(w, a.eye(), x, y, z, a.reach()) : Agent.sight(w, a.eye(), x - FX[side], y - FY[side], z - FZ[side], a.reach(), side, null);
            if (hit == null) throw new Failed("no face to put a block on at " + x + " " + y + " " + z + " is in sight from " + from[0] + " " + from[1] + " " + from[2]);
            a.look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
            hold(4, from);
        } else if (hit == null && side < 0) {
            Map<String, Object> r = go(placing(p(), x, y, z), "where a block can be put at " + x + " " + y + " " + z, 1200, 12000, false);
            if (!ok(r)) {
                // No stand for it on foot: a scaffold, built up of what is carried to spare to where a face comes in
                // sight (and taken down again when the block is put).
                if (Inv.count(p(), fill()) == 0) {
                    r.put("error", r.get("error") + "; and nothing to build a scaffold of is carried (" + fill() + ")");
                    return r;
                }
                raising = true;
                Map<String, Object> t;
                try {
                    t = tunnel(scaffold(w, x, y, z, a.reach(), p()), "where a block can be put at " + x + " " + y + " " + z, 1200);
                } finally {
                    raising = false;
                }
                if (!ok(t)) return t;
            }
            land();
            hit = faceFor(w, a.eye(), x, y, z, a.reach());
        } else if (side >= 0) {
            int nx = x - FX[side], ny = y - FY[side], nz = z - FZ[side];
            Map<String, Object> r = reach(nx, ny, nz, 1200, 12000);
            if (!ok(r)) return r;
            hit = Agent.sight(w, a.eye(), nx, ny, nz, a.reach(), side, null);
        }
        if (hit == null) throw new Failed("no face to put a block on at " + x + " " + y + " " + z + " is in sight");
        if (inCell(x, y, z)) throw new Failed("the agent stands where the block would go");
        if (!Inv.hold(a, what)) throw new Failed("no " + what + " is carried");
        a.sneak = true;
        try {
            hold(2, from);
            if (stay) {
                mustStay(from);
                // (Afloat its eyes have moved since it looked.)
                hit = side < 0 ? faceFor(w, a.eye(), x, y, z, a.reach()) : Agent.sight(w, a.eye(), x - FX[side], y - FY[side], z - FZ[side], a.reach(), side, null);
                if (hit == null) throw new Failed("no face to put a block on at " + x + " " + y + " " + z + " is in sight any more");
            }
            a.look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
            Packets.place(a.handler, hit.blockX, hit.blockY, hit.blockZ, hit.sideHit, p().inventory.getCurrentItem(), (float) (hit.hitVec.xCoord - hit.blockX), (float) (hit.hitVec.yCoord - hit.blockY),
                (float) (hit.hitVec.zCoord - hit.blockZ));
            Packets.swing(a.handler);
            pause();
        } finally {
            a.sneak = false;
        }
        if (gives(w, x, y, z)) throw new Failed("the block did not go down at " + x + " " + y + " " + z + " (something in the way, or the place is protected)");
        Map<String, Object> m = Agent.yes();
        m.put("placed", Agent.blockName(w.getBlock(x, y, z)));
        m.put("at", new int[] { x, y, z });
        return m;
    }

    // ---------------------------------------------------------------------------------------------- digging a way

    private static Spec fill;

    /**
     * How much a food would fill him now. The pack makes less of what was eaten often of late, and slower to eat, and shows a player so on
     * the item: AppleCore knows. Without it, what the item says of itself.
     */
    private static int fills(ItemStack st, EntityPlayerMP p) {
        try {
            Object known = Class.forName("squeek.applecore.api.AppleCoreAPI").getField("accessor").get(null);
            Object v = Class.forName("squeek.applecore.api.IAppleCoreAccessor").getMethod("getFoodValuesForPlayer", ItemStack.class, net.minecraft.entity.player.EntityPlayer.class).invoke(known, st, p);
            return v.getClass().getField("hunger").getInt(v);
        } catch (Exception | LinkageError e) {
            return Math.max(1, ((net.minecraft.item.ItemFood) st.getItem()).func_150905_g(st));
        }
    }

    /**
     * Eat of what is carried till fed so far: the most filling thing first. How many things were eaten; why it
     * ended short, if it did, is left in 'ended'.
     */
    protected final int meals(Spec what, int upTo, String[] ended) {
        int meals = 0;
        // (What would not go down is passed over for the next thing: a berry this pack only plants, with squash beside it.)
        java.util.Set<String> refused = new java.util.HashSet<>();
        while (p().getFoodStats().getFoodLevel() < upTo) {
            int slot = -1, best = 0;
            String stale = null;
            ItemStack[] inv = p().inventory.mainInventory;
            for (int i = 0; i < inv.length && i < 36; i++) {
                ItemStack st = inv[i];
                if (st == null || !(st.getItem() instanceof net.minecraft.item.ItemFood) || what != null && !what.matches(st) || refused.contains(Spec.key(st))) continue;
                int heal = fills(st, p());
                if (heal <= 0) stale = st.getDisplayName();
                if (heal > best) {
                    best = heal;
                    slot = i;
                }
            }
            if (slot < 0) {
                if (stale != null) ended[0] = stale + " fills no more, eaten so often of late: something else to eat is wanted";
                else if (ended[0] == null || meals > 0)
                    ended[0] = meals == 0 ? "nothing to eat is carried" + (what == null ? "" : " (of " + what + ")") : "no more to eat is carried";
                break;
            }
            shut();
            Inv.hold(a, slot);
            pause(2);
            int food = p().getFoodStats().getFoodLevel(), n = inv[p().inventory.currentItem] == null ? 0 : inv[p().inventory.currentItem].stackSize;
            String was = doing;
            say("eating " + p().inventory.getCurrentItem().getDisplayName() + " (hunger " + food + " of 20)");
            sub(new Tasks.UseItem(0));
            pause(2);
            say(was);
            ItemStack now = p().inventory.getCurrentItem();
            if ((now == null ? 0 : now.stackSize) >= n && p().getFoodStats().getFoodLevel() <= food) {
                ended[0] = (now == null ? "it" : now.getDisplayName()) + " would not go down (hunger " + food + " of 20)";
                if (now == null) break;
                refused.add(Spec.key(now));
                continue;
            }
            meals++;
        }
        return meals;
    }

    /** A bite between two pieces of long work: hungry (10 or under) and with food carried, the agent eats then and there. */
    protected final void snack() {
        if (p().getFoodStats().getFoodLevel() > 10) return;
        meals(null, 18, new String[1]);
    }

    /** See that there is so much to build a pillar of, for what hangs high: earth dug up from about the feet, if there is any. */
    private void earth(int want) {
        int have = Inv.count(p(), fill());
        if (have >= want) return;
        World w = w();
        int[] c = cell();
        int got = 0;
        for (int d = 1; d <= 3 && have + got < want; d++) for (int dx = -d; dx <= d && have + got < want; dx++) for (int dz = -d; dz <= d && have + got < want; dz++) {
            if (Math.max(Math.abs(dx), Math.abs(dz)) != d) continue;
            int x = c[0] + dx, y = c[1] - 1, z = c[2] + dz;
            Block b = Sight.block(w, x, y, z);
            if (b != net.minecraft.init.Blocks.grass && b != net.minecraft.init.Blocks.dirt || Built.kept(w, x, y, z) || !caught(w, x, y, z, 1) || on(x, y, z)) continue;
            if (Agent.sight(w, a.eye(), x, y, z, a.reach(), -1, null) == null) continue;
            say("digging up earth to climb by (" + (have + got) + " of " + want + ")");
            if (ok(dig(x, y, z, true, 0))) got++;
        }
        if (got > 0) collect(p().posX, p().posY, p().posZ, 4.5D, fill(), 120);
    }

    /** What a pillar is built of: what there is always more of. */
    static Spec fill() {
        if (fill == null) fill = new Spec("minecraft:dirt|minecraft:cobblestone|minecraft:netherrack|minecraft:stone");
        return fill;
    }

    /** The cell the feet are in. */
    protected final int[] cell() {
        EntityPlayerMP p = p();
        return new int[] { Terrain.floor(p.posX), Terrain.floor(p.posY + 0.2D), Terrain.floor(p.posZ) };
    }

    private boolean at(Burrow.Step s) {
        int[] c = cell();
        return c[0] == s.x && c[1] == s.y && c[2] == s.z;
    }

    private Map<String, Object> into(Burrow.Step s, int ticks) {
        Navigate n = new Navigate(Pathfinder.near(s.x + 0.5D, (double) s.y, s.z + 0.5D, 0.6D), "the cell at " + s.x + " " + s.y + " " + s.z, Math.max(3D, s.drop + 0.5D), false, ticks);
        n.nodes = 2000;
        return sub(n);
    }

    protected final void land() {
        for (int i = 0; i < 40 && !settled(); i++) pause();
    }

    /**
     * Come to where a block can be touched: on foot if there is a way, and if there is none by breaking through to
     * it (and that failing, as near as could be come).
     */
    protected final Map<String, Object> approach(int x, int y, int z, int ticks) {
        return approach(x, y, z, ticks, false);
    }

    /**
     * The same for a block that is to be broken: not to on top of it, unless what is under it would catch the one
     * who stood there when it is gone.
     */
    protected final Map<String, Object> approach(int x, int y, int z, int ticks, boolean breaking) {
        boolean beside = breaking && !caught(w(), x, y, z, 3);
        if (Agent.sight(w(), a.eye(), x, y, z, a.reach(), -1, null) != null && settled() && !(beside && on(x, y, z))) return Agent.yes();
        int end = age + ticks;
        Navigate n = new Navigate(Pathfinder.reach(p(), x, y, z, beside), "within reach of the block at " + x + " " + y + " " + z, 3D, false, ticks);
        n.nodes = 6000;
        n.nearer = true;
        Map<String, Object> r = sub(n);
        if (ok(r)) return r;
        land();
        int[] c = cell();
        int off = Math.abs(x - c[0]) + Math.abs(y - c[1]) + Math.abs(z - c[2]);
        if (breaking && y - c[1] > 3 && off < 24) earth(Math.min(12, y - c[1] - 2));
        // (A block near by is not looked for through half the hill: a log over the head, and nothing to climb by, is soon given up.)
        looks = Math.min(40000, 4000 + 1200 * off);
        level = y > c[1] - 3;
        try {
            r = tunnel(Burrow.touch(w(), x, y, z, beside), "the block at " + x + " " + y + " " + z, Math.max(200, end - age));
        } finally {
            looks = 40000;
            level = false;
        }
        if (!ok(r)) return r;
        land();
        if (Agent.sight(w(), a.eye(), x, y, z, a.reach(), -1, null) != null && !(beside && on(x, y, z))) return Agent.yes();
        return reach(x, y, z, 200, 2000, beside);
    }

    /**
     * Come, on foot, to where a face of a block can be touched, or with 'toward' a place on it that means that side to
     * GregTech's tools.
     */
    protected final Map<String, Object> approachFace(int x, int y, int z, int side, int toward, int ticks) {
        if (faced(x, y, z, side, toward) != null && settled()) return Agent.yes();
        Navigate n = new Navigate(Pathfinder.reach(p(), x, y, z, false, side, toward), "where the block at " + x + " " + y + " " + z + " can be clicked " + (toward < 0 ? "on side " + side : "for side " + toward), 3D, false, ticks);
        n.nodes = 6000;
        Map<String, Object> r = sub(n);
        land();
        return r;
    }

    protected final MovingObjectPosition faced(int x, int y, int z, int side, int toward) {
        return toward < 0 ? Agent.sight(w(), a.eye(), x, y, z, a.reach(), side, null) : Agent.grid(w(), a.eye(), x, y, z, a.reach(), side, toward, p().inventory.getCurrentItem(), null, null);
    }

    /** The time an order has for a way was over while the way was still looked for. */
    private static final class Late extends RuntimeException {

        Late() {
            super(null, null, false, false);
        }
    }

    /** When a reckoning is given up, by this order's age. */
    private int late = Integer.MAX_VALUE;

    /** When this tick's share of a long reckoning began. */
    private long reckoning;
    /** How long that share is. */
    private long share;

    /**
     * A breath in a long reckoning: the server is let go on a tick (the body stands meanwhile), so that a way looked
     * for through tens of thousands of cells stops nobody else: what a tick has for reckoning is shared by all the
     * agents ({@link Load}).
     */
    private void breathe() {
        long now = System.nanoTime();
        if (now - reckoning < share) return;
        Load.thought(now - reckoning);
        pause();
        reckon();
    }

    /** Begin a reckoning, or go on with it: when there is time for it. */
    private void reckon() {
        if (age >= late) throw new Late();
        while ((share = Load.slice(a.think)) == 0L) {
            pause();
            if (age >= late) throw new Late();
        }
        reckoning = System.nanoTime();
    }

    /**
     * What was refused on a dug way, and till when (by this order's age) no way is reckoned through it: a block left
     * standing, a cell that could not be come into. Else the same way is found again and fails again.
     */
    private final Map<Long, Integer> leftAt = new java.util.HashMap<>(), shutAt = new java.util.HashMap<>();
    /** For how long: thirty seconds. */
    private static final int SHUT = 600;

    /** The cells not come into once: what was seen on the try may show the way in, so it is tried again. */
    private final Map<Long, Integer> missedAt = new java.util.HashMap<>();

    /** Whether the body is carried up and down by what it is in: what it fails at then says nothing of the place. */
    private boolean adrift() {
        EntityPlayerMP p = p();
        return Terrain.afloat(p) || p.handleLavaMovement() || Terrain.caught(p) != null || Mire.in(p);
    }

    private void refused(int[] d) {
        if (!adrift()) leftAt.put(Burrow.key(d[0], d[1], d[2]), age + SHUT);
    }

    private void missed(Burrow.Step s) {
        if (adrift()) return;
        long cell = Burrow.key(s.x, s.y, s.z);
        Integer till = missedAt.put(cell, age + SHUT);
        if (till != null && till > age) shutAt.put(cell, age + SHUT);
    }

    /** How many cells a dug way is looked for through, and whether one with a drop that hurts may be. */
    private int looks = 40000;
    private boolean level;

    private boolean left(long cell) {
        Integer till = leftAt.get(cell);
        return till != null && till > age;
    }

    private boolean shut(long cell) {
        Integer till = shutAt.get(cell);
        return till != null && till > age;
    }

    /** Go to a goal by a way that may be broken through what stands in it. */
    protected final Map<String, Object> tunnel(Burrow.Goal goal, String words, int ticks) {
        int before = late;
        late = Math.min(late, age + ticks);
        try {
            return ways(goal, words, late);
        } catch (Late e) {
            return Agent.no("out of time, still looking for a way to " + words);
        } finally {
            late = before;
            a.bear = 3;
        }
    }

    /** The same, till that age of the order. */
    private Map<String, Object> ways(Burrow.Goal goal, String words, int end) {
        String why = "out of time";
        int[] was = null;
        int still = 0, vain = 0, waits = 0;
        double nearest = Double.MAX_VALUE;
        for (int tries = 0; tries < 40 && age < end; tries++) {
            foot();
            Sight.near(p());
            int[] c = cell();
            if (goal.met(c[0], c[1], c[2])) return Agent.yes();
            // (A try that left the body where it was is made once more, the world having perhaps changed, and then
            // no more: the same way reckoned again from the same place fails the same way, and each reckoning is long.)
            // (Unless another stands in the way: that one moves on, and the wait below is for it.)
            if (was != null && was[0] == c[0] && was[1] == c[1] && was[2] == c[2] && !beside(2.5D)) {
                if (++still >= 2) break;
            } else still = 0;
            was = c;
            // (Nor is it gone back and forth on: so many ways that brought it no nearer, and it is given up.)
            double off = goal.left(c[0], c[1], c[2]);
            if (off < nearest - 0.5D) {
                nearest = off;
                vain = 0;
            } else if (!adrift() && ++vain > 8) break;
            reckon();
            Burrow.Plan plan = Burrow.plan(p(), c[0], c[1], c[2], goal, Inv.count(p(), fill()), looks, 3, raising, this::breathe, this::left, this::shut);
            // (Aloft with no way down, on a tree's top, a ledge: a drop that hurts is taken, as far as the body can bear.)
            int deep = Math.min(9, 3 + (int) (p().getHealth() - 8F));
            a.bear = 3;
            if (!plan.found && deep > 3 && (!level || plan.steps.isEmpty())) {
                Burrow.Plan hard = Burrow.plan(p(), c[0], c[1], c[2], goal, Inv.count(p(), fill()), looks, deep, raising, this::breathe, this::left, this::shut);
                if (hard.found || plan.steps.isEmpty() && !hard.steps.isEmpty()) {
                    plan = hard;
                    a.bear = deep;
                }
                // (Left on a block with nothing about it: deeper still, by the block it stands on, if it lives through it well.)
                int most = 3 + (int) (p().getHealth() - 8F);
                if (plan.steps.isEmpty() && most > deep) {
                    hard = Burrow.plan(p(), c[0], c[1], c[2], goal, Inv.count(p(), fill()), looks, most, raising, this::breathe, this::left, this::shut);
                    if (!hard.steps.isEmpty()) {
                        plan = hard;
                        a.bear = most;
                    }
                }
            }
            Load.thought(System.nanoTime() - reckoning);
            if (plan.steps.isEmpty()) {
                // (Closed in by what was refused, with another near: that one moves on. Once more with all of it open.)
                if (waits < 1 && beside(4D) && !(leftAt.isEmpty() && shutAt.isEmpty())) {
                    waits++;
                    leftAt.clear();
                    shutAt.clear();
                    was = null;
                    for (int i = 30 + (p().getEntityId() & 3) * 20; i > 0 && age < end; i--) pause();
                    continue;
                }
                why = "no way to " + words + ", even breaking through (" + plan.looked + " cells looked at)"
                    + (plan.spared > 0 ? ": of what stands in the way, part is somebody's building, which is not broken through (a door, or a way round, is wanted)" : "");
                break;
            }
            say(way(plan) + words + " (" + plan.steps.size() + " steps" + (plan.digs == 0 ? "" : ", " + plan.digs + (plan.digs == 1 ? " block" : " blocks") + " to break") + ")");
            try {
                why = follow(plan, end);
            } finally {
                a.bear = 3;
            }
            if (why == null && plan.found) {
                c = cell();
                if (goal.met(c[0], c[1], c[2])) return Agent.yes();
            }
            if (why == null) why = "the way to " + words + " ended short";
            // (Two in one shaft stand in each other's way: back to the middle of the cell, and a wait of a length of
            // its own, so that one of them goes first.)
            if (beside(2.5D)) {
                centre();
                for (int i = 10 + (p().getEntityId() & 3) * 20; i > 0 && age < end; i--) pause();
            }
        }
        return Agent.no(why);
    }

    /** What following a plan is, in words; what it breaks is counted by what is known now (a block nobody has seen counts). */
    private String way(Burrow.Plan plan) {
        World w = w();
        boolean up = false;
        plan.digs = 0;
        for (Burrow.Step s : plan.steps) {
            up |= s.pillar;
            for (int[] d : s.digs) {
                Block b = Sight.block(w, d[0], d[1], d[2]);
                if (b == null || b.getMaterial().blocksMovement()) plan.digs++;
            }
        }
        return plan.digs > 0 ? "breaking a way to " : up ? "building a way up to " : "going round to ";
    }

    /** Whether another player's body is within a distance of this one's. */
    protected final boolean beside(double d) {
        EntityPlayerMP p = p();
        for (Object o : p.worldObj.playerEntities) {
            EntityPlayerMP q = (EntityPlayerMP) o;
            if (q != p && !q.isDead && q.getDistanceSqToEntity(p) < d * d) return true;
        }
        return false;
    }

    /** Walk a plan's steps; null if all of them were done, or what stopped it. */
    private String follow(Burrow.Plan plan, int end) {
        World w = w();
        List<Burrow.Step> steps = plan.steps;
        for (int i = 0; i < steps.size(); i++) {
            if (age > end) return "out of time";
            Burrow.Step s = steps.get(i);
            if (s.plain()) {
                // A run of steps with nothing to break: walked at once.
                int j = i;
                while (j + 1 < steps.size() && steps.get(j + 1).plain()) j++;
                if (j > i && ok(into(steps.get(j), 60 + 30 * (j - i))) && at(steps.get(j))) {
                    i = j;
                    continue;
                }
                if (at(s)) continue;
                Map<String, Object> r = into(s, 100);
                land();
                if (!at(s)) {
                    missed(s);
                    return "could not step to " + s.x + " " + s.y + " " + s.z + (ok(r) ? "" : ": " + r.get("error"));
                }
                continue;
            }
            for (int[] d : s.digs) {
                Block b = w.getBlock(d[0], d[1], d[2]);
                if (b.isAir(w, d[0], d[1], d[2]) || b.getCollisionBoundingBoxFromPool(w, d[0], d[1], d[2]) == null && !Terrain.quicksand(b, w.getBlockMetadata(d[0], d[1], d[2]))) continue;
                // (Taken for rock when the way was reckoned, and seen now to be none: another way is looked for.)
                if (!Burrow.breakable(p(), d[0], d[1], d[2])) return "the " + Agent.blockName(b) + " at " + d[0] + " " + d[1] + " " + d[2] + " is not broken to get by";
                if (Burrow.lavaBy(w, d[0], d[1], d[2])) return "lava by the block at " + d[0] + " " + d[1] + " " + d[2];
                if (Agent.sight(w, a.eye(), d[0], d[1], d[2], a.reach(), -1, null) == null) {
                    centre();
                    if (Agent.sight(w, a.eye(), d[0], d[1], d[2], a.reach(), -1, null) == null && !ok(reach(d[0], d[1], d[2], 100, 1500))) {
                        refused(d);
                        return "the block at " + d[0] + " " + d[1] + " " + d[2] + " is in the way and out of sight";
                    }
                }
                Map<String, Object> r = dig(d[0], d[1], d[2], false, 8);
                if (!ok(r)) {
                    refused(d);
                    return String.valueOf(r.get("error"));
                }
                if (!w.getBlock(d[0], d[1], d[2])
                    .getMaterial()
                    .blocksMovement() && !molten(d[0], d[1], d[2])) continue;
                // (Lava behind it: shut in again, or else backed away from, the way the body came. Another way is
                // looked for then, with the lava known.)
                if (molten(d[0], d[1], d[2])) for (int k = i - 1; k >= 0 && k >= i - 6; k--) into(steps.get(k), 40);
                return "lava behind the block at " + d[0] + " " + d[1] + " " + d[2];
            }
            land();
            if (s.pillar) {
                if (!pillar()) {
                    missed(s);
                    return "could not build up at " + s.x + " " + s.y + " " + s.z;
                }
            } else if (!at(s)) {
                Map<String, Object> r = into(s, 120);
                land();
                if (!at(s)) {
                    missed(s);
                    return "could not step to " + s.x + " " + s.y + " " + s.z + (ok(r) ? "" : ": " + r.get("error"));
                }
            }
        }
        return null;
    }

    /** Up by one: a jump, and a block put under the feet at the top of it. */
    protected final boolean pillar() {
        if (!Inv.hold(a, fill())) return false;
        int[] c = cell();
        centre();
        land();
        pause();
        // (From the middle of a block that is there: a jump at the edge of a shaft, or pushed at, ends in it.)
        int[] now = cell();
        if (now[0] != c[0] || now[1] != c[1] || now[2] != c[2] || !p().onGround || !firm(w(), c[0], c[1] - 1, c[2]) && !firm(w(), c[0], c[1], c[2])) return false;
        if (Math.abs(p().posX - c[0] - 0.5D) > 0.25D || Math.abs(p().posZ - c[2] - 0.5D) > 0.25D) return false;
        a.look(c[0] + 0.5D, c[1], c[2] + 0.5D);
        a.jump = true;
        try {
            for (int i = 0; i < 14; i++) {
                pause();
                // (Pushed in the air, back over the block it jumped from.)
                double ox = c[0] + 0.5D - p().posX, oz = c[2] + 0.5D - p().posZ;
                boolean off = ox * ox + oz * oz > 0.01D;
                if (off) p().rotationYaw = (float) (Math.atan2(-ox, oz) * 180D / Math.PI);
                a.forward = off ? 1F : 0F;
                if (p().posY >= c[1] + 1.02D) {
                    Packets.place(a.handler, c[0], c[1] - 1, c[2], 1, p().inventory.getCurrentItem(), 0.5F, 1F, 0.5F);
                    Packets.swing(a.handler);
                    break;
                }
            }
        } finally {
            a.jump = false;
            a.forward = 0F;
        }
        pause(2);
        land();
        if (cell()[1] != c[1] + 1) return false;
        raised.add(c);
        Built.own(w(), c[0], c[1], c[2]);
        return true;
    }

    /** The blocks put under the feet in this order's course, the lowest first. */
    protected final List<int[]> raised = new ArrayList<>();

    /**
     * A scaffold taken down again: the blocks built up under the feet since a mark, broken from the top one down by
     * the one standing on them (who comes down with them, and has them back). How many came down.
     */
    protected final int takeDown(int mark) {
        World w = w();
        int down = 0;
        for (int i = raised.size() - 1; i >= mark; i--) {
            int[] b = raised.remove(i);
            Block there = w.getBlock(b[0], b[1], b[2]);
            if (there.isAir(w, b[0], b[1], b[2]) || !fill().matches(new ItemStack(there, 1, w.getBlockMetadata(b[0], b[1], b[2])))) continue;
            land();
            int[] c = cell();
            // (Only from on top of it, or from beside it: a scaffold another has since built on is left.)
            if (!w.isAirBlock(b[0], b[1] + 1, b[2]) && !(c[0] == b[0] && c[1] == b[1] + 1 && c[2] == b[2])) continue;
            if (Agent.sight(w, a.eye(), b[0], b[1], b[2], a.reach(), -1, null) == null && !ok(reach(b[0], b[1], b[2], 100, 1500))) continue;
            say("taking the scaffold down (" + (i - mark + 1) + " blocks)");
            if (ok(dig(b[0], b[1], b[2], false, 8))) down++;
            land();
            collect(p().posX, p().posY, p().posZ, 3D, fill(), 40);
        }
        return down;
    }

    /** Where a body can put a block into a cell from, reckoned over whole cells (for a way built or broken to it). */
    static Burrow.Goal scaffold(final World w, final int x, final int y, final int z, final double reach, final net.minecraft.entity.Entity self) {
        return new Burrow.Goal() {

            @Override
            public boolean met(int cx, int cy, int cz) {
                if (cx == x && cz == z && (cy == y || cy + 1 == y)) return false;
                double dx = cx - x, dy = cy + Terrain.EYE - (y + 0.5D), dz = cz - z;
                if (dx * dx + dy * dy + dz * dz > (reach + 1D) * (reach + 1D)) return false;
                // (Not the bottom of a shaft, walled in on all four sides: there may be no way back out of it.)
                boolean room = false;
                for (int f = 2; f < 6 && !room; f++) room = !firm(w, cx + FX[f], cy, cz + FZ[f]) && !firm(w, cx + FX[f], cy + 1, cz + FZ[f]);
                if (!room) return false;
                return faceFor(w, Vec3.createVectorHelper(cx + 0.5D, cy + Terrain.EYE, cz + 0.5D), x, y, z, reach - 0.2D, self) != null;
            }

            @Override
            public double left(int cx, int cy, int cz) {
                return Math.max(0, Math.abs(cx - x) + Math.abs(cy - y) + Math.abs(cz - z) - 4);
            }
        };
    }

    private boolean inCell(int x, int y, int z) {
        return p().boundingBox.intersectsWith(AxisAlignedBB.getBoundingBox(x, y, z, x + 1, y + 1, z + 1));
    }

    // ---------------------------------------------------------------------------------------------- windows

    /** Clicks a tick: a hand is quick in a window, but not all at once. */
    private static final int CLICKS = 6;
    private int clicks;

    protected final Container win() {
        return p().openContainer;
    }

    protected final boolean ownWindow() {
        return p().openContainer == p().inventoryContainer;
    }

    /** What lies in a slot of the open window. */
    protected final ItemStack in(int slot) {
        return ((Slot) win().inventorySlots.get(slot)).getStack();
    }

    protected final void click(int slot, int button, int mode) {
        if (slot >= 0 && slot < win().inventorySlots.size() && Drawers.shows((Slot) win().inventorySlots.get(slot))) throw new Failed(Drawers.SHOWS);
        Packets.click(a.handler, slot, button, mode, a.nextAction());
        if (++clicks % CLICKS == 0) pause();
    }

    /** The open window's slot that shows a slot of the agent's own inventory (0 to 35), or -1. */
    protected final int own(int mine) {
        Container c = win();
        for (int i = 0; i < c.inventorySlots.size(); i++) {
            Integer m = a.mine((Slot) c.inventorySlots.get(i));
            if (m != null && m == mine) return i;
        }
        return -1;
    }

    /** The open window's slots that are the agent's own inventory's, in the inventory's order (the hotbar first). */
    protected final int[] owns() {
        int[] out = new int[36];
        java.util.Arrays.fill(out, -1);
        Container c = win();
        for (int i = 0; i < c.inventorySlots.size(); i++) {
            Integer m = a.mine((Slot) c.inventorySlots.get(i));
            if (m != null && m >= 0 && m < 36 && out[m] < 0) out[m] = i;
        }
        return out;
    }

    /** Put down what the mouse holds: into the agent's own inventory, or failing that on the ground. */
    protected final void emptyCursor() {
        ItemStack held = p().inventory.getItemStack();
        if (held == null) return;
        int[] own = owns();
        for (int pass = 0; pass < 2 && p().inventory.getItemStack() != null; pass++) for (int i = 0; i < 36 && p().inventory.getItemStack() != null; i++) {
            if (own[i] < 0) continue;
            ItemStack st = in(own[i]);
            held = p().inventory.getItemStack();
            if (pass == 0 ? st != null && st.isItemEqual(held) && ItemStack.areItemStackTagsEqual(st, held) && st.stackSize < st.getMaxStackSize() : st == null) click(own[i], 0, 0);
        }
        if (p().inventory.getItemStack() != null) click(-999, 0, 0);
    }

    /**
     * Move a number of a slot's stack to another slot of the open window (empty, or holding the same) by hand: the
     * stack taken up, put down whole or one at a time, and the rest put back. The number moved.
     */
    protected final int move(int from, int to, int n) {
        emptyCursor();
        ItemStack src = in(from);
        if (src == null || n <= 0) return 0;
        int have = src.stackSize;
        ItemStack dst = in(to);
        int before = dst == null ? 0 : dst.stackSize;
        click(from, 0, 0);
        if (n >= have) click(to, 0, 0);
        else {
            for (int i = 0; i < n; i++) click(to, 1, 0);
        }
        if (p().inventory.getItemStack() != null) click(from, 0, 0);
        emptyCursor();
        dst = in(to);
        return (dst == null ? 0 : dst.stackSize) - before;
    }

    /** A hand that does nothing to what it clicks: an empty one if there is one in the hotbar. */
    protected final void freeHand() {
        EntityPlayerMP p = p();
        if (p.inventory.getCurrentItem() == null) return;
        for (int i = 0; i < 9; i++) if (p.inventory.mainInventory[i] == null) {
            Packets.held(a.handler, i);
            return;
        }
        // None empty: something that is no tool and holds nothing.
        for (int i = 0; i < 9; i++) {
            ItemStack st = p.inventory.mainInventory[i];
            if (st.getMaxStackSize() > 1 && !st.getItem().hasContainerItem(st)) {
                Packets.held(a.handler, i);
                return;
            }
        }
    }

    /** An empty hand, for what heeds no other: what is in it goes into the bag if none in the hotbar is empty. */
    private void emptyHand() {
        freeHand();
        EntityPlayerMP p = p();
        if (p.inventory.getCurrentItem() != null && ownWindow()) click(own(p.inventory.currentItem), 0, 1);
        if (p.inventory.getCurrentItem() != null) throw new Failed("it takes an empty hand to look into drawers, and the bag is full");
    }

    /** Open what a block opens (a chest, a table, a machine): gone to, and clicked with a hand that does nothing else. */
    /** Things in a row that there was no way to. After two of them each further one is only walked to: no journey, no digging, for up to 30 s. */
    protected int noWay;

    protected final void open(int x, int y, int z) {
        World w = w();
        mustHaveSeen(x, y, z);
        String id = Agent.blockName(w.getBlock(x, y, z));
        shut();
        Map<String, Object> r = reach(x, y, z, noWay < 2 ? 1200 : 600, 12000);
        // (No way on foot from where it stands: once more for another place to stand, then after a wait; from far down a shaft, out into the open first.)
        if (!ok(r) && noWay < 2) r = visit(Pathfinder.reach(p(), x, y, z), x + 0.5D, y, z + 0.5D, "the " + id + " at " + x + " " + y + " " + z, 2400);
        if (!ok(r)) {
            noWay++;
            throw new Failed(r);
        }
        noWay = 0;
        land();
        // One at a time at a thing: two at one bench take each other's work out of it.
        String key = w.provider.dimensionId + ":" + x + ":" + y + ":" + z;
        for (int waited = 0;; waited += 5) {
            Agent o;
            synchronized (AT) {
                o = AT.get(key);
                if (o == a || o == null || !o.alive() || o.player.openContainer == o.player.inventoryContainer || !key.equals(HELD.get(o))) {
                    AT.put(key, a);
                    HELD.put(a, key);
                    break;
                }
            }
            if (waited >= 1200) throw new Failed("the " + id + " at " + x + " " + y + " " + z + " is in use by " + o.name + " all this while");
            say("waiting for " + o.name + " to be done at the " + id + " at " + x + " " + y + " " + z);
            pause(5);
        }
        // (Drawers show their window to who crouches with nothing in hand. Any other click would put in what the hand holds.)
        boolean drawers = Drawers.is(w, x, y, z);
        if (Drawers.taped(w, x, y, z)) throw new Failed("the " + id + " at " + x + " " + y + " " + z + " is taped shut");
        if (drawers) emptyHand();
        else freeHand();
        MovingObjectPosition hit = Agent.sight(w, a.eye(), x, y, z, a.reach(), -1, null);
        if (hit == null) throw new Failed("the " + id + " at " + x + " " + y + " " + z + " is not in sight");
        a.look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
        pause(2);
        if (drawers && p().inventory.getCurrentItem() != null) throw new Failed("something came to hand before the drawers at " + x + " " + y + " " + z);
        boolean down = drawers && !p().isSneaking();
        if (down) Packets.entityAction(a.handler, Packets.SNEAK);
        try {
            Packets.place(a.handler, x, y, z, hit.sideHit, p().inventory.getCurrentItem(), (float) (hit.hitVec.xCoord - x), (float) (hit.hitVec.yCoord - y), (float) (hit.hitVec.zCoord - z));
        } finally {
            if (down) Packets.entityAction(a.handler, Packets.UNSNEAK);
        }
        Packets.swing(a.handler);
        pause();
        if (ownWindow()) throw new Failed("the " + id + " at " + x + " " + y + " " + z + " opened nothing");
        opened = new int[] { x, y, z };
        Store.saw(a, x, y, z);
    }

    /** Where the thing stands whose window is open (if a block's). */
    private int[] opened;

    /** Who is at which thing (its window open), and which thing each is at. */
    private static final Map<String, Agent> AT = new java.util.HashMap<>();
    private static final Map<Agent, String> HELD = new java.util.HashMap<>();

    /** Whether a slot of the open window is the opened thing's (not one of the agent's own). */
    protected final boolean theirs(int slot) {
        return a.mine((Slot) win().inventorySlots.get(slot)) == null;
    }

    protected final int carriedOf(ItemStack kind) {
        int n = 0;
        for (ItemStack st : p().inventory.mainInventory) if (st != null && st.isItemEqual(kind) && ItemStack.areItemStackTagsEqual(st, kind)) n += st.stackSize;
        return n;
    }

    /** An empty slot of the agent's own, as the open window numbers it; or -1. */
    /** A place of the agent's own in the open window holding the same as a stack, with room for more; or -1. */
    protected final int roomOwn(ItemStack kind) {
        int[] own = owns();
        for (int i = 0; i < 36; i++) {
            ItemStack st = own[i] < 0 ? null : in(own[i]);
            if (st != null && st.stackSize < st.getMaxStackSize() && st.isItemEqual(kind) && ItemStack.areItemStackTagsEqual(st, kind)) return own[i];
        }
        return -1;
    }

    protected final int freeOwn() {
        int[] own = owns();
        for (int i = 35; i >= 0; i--) if (own[i] >= 0 && in(own[i]) == null) return own[i];
        return -1;
    }

    /**
     * Take out of the open window: from one of its slots, or from all of them that hold the kind; so many (or all
     * there is). The number that came into the agent's inventory.
     */
    protected final int take(Spec what, int count, int slot) {
        Container c = win();
        int got = 0;
        // What a window makes (slots that would not take back what lies in them) before what it is made of: taking
        // the makings away first unmakes it.
        List<Integer> order = new ArrayList<>();
        if (slot >= 0) order.add(slot);
        else for (int pass = 0; pass < 2; pass++) for (int i = 0; i < c.inventorySlots.size(); i++) {
            Slot sl = (Slot) c.inventorySlots.get(i);
            ItemStack st = sl.getStack();
            boolean made = false;
            try {
                made = st != null && !sl.isItemValid(st);
            } catch (Throwable t) {
                // A slot that cannot say: taken with the rest.
            }
            if (made == (pass == 0)) order.add(i);
        }
        for (int i : order) {
            if (got >= count) break;
            if (i >= c.inventorySlots.size() || !theirs(i)) continue;
            ItemStack st = in(i);
            if (st == null || (what != null && !what.matches(st))) continue;
            ItemStack kind = st.copy();
            int had = carriedOf(kind), want = Math.min(count - got, st.stackSize);
            if (want >= st.stackSize) {
                // The whole of it: a shift click, and by hand if the window does not know that.
                click(i, 0, 1);
                if (carriedOf(kind) == had && in(i) != null) {
                    int to = freeOwn();
                    if (to >= 0) move(i, to, in(i).stackSize);
                }
            } else {
                // Some of it: onto a stack of the same carried that has room, then into an empty place.
                while (want > 0) {
                    int to = roomOwn(kind), room = to < 0 ? 0 : kind.getMaxStackSize() - in(to).stackSize;
                    if (to < 0) {
                        to = freeOwn();
                        room = want;
                    }
                    if (to < 0) break;
                    int moved = move(i, to, Math.min(want, room));
                    if (moved <= 0) break;
                    want -= moved;
                }
            }
            int came = carriedOf(kind) - had;
            if (came <= 0) {
                if (Inv.freeSlots(p()) == 0) break;
                continue;
            }
            got += came;
        }
        return got;
    }

    /**
     * Put what is carried into the open window: into one slot of it, or wherever the window puts a thing shift
     * clicked (a chest's first room, a furnace's right slot); so many (or all carried). The number that left the
     * agent's inventory.
     */
    protected final int put(Spec what, int count, int slot) {
        int put = 0;
        int[] own = owns();
        for (int s = 0; s < 36 && put < count; s++) {
            if (own[s] < 0) continue;
            ItemStack st = in(own[s]);
            if (st == null || !what.matches(st)) continue;
            ItemStack kind = st.copy();
            int had = carriedOf(kind), want = Math.min(count - put, st.stackSize);
            if (slot >= 0) move(own[s], slot, want);
            else if (want >= st.stackSize) click(own[s], 0, 1);
            else {
                // A part of a stack: split off to an empty slot, and that sent.
                int to = freeOwn();
                if (to < 0) break;
                if (move(own[s], to, want) > 0) click(to, 0, 1);
            }
            int went = had - carriedOf(kind);
            if (went <= 0) {
                // (No room for this kind where it was to go; another kind may still fit.)
                if (slot >= 0) {
                    ItemStack there = in(slot);
                    if (there != null && there.stackSize >= there.getMaxStackSize()) break;
                }
                continue;
            }
            put += went;
        }
        return put;
    }

    protected final void shut() {
        if (!ownWindow()) {
            emptyCursor();
            // (What it holds as it is left: remembered, for whoever next wants something of it.)
            if (opened != null) Store.saw(a, opened[0], opened[1], opened[2]);
            opened = null;
            Packets.closeWindow(a.handler);
        }
        synchronized (AT) {
            String key = HELD.remove(a);
            if (key != null && AT.get(key) == a) AT.remove(key);
        }
    }
}
