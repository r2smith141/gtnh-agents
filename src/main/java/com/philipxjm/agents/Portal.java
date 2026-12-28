package com.philipxjm.agents;

import java.lang.reflect.Field;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.block.material.Material;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.Blocks;
import net.minecraft.item.ItemBucket;
import net.minecraft.item.ItemStack;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.world.World;

import com.philipxjm.agents.sight.Sight;

import cpw.mods.fml.relauncher.ReflectionHelper;

/**
 * The way to the Nether: obsidian cast where it is wanted (it cannot be mined in this pack with anything an early
 * player has: a bucket of lava poured into the place and water let to it makes it there), a portal's frame built of
 * ten such casts and lit, and the walk through a portal to the other world and out of it on the far side.
 */
final class Portal {

    private Portal() {}

    // ---------------------------------------------------------------------------------------------- buckets

    private static final Field FULL = ReflectionHelper.findField(ItemBucket.class, "isFull", "field_77876_a");

    /** What a bucket pours when it is used: lava, water, air for an empty one; null for what is no bucket. */
    static Block pours(ItemStack st) {
        if (st == null || !(st.getItem() instanceof ItemBucket)) return null;
        try {
            return (Block) FULL.get(st.getItem());
        } catch (IllegalAccessException e) {
            return null;
        }
    }

    /** The first slot holding a bucket of a liquid (of iron or of clay: whatever pours it), the hotbar first; -1 for none. */
    static int bucket(EntityPlayerMP p, Block liquid) {
        ItemStack[] inv = p.inventory.mainInventory;
        for (int i = 0; i < inv.length && i < 36; i++) if (inv[i] != null && pours(inv[i]) == liquid) return i;
        return -1;
    }

    static int buckets(EntityPlayerMP p, Block liquid) {
        int n = 0;
        ItemStack[] inv = p.inventory.mainInventory;
        for (int i = 0; i < inv.length && i < 36; i++) if (inv[i] != null && pours(inv[i]) == liquid) n += inv[i].stackSize;
        return n;
    }

    // ---------------------------------------------------------------------------------------------- casting

    /** A skill that casts obsidian. */
    abstract static class Caster extends Skill {

        Caster(String what) {
            super(what);
        }

        protected final boolean firm(int x, int y, int z) {
            World w = w();
            Block b = w.getBlock(x, y, z);
            return !b.isAir(w, x, y, z) && b.getMaterial().blocksMovement() && b.getCollisionBoundingBoxFromPool(w, x, y, z) != null;
        }

        /** Whether a body can stand in a cell: something under it, and nothing in it or over it. */
        protected final boolean standing(int x, int y, int z) {
            World w = w();
            return firm(x, y - 1, z) && gives(w, x, y, z) && gives(w, x, y + 1, z) && !w.getBlock(x, y, z).getMaterial().isLiquid() && !w.getBlock(x, y + 1, z).getMaterial().isLiquid();
        }

        /** Stand at the middle of a cell: gone to if it is another than the one stood in. */
        protected final void stand(int x, int y, int z) {
            int[] c = cell();
            if (c[0] != x || c[1] != y || c[2] != z || !settled()) {
                Map<String, Object> r = go(Pathfinder.near(x + 0.5D, (double) y, z + 0.5D, 0.3D), "the cell at " + x + " " + y + " " + z, 400, 3000, false);
                land();
                c = cell();
                if (c[0] != x || c[1] != y || c[2] != z) {
                    // (No way to it on foot, a cell up in the air beside a frame half built: a pillar is raised to it of what is carried.)
                    r = tunnel(Burrow.cell(x, y, z), "the cell at " + x + " " + y + " " + z, 1200);
                    land();
                    c = cell();
                    if (c[0] != x || c[1] != y || c[2] != z) throw new Failed("could not come to stand at " + x + " " + y + " " + z + (ok(r) ? "" : ": " + r.get("error")));
                }
            }
            // (On the middle of it: the lava goes into the cell beside, and no part of the body is to be over there.)
            if (Math.abs(p().posX - (x + 0.5D)) > 0.15D || Math.abs(p().posZ - (z + 0.5D)) > 0.15D) {
                sub(new Tasks.Walk(x + 0.5D, z + 0.5D, 0.1D, false, 40));
                land();
            }
        }

        /** Use the bucket in a slot, looking at a point. */
        private void pour(int slot, MovingObjectPosition at) {
            Inv.hold(a, slot);
            a.look(at.hitVec.xCoord, at.hitVec.yCoord, at.hitVec.zCoord);
            pause();
            Packets.useItem(a.handler, p().inventory.getCurrentItem());
            Packets.swing(a.handler);
            pause();
        }

        /** Take a liquid's source up with an empty bucket; whether it came. */
        private boolean take(int x, int y, int z) {
            World w = w();
            for (int tries = 0; tries < 3; tries++) {
                Block b = w.getBlock(x, y, z);
                if (!b.getMaterial().isLiquid() || w.getBlockMetadata(x, y, z) != 0) return false;
                // (With the bucket in hand if it is empty: the one the water came out of takes it up again.)
                int empty = pours(p().inventory.getCurrentItem()) == Blocks.air ? p().inventory.currentItem : bucket(p(), Blocks.air);
                if (empty < 0) return false;
                MovingObjectPosition hit = Agent.sight(w, a.eye(), x, y, z, a.reach(), -1, null);
                if (hit == null) return false;
                pour(empty, hit);
                if (!w.getBlock(x, y, z).getMaterial().isLiquid() || w.getBlockMetadata(x, y, z) != 0) return true;
                pause(2);
            }
            return false;
        }

        /**
         * One block of obsidian cast in a cell, by a body standing in the cell beside it ('from', at the cell's own
         * height): a bucket of lava poured into the cell against a face that looks into it, a bucket of water poured
         * at the body's own feet (the lava, still, with water beside it is obsidian that moment), and the water taken
         * up again with the bucket it came out of, before it has run anywhere. Lava takes a second and a half to
         * begin to run: the water is down within a quarter of one. What is obsidian already is left as it is.
         */
        protected final void cast(int x, int y, int z, int[] from) {
            World w = w();
            if (w.getBlock(x, y, z) == Blocks.obsidian) return;
            if (w.provider.isHellWorld) throw new Failed("water does not last in this world (it boils off as it is poured): obsidian is cast where water can lie");
            if (!gives(w, x, y, z)) throw new Failed("there is " + Agent.blockName(w.getBlock(x, y, z)) + " at " + x + " " + y + " " + z + ": the cell to cast in must be empty");
            if (bucket(p(), Blocks.flowing_lava) < 0) throw new Failed("no bucket of lava is carried");
            if (bucket(p(), Blocks.flowing_water) < 0) throw new Failed("no bucket of water is carried (one is poured beside the lava and taken up again)");
            // (Nor onto anybody: lava is poured into a cell nobody stands in.)
            for (Object o : w.playerEntities) {
                EntityPlayerMP q = (EntityPlayerMP) o;
                if (q != p() && !q.isDead && q.boundingBox.intersectsWith(net.minecraft.util.AxisAlignedBB.getBoundingBox(x, y, z, x + 1, y + 1, z + 1)))
                    throw new Failed(q.getCommandSenderName() + " stands at " + x + " " + y + " " + z + ": no lava is poured there");
            }
            if (from == null) from = beside(x, y, z);
            if (from[1] != y || Math.abs(from[0] - x) + Math.abs(from[2] - z) != 1) throw new Failed("the cell to stand in must be beside the cell cast in, at its height");
            say("casting obsidian at " + x + " " + y + " " + z);
            shut();
            stand(from[0], from[1], from[2]);
            // (Grass or a flower in the cell stood in hides the block under the feet: swept away, as a hand would.)
            Block here = w.getBlock(from[0], from[1], from[2]);
            if (!here.isAir(w, from[0], from[1], from[2]) && !here.getMaterial().isLiquid() && here.getCollisionBoundingBoxFromPool(w, from[0], from[1], from[2]) == null
                && w.getTileEntity(from[0], from[1], from[2]) == null && spared(from[0], from[1], from[2]) == null) {
                dig(from[0], from[1], from[2], false, 0);
                pause(2);
            }
            // Both buckets to the hotbar before any is poured: between the lava and the water nothing is rummaged for.
            for (int i = 0; i < 2; i++) {
                int s = bucket(p(), i == 0 ? Blocks.flowing_water : Blocks.flowing_lava);
                if (s >= 9) {
                    Inv.hold(a, s);
                    pause(2);
                }
            }
            MovingObjectPosition face = faceFor(w, a.eye(), x, y, z, a.reach());
            if (face == null) throw new Failed("no face to pour lava against at " + x + " " + y + " " + z + " is in sight from " + from[0] + " " + from[1] + " " + from[2] + " (a block under the cell, or beside it, is wanted)");
            MovingObjectPosition feet = Agent.sight(w, a.eye(), from[0], from[1] - 1, from[2], a.reach(), 1, null);
            if (feet == null) throw new Failed("the block under the feet at " + from[0] + " " + (from[1] - 1) + " " + from[2] + " is not in sight (water is poured on it)");
            pour(bucket(p(), Blocks.flowing_lava), face);
            Block in = w.getBlock(x, y, z);
            if (in != Blocks.obsidian) {
                if (in.getMaterial() != Material.lava) throw new Failed("the lava did not go into " + x + " " + y + " " + z + " (" + Agent.blockName(in) + " is there)");
                pour(bucket(p(), Blocks.flowing_water), feet);
                for (int i = 0; i < 10 && w.getBlock(x, y, z) != Blocks.obsidian; i++) pause();
            }
            // The water up again, wherever its source now lies (at the feet, as poured).
            boolean back = true;
            if (w.getBlock(from[0], from[1], from[2]).getMaterial() == Material.water) back = take(from[0], from[1], from[2]);
            if (w.getBlock(x, y, z) != Blocks.obsidian) {
                // (Not as meant: the lava is taken back if a bucket is there for it, and the body steps away from it.)
                boolean saved = w.getBlock(x, y, z).getMaterial() == Material.lava && take(x, y, z);
                throw new Failed("no obsidian came of the lava at " + x + " " + y + " " + z + " (" + Agent.blockName(w.getBlock(x, y, z)) + " is there now" + (saved ? "; the lava was taken up again" : "") + ")");
            }
            if (!back) throw new Failed("the obsidian is cast at " + x + " " + y + " " + z + ", but the water poured at " + from[0] + " " + from[1] + " " + from[2] + " could not be taken up again");
        }

        /** A cell beside one, at its height, that a body can stand in: the nearest to where the body is. */
        protected final int[] beside(int x, int y, int z) {
            int[] best = null;
            double least = Double.MAX_VALUE;
            for (int f = 2; f < 6; f++) {
                int sx = x + FX[f], sz = z + FZ[f];
                if (!standing(sx, y, sz)) continue;
                double dx = sx + 0.5D - p().posX, dz = sz + 0.5D - p().posZ, dy = y - p().posY, d = dx * dx + dz * dz + dy * dy;
                if (d < least) {
                    least = d;
                    best = new int[] { sx, y, sz };
                }
            }
            if (best == null) throw new Failed("no cell beside " + x + " " + y + " " + z + " at its height can be stood in (a block under one of them is wanted: the lava is poured from beside)");
            return best;
        }
    }

    /** One block of obsidian cast in a cell. */
    static final class Cast extends Caster {

        private final int x, y, z;
        int[] from;

        Cast(int x, int y, int z) {
            super("cast");
            this.x = x;
            this.y = y;
            this.z = z;
        }

        @Override
        Map<String, Object> run() {
            mustHaveSeen(x, y, z);
            Map<String, Integer> before = Inv.totals(p());
            boolean was = w().getBlock(x, y, z) == Blocks.obsidian;
            cast(x, y, z, from);
            Map<String, Object> m = Agent.yes();
            m.put("cast", new int[] { x, y, z });
            if (was) m.put("note", "obsidian stood there already");
            Map<String, Integer> now = Inv.totals(p());
            m.put("gained", Inv.gained(before, now));
            m.put("lost", Inv.gained(now, before));
            m.put("lavaLeft", buckets(p(), Blocks.flowing_lava));
            return m;
        }
    }

    /**
     * A Nether portal's frame, cast where it is to stand and lit: four wide and five high with the corners left out,
     * ten casts. The bottom two are cast on the ground from before them; each side from a pillar of earth the agent
     * raises under itself beside it, a block and a cast at a time; the top two over two blocks of earth put between
     * the sides' tops, from on top of the frame itself. The earth comes down again (but for two blocks under the
     * sides, where the corners would be), and flint and steel on the bottom lights it.
     */
    static final class Frame extends Caster {

        private final int ax, ay, az, ux, uz;
        private final boolean light;

        /** At a corner of it, on the ground; along x (true) or along z. */
        Frame(int x, int y, int z, boolean alongX, boolean light) {
            super("portal");
            this.ax = x;
            this.ay = y;
            this.az = z;
            this.ux = alongX ? 1 : 0;
            this.uz = alongX ? 0 : 1;
            this.light = light;
        }

        /** The cell so far along the frame and so high in it. */
        private int[] at(int i, int j) {
            return new int[] { ax + i * ux, ay + j, az + i * uz };
        }

        private boolean obsidian(int i, int j) {
            int[] c = at(i, j);
            return w().getBlock(c[0], c[1], c[2]) == Blocks.obsidian;
        }

        private static final int[][] CELLS = { { 1, 0 }, { 2, 0 }, { 0, 1 }, { 0, 2 }, { 0, 3 }, { 3, 1 }, { 3, 2 }, { 3, 3 }, { 1, 4 }, { 2, 4 } };

        @Override
        Map<String, Object> run() {
            World w = w();
            Map<String, Integer> before = Inv.totals(p());
            int start = age;
            int todo = 0;
            for (int[] c : CELLS) if (!obsidian(c[0], c[1])) todo++;
            // ---- the place, and what it takes
            if (w.provider.isHellWorld && todo > 0) throw new Failed("water does not last in this world: a portal's frame is cast where water can lie");
            int side = 0;
            String why = null;
            for (int s = 1; s >= -1 && side == 0; s -= 2) {
                why = site(s);
                if (why == null) side = s;
            }
            if (side == 0) throw new Failed("the place will not do for a portal: " + why);
            int lava = buckets(p(), Blocks.flowing_lava);
            if (lava < todo) throw new Failed(todo + " buckets of lava are wanted (one for each block of the frame not yet cast) and " + lava + " are carried");
            if (todo > 0 && bucket(p(), Blocks.flowing_water) < 0) throw new Failed("no bucket of water is carried (one, poured and taken up again at each cast)");
            if (todo > 0 && Inv.count(p(), fill()) < 8) throw new Failed("8 blocks to build with are wanted (" + fill() + ": two stay under the frame's sides, the rest come back) and " + Inv.count(p(), fill()) + " are carried");
            Spec flint = new Spec("minecraft:flint_and_steel");
            if (light && Inv.count(p(), flint) == 0) throw new Failed("no flint and steel is carried to light it with (\"light\": false builds the frame only)");
            int fx = uz * side, fz = ux * side;

            // ---- the bottom: on the ground, each from before it; and a block under each side
            for (int i = 1; i <= 2; i++) {
                int[] c = at(i, 0);
                if (!obsidian(i, 0)) cast(c[0], c[1], c[2], new int[] { c[0] + fx, c[1], c[2] + fz });
            }
            for (int i = 0; i <= 3; i += 3) {
                int[] c = at(i, 0);
                if (!firm(c[0], c[1], c[2])) put(c);
            }
            // ---- the far side, from a pillar beside it that comes down again
            side(3, 4, true);
            // ---- two blocks between the sides' tops, for the top to be cast on
            for (int i = 2; i >= 1; i--) {
                int[] c = at(i, 3);
                if (!obsidian(1, 4) || !obsidian(2, 4)) if (!firm(c[0], c[1], c[2])) put(c);
            }
            // ---- the near side, and from its pillar on to the top
            if (!obsidian(1, 4) || !obsidian(2, 4)) {
                int mark = raised.size();
                side(0, -1, false);
                int[] top = at(0, 4), mid = at(1, 4), far = at(2, 4);
                if (!obsidian(2, 4)) {
                    stand(mid[0], mid[1], mid[2]);
                    cast(far[0], far[1], far[2], mid);
                }
                if (!obsidian(1, 4)) {
                    stand(top[0], top[1], top[2]);
                    cast(mid[0], mid[1], mid[2], top);
                }
                int[] col = at(-1, 3);
                stand(col[0], col[1], col[2]);
                takeDown(mark);
            } else side(0, -1, true);
            // ---- the blocks under the top out again
            for (int i = 1; i <= 2; i++) {
                int[] c = at(i, 3);
                if (!firm(c[0], c[1], c[2]) || w.getBlock(c[0], c[1], c[2]) == Blocks.obsidian) continue;
                say("clearing the frame");
                Map<String, Object> r = reach(c[0], c[1], c[2], 400, 6000);
                if (ok(r)) r = dig(c[0], c[1], c[2], false, 0);
                if (!ok(r)) throw new Failed("the frame is cast, but the block under its top at " + c[0] + " " + c[1] + " " + c[2] + " could not be taken out: " + r.get("error"));
                collect(c[0] + 0.5D, c[1] + 0.5D, c[2] + 0.5D, 4D, fill(), 100);
            }
            for (int[] c : CELLS) if (!obsidian(c[0], c[1])) throw new Failed("the frame is not whole: no obsidian at " + at(c[0], c[1])[0] + " " + at(c[0], c[1])[1] + " " + at(c[0], c[1])[2]);
            // ---- lit, from before it (and before it the agent is left in any case: the earth it took out fell inside the frame)
            boolean lit = lit();
            int[] b = at(1, 0);
            stand(b[0] + fx, b[1], b[2] + fz);
            if (light && !lit) {
                say("lighting the portal");
                // (Flint and steel strikes a fire here about one time in three, and wears at every stroke: struck till
                // the portal stands, or a fire burns in the frame and makes none of it.)
                int[] in = at(1, 1);
                int strokes = 0;
                for (; strokes < 24 && !lit; strokes++) {
                    if (w.getBlock(in[0], in[1], in[2]).getMaterial() == Material.fire) break;
                    if (!Inv.hold(a, flint)) break;
                    pause(2);
                    MovingObjectPosition hit = Agent.sight(w, a.eye(), b[0], b[1], b[2], a.reach(), 1, null);
                    if (hit == null) throw new Failed("the frame stands, but the top of its bottom at " + b[0] + " " + b[1] + " " + b[2] + " is not in sight to light it");
                    a.look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
                    pause();
                    Packets.place(a.handler, b[0], b[1], b[2], 1, p().inventory.getCurrentItem(), (float) (hit.hitVec.xCoord - b[0]), (float) (hit.hitVec.yCoord - b[1]), (float) (hit.hitVec.zCoord - b[2]));
                    Packets.swing(a.handler);
                    pause(4);
                    lit = lit();
                }
                if (!lit) throw new Failed("the frame stands whole, but " + (Inv.count(p(), flint) == 0 ? "the flint and steel wore out before it lit (" + strokes + " strokes; it lights one time in three here)"
                    : w.getBlock(in[0], in[1], in[2]).getMaterial() == Material.fire ? "the fire lit in it made no portal (something stands inside the frame?)" : strokes + " strokes of flint and steel on its bottom lit nothing"));
            }
            Map<String, Object> m = Agent.yes();
            m.put("frame", new int[] { ax, ay, az, ax + 3 * ux, ay + 4, az + 3 * uz });
            m.put("lit", lit);
            if (lit) m.put("portal", at(1, 1));
            m.put("cast", todo);
            m.put("ticks", age - start);
            Map<String, Integer> now = Inv.totals(p());
            m.put("gained", Inv.gained(before, now));
            m.put("lost", Inv.gained(now, before));
            return m;
        }

        /** A block to build with put into a cell, or the building ends there. */
        private void put(int[] c) {
            say("putting a block at " + c[0] + " " + c[1] + " " + c[2]);
            Map<String, Object> r = place(c[0], c[1], c[2], fill(), -1);
            if (!ok(r)) throw new Failed(r);
        }

        private boolean lit() {
            int[] c = at(1, 1);
            return w().getBlock(c[0], c[1], c[2]) == Blocks.portal;
        }

        /**
         * A side of the frame (three blocks, over the block that stands where the corner would be), cast from a
         * pillar raised beside it: up a block, a cast, three times. With 'down' the pillar is taken down after.
         */
        private void side(int i, int beside, boolean down) {
            if (obsidian(i, 1) && obsidian(i, 2) && obsidian(i, 3) && down) return;
            int mark = raised.size();
            int[] foot = at(beside, 0);
            stand(foot[0], foot[1], foot[2]);
            for (int j = 1; j <= 3; j++) {
                say("building up beside the frame");
                if (!pillar()) throw new Failed("could not build up at " + foot[0] + " " + (foot[1] + j - 1) + " " + foot[2] + " (a block to build with, and room over the head, are wanted)");
                int[] c = at(i, j);
                if (!obsidian(i, j)) cast(c[0], c[1], c[2], at(beside, j));
            }
            if (down) takeDown(mark);
        }

        /** Why the place will not do, working from one side of it (1: the side z or x grows to; -1: the other); null if it will. */
        private String site(int s) {
            World w = w();
            int fx = uz * s, fz = ux * s;
            for (int i = -1; i <= 4; i++) {
                int[] c = at(i, 0);
                if (!w.blockExists(c[0], c[1], c[2])) return "it is not loaded (come nearer)";
                for (int j = -1; j <= 5; j++) {
                    int[] d = at(i, j);
                    if (!Sight.known(w, d[0], d[1], d[2])) return Agent.unseen(d[0], d[1], d[2]);
                }
                if (!firm(c[0], c[1] - 1, c[2])) return "the ground under " + c[0] + " " + c[1] + " " + c[2] + " is not firm (level ground six blocks long is wanted, the frame's four and one beyond each end)";
                for (int j = 0; j <= 5; j++) {
                    int[] d = at(i, j);
                    boolean frame = false;
                    for (int[] f : CELLS) frame |= f[0] == i && f[1] == j;
                    Block b = w.getBlock(d[0], d[1], d[2]);
                    if (frame && b == Blocks.obsidian) continue;
                    // (What a run cut short left standing: the blocks under the sides and under the top.)
                    if ((j == 0 && (i == 0 || i == 3) || j == 3 && (i == 1 || i == 2)) && firm(d[0], d[1], d[2])) continue;
                    if (b == Blocks.portal) continue;
                    if (!gives(w, d[0], d[1], d[2]) || b.getMaterial().isLiquid()) return "there is " + Agent.blockName(b) + " at " + d[0] + " " + d[1] + " " + d[2] + " (six blocks along, six up must be clear)";
                }
            }
            for (int i = 0; i <= 3; i++) {
                int[] c = at(i, 0);
                if (!standing(c[0] + fx, c[1], c[2] + fz)) return "no standing before it at " + (c[0] + fx) + " " + c[1] + " " + (c[2] + fz);
            }
            return null;
        }
    }

    // ---------------------------------------------------------------------------------------------- going through

    /** A portal's cell near a place: the lowest of the nearest column of them; null with none in the loaded world round it. */
    static int[] nearest(EntityPlayerMP p, int radius) {
        Scan.Found f = Scan.find(p, new Spec("minecraft:portal"), radius, 0, 255, 16, false);
        if (f.hits.isEmpty()) return null;
        Scan.Hit h = f.hits.get(0);
        int y = h.y;
        while (y > 1 && Sight.block(p.worldObj, h.x, y - 1, h.z) == Blocks.portal) y--;
        return new int[] { h.x, y, h.z };
    }

    /**
     * Through a portal to the other world: gone to, walked into and stood in till the world is another (four seconds
     * for one in survival), then walked out of on the far side, so that the next to come finds it free and a way can
     * be reckoned from where the agent stands.
     */
    static final class Through extends Skill {

        private final int[] at;
        private final int radius, ticks;
        /** Where to step out to on the far side, its feet; null: anywhere clear of the portal, the nearest. */
        int[] to;
        /** Not a step on the far side: it stays standing in the portal, which does nothing to one who has not left it. */
        boolean stay;

        Through(int[] at, int radius, int ticks) {
            super("through");
            this.at = at;
            this.radius = radius;
            this.ticks = ticks;
        }

        /** A place to stand with no portal in it or beside it. */
        private Pathfinder.Goal clear() {
            return new Pathfinder.Goal() {

                @Override
                public boolean met(Pathfinder.Node n) {
                    if (n.kind != Pathfinder.STAND) return false;
                    World w = w();
                    // (Nor where another stands: several come through one portal, and each steps out to a place of its own.)
                    for (Object o : w.playerEntities) {
                        EntityPlayerMP q = (EntityPlayerMP) o;
                        if (q != p() && Terrain.floor(q.posX) == n.x && Terrain.floor(q.posZ) == n.z && Math.abs(q.posY - n.feet) < 2D && Agent.aware(p(), q)) return false;
                    }
                    for (int dx = -1; dx <= 1; dx++) for (int dz = -1; dz <= 1; dz++) for (int dy = 0; dy <= 1; dy++) {
                        Block b = Sight.block(w, n.x + dx, n.y + dy, n.z + dz); // (one that was never seen keeps nobody away)
                        if (b != null && b.getMaterial() == Material.portal) return false;
                    }
                    return true;
                }

                @Override
                public double left(Pathfinder.Node n) {
                    return 0D;
                }
            };
        }

        /**
         * The walk into the portal. It ends where the world changes, which may be at the first touch: one who came
         * through a portal a moment ago, or has just come back from dying, is kept from harm for a while by this
         * pack, and whom nothing harms a portal takes at once.
         */
        private Map<String, Object> into(int[] c, String words, int dim, int ticks) {
            Navigate n = new Navigate(Pathfinder.near(c[0] + 0.5D, (double) c[1], c[2] + 0.5D, 0.3D), words, 3D, false, ticks);
            n.portals = true;
            n.nodes = 6000;
            Map<String, Object> r = null;
            try {
                while (r == null && p().dimension == dim) {
                    r = n.tick(a);
                    n.age++;
                    if (r == null) pause();
                }
            } catch (IllegalArgumentException | IllegalStateException e) {
                r = Agent.no(e.getMessage());
            } finally {
                n.stop(a);
            }
            return r;
        }

        /** Why the cell to step out to will not do, by what is seen of it from the portal; null: it will. */
        private String unfit() {
            World w = w();
            boolean beside = false;
            for (int dx = -3; dx <= 3; dx++) for (int dz = -3; dz <= 3; dz++) for (int dy = -1; dy <= 1; dy++) {
                Block b = Sight.block(w, to[0] + dx, to[1] + dy, to[2] + dz);
                if (b == null) {
                    // (What nobody has seen may be lava: beside the feet, and what the nine stand on. Not what lies under a whole block that has been
                    // seen, a wall of cobblestone say: nobody steps down there, and from inside the portal it is never to be seen.)
                    Block over = dy == -1 && (dx != 0 || dz != 0) ? Sight.block(w, to[0] + dx, to[1], to[2] + dz) : null;
                    boolean shut = over != null && over.isOpaqueCube() && over.getMaterial().blocksMovement();
                    if (dy <= 0 && Math.abs(dx) <= 1 && Math.abs(dz) <= 1 && !shut) return "nobody has seen what is at " + (to[0] + dx) + " " + (to[1] + dy) + " " + (to[2] + dz) + ", beside it";
                    continue;
                }
                if (b == Blocks.portal) beside = true;
                if (Math.abs(dx) <= 1 && Math.abs(dz) <= 1 && b.getMaterial() == Material.lava) return "lava is beside it, at " + (to[0] + dx) + " " + (to[1] + dy) + " " + (to[2] + dz);
            }
            if (!beside) return "it is not beside the portal (3 blocks at the most)";
            // (Room for the feet and the head: a block in it was climbed onto.)
            for (int dy = 0; dy <= 1; dy++) {
                Block b = Sight.block(w, to[0], to[1] + dy, to[2]);
                if (b == null) return "nobody has seen what is at the height of the head there";
                if (b.getMaterial().blocksMovement()) return Agent.blockName(b) + " is in the way, at " + to[0] + " " + (to[1] + dy) + " " + to[2];
            }
            Block under = Sight.block(w, to[0], to[1] - 1, to[2]);
            return under.getMaterial().blocksMovement() ? null : "there is nothing to stand on (" + Agent.blockName(under) + ")";
        }

        private Map<String, Object> out() {
            Navigate n = new Navigate(clear(), "clear of the portal", 3D, false, 200);
            n.nodes = 3000;
            return sub(n);
        }

        @Override
        Map<String, Object> run() {
            int end = age + ticks;
            int dim = p().dimension;
            double[] from = { Agent.r(p().posX), Agent.r(p().posY), Agent.r(p().posZ) };
            int[] c = at != null ? at : nearest(p(), radius);
            if (c == null) throw new Failed("no portal within " + radius + " blocks (in what is loaded round the agent)");
            World w = w();
            mustHaveSeen(c[0], c[1], c[2]);
            Block seen = Sight.block(w, c[0], c[1], c[2]);
            if (seen != Blocks.portal) throw new Failed("there is no portal at " + c[0] + " " + c[1] + " " + c[2] + " (" + Agent.blockName(seen) + ": a frame not lit?)");
            while (c[1] > 1 && Sight.block(w, c[0], c[1] - 1, c[2]) == Blocks.portal) c[1]--;
            String words = "the portal at " + c[0] + " " + c[1] + " " + c[2];
            Map<String, Object> r = null;
            for (int tries = 0; tries < 3 && p().dimension == dim && age < end; tries++) {
                if (tries > 0 || !Terrain.inPortal(p())) {
                    if (Terrain.inPortal(p())) {
                        // (Come out of it and never left it, the portal does nothing for the one standing in it: out, and in again.)
                        out();
                        pause(20);
                    }
                    say("going to " + words);
                    double dx = c[0] + 0.5D - p().posX, dy = c[1] - p().posY, dz = c[2] + 0.5D - p().posZ;
                    if (dx * dx + dy * dy + dz * dz > 9D) {
                        r = travel(Pathfinder.near(c[0] + 0.5D, (double) c[1], c[2] + 0.5D, 2.5D), c[0] + 0.5D, (double) c[1], c[2] + 0.5D, words, Math.max(100, end - age));
                        land();
                        dx = c[0] + 0.5D - p().posX;
                        dy = c[1] - p().posY;
                        dz = c[2] + 0.5D - p().posZ;
                        if (!ok(r) && dx * dx + dy * dy + dz * dz > 25D) return r;
                    }
                    if (p().dimension != dim) break;
                    // (Come to it: whether it still burns is seen from here.)
                    if (Sight.inView(p(), c[0], c[1], c[2]) && w.getBlock(c[0], c[1], c[2]) != Blocks.portal) throw new Failed(words + " is gone");
                    r = into(c, words, dim, Math.max(100, end - age));
                    if (p().dimension != dim) break;
                    if (!ok(r) && !Terrain.inPortal(p())) return r;
                }
                say("standing in " + words);
                for (int i = 0; i < 140 && p().dimension == dim; i++) pause();
            }
            if (p().dimension == dim) throw new Failed("stood in " + words + " and stayed in this world (does the server allow the Nether?)");
            // The far side: on its feet, and out from between the portal's posts.
            for (int i = 0; i < 60 && !(p().onGround && w().blockExists(Terrain.floor(p().posX), 64, Terrain.floor(p().posZ))); i++) pause();
            pause(5);
            int[] here = nearest(p(), 8);
            Map<String, Object> o = null;
            if (to != null) {
                // (No other place will do: what lies round the portal may be a drop or lava, and whoever named the cell knows it.)
                say("stepping out of the portal to " + to[0] + " " + to[1] + " " + to[2]);
                // (A look at it first, as anybody takes who steps out of a portal over there.)
                a.look(to[0] + 0.5D, to[1], to[2] + 0.5D);
                pause(20);
                String no = unfit();
                if (no != null) o = Agent.no(no);
                else {
                    Navigate n = new Navigate(Pathfinder.near(to[0] + 0.5D, (double) to[1], to[2] + 0.5D, 0.6D), "the place to step out to", 3D, false, 200);
                    n.nodes = 400; // (A step or two, and no way round about.)
                    n.whole = true;
                    o = sub(n);
                }
            } else if (!stay) {
                say("stepping out of the portal");
                o = out();
            }
            Map<String, Object> m = Agent.yes();
            m.put("dimension", p().dimension);
            m.put("pos", new double[] { Agent.r(p().posX), Agent.r(p().posY), Agent.r(p().posZ) });
            m.put("from", from);
            m.put("fromDimension", dim);
            m.put("through", c);
            if (here != null) m.put("portal", here);
            if (o != null && !ok(o)) m.put("note", to == null ? "arrived, but found no place to stand clear of the portal: " + o.get("error")
                : "arrived, but did not come to " + to[0] + " " + to[1] + " " + to[2] + ": " + o.get("error"));
            if (Terrain.inPortal(p())) m.put("inPortal", true);
            return m;
        }
    }
}
