package com.philipxjm.agents;

import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.MathHelper;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.world.World;

/** The tasks of the first cut: the fewest that show a body can do what a player's does. */
final class Tasks {

    private Tasks() {}

    /**
     * Make for air: a body under water whose breath is all but out, where floating up has not brought it to air (a
     * bank hangs over it, it dug itself into a lake's bed and the water came after). The nearest cell with air at
     * the head is found through the water and the open, and swum to; where there is none to be reached, what is
     * over the head is broken till there is.
     */
    static final class Surface extends Task {

        private static final int FAR = 10, AIR = 60, SHUT_IN = 160;
        private java.util.List<int[]> way;
        /** When a way is looked for again, none having been found: each look may go through thousands of cells. */
        private int at, since, next;
        private Unbury dig;

        Surface() {
            super("surface");
            drives = true;
        }

        private static boolean wet(EntityPlayerMP p) {
            return p.isInsideOfMaterial(net.minecraft.block.material.Material.water);
        }

        static boolean wanted(EntityPlayerMP p) {
            if (p.getAir() >= SHUT_IN || !wet(p) || Mire.in(p)) return false;
            // (Shut in, the way out has to be dug, and that takes its time under water: begun with half the air left.)
            return p.getAir() < AIR || p.getAir() % 20 == 0 && find(p) == null;
        }

        private static boolean open(World w, int x, int y, int z) {
            // (A lily pad is a plant by its stuff and a lid by its shape: a body floats up against it with its eyes still under.)
            Block b = w.getBlock(x, y, z);
            return !b.getMaterial()
                .blocksMovement() && !Mire.drags(w, b) && b.getCollisionBoundingBoxFromPool(w, x, y, z) == null;
        }

        private static boolean air(World w, int x, int y, int z) {
            return !w.getBlock(x, y, z)
                .getMaterial()
                .isLiquid() && open(w, x, y, z);
        }

        /** The cells from where the body is to the nearest it can breathe in (its head's cell air), through cells a body fits in; or null. */
        private static java.util.List<int[]> find(EntityPlayerMP p) {
            World w = p.worldObj;
            int sx = MathHelper.floor_double(p.posX), sy = MathHelper.floor_double(p.boundingBox.minY + 0.01D), sz = MathHelper.floor_double(p.posZ);
            java.util.Map<Long, int[]> from = new java.util.HashMap<>();
            java.util.ArrayDeque<int[]> q = new java.util.ArrayDeque<>();
            int[] start = { sx, sy, sz };
            from.put(key(start), start);
            q.add(start);
            int[][] steps = { { 0, 1, 0 }, { 1, 0, 0 }, { -1, 0, 0 }, { 0, 0, 1 }, { 0, 0, -1 }, { 0, -1, 0 } };
            while (!q.isEmpty() && from.size() < 4000) {
                int[] c = q.poll();
                if (air(w, c[0], c[1] + 1, c[2]) && (c != start || !wet(p))) {
                    java.util.LinkedList<int[]> path = new java.util.LinkedList<>();
                    for (int[] n = c; n != start; n = from.get(key(n))) path.addFirst(n);
                    return path;
                }
                for (int[] d : steps) {
                    int[] n = { c[0] + d[0], c[1] + d[1], c[2] + d[2] };
                    if (Math.abs(n[0] - sx) > FAR || Math.abs(n[1] - sy) > FAR + 6 || Math.abs(n[2] - sz) > FAR) continue;
                    if (from.containsKey(key(n)) || !open(w, n[0], n[1], n[2]) || !open(w, n[0], n[1] + 1, n[2])) continue;
                    from.put(key(n), c);
                    q.add(n);
                }
            }
            return null;
        }

        private static long key(int[] c) {
            return ((long) (c[0] & 0x3FFFFFF) << 38) | ((long) (c[2] & 0x3FFFFFF) << 12) | (c[1] & 0xFFF);
        }

        @Override
        Map<String, Object> tick(Agent a) {
            EntityPlayerMP p = a.player;
            World w = p.worldObj;
            if (!wet(p)) return Agent.yes();
            if (++since > 600) return Agent.no("no air was come to");
            if (dig != null) {
                // (What is over the head is being broken: from the ground, if it is in reach from there, for afloat it takes five times as long.)
                a.forward = 0F;
                a.jump = dig.cell != null && dig.cell[1] - p.posY - p.getEyeHeight() > 3.5D;
                Map<String, Object> dug = dig.tick(a);
                // (What cannot be broken now cannot be in the next tick either.)
                if (dug != null && !Boolean.TRUE.equals(dug.get("ok"))) next = since + 10;
                if (dug != null || dig.cell == null) dig = null;
                return null;
            }
            if (since >= next && (way == null || at >= way.size() || since % 40 == 0)) {
                way = find(p);
                at = 0;
                if (way == null) {
                    // Shut in: up through what is overhead.
                    int x = MathHelper.floor_double(p.posX), z = MathHelper.floor_double(p.posZ);
                    int eye = MathHelper.floor_double(p.posY + p.getEyeHeight());
                    for (int y = eye; y < 256 && y <= eye + 3; y++) {
                        if (open(w, x, y, z)) continue;
                        dig = new Unbury();
                        dig.lid = true;
                        dig.cell = new int[] { x, y, z };
                        dig.block = w.getBlock(x, y, z);
                        Inv.Tool tool = Inv.best(p, x, y, z);
                        if (tool.slot >= 0) Inv.hold(a, tool.slot);
                        a.look(x + 0.5D, y + 0.5D, z + 0.5D);
                        break;
                    }
                    if (dig == null) next = since + 10;
                }
            }
            if (way == null || way.isEmpty()) {
                a.forward = 0F;
                a.jump = true;
                return null;
            }
            int[] c = way.get(at);
            double dx = c[0] + 0.5D - p.posX, dz = c[2] + 0.5D - p.posZ, dy = c[1] - p.boundingBox.minY;
            double h = Math.sqrt(dx * dx + dz * dz);
            if (h < 0.3D && Math.abs(dy) < 0.6D) {
                at++;
                return null;
            }
            if (h > 0.05D) a.look(c[0] + 0.5D, p.posY + p.getEyeHeight(), c[2] + 0.5D);
            a.forward = h > 0.2D ? 1F : 0F;
            a.jump = dy > -0.2D;
            return null;
        }

        @Override
        void stop(Agent a) {
            a.forward = 0F;
            a.jump = false;
        }
    }

    /**
     * Dig the head out of what came down on it (gravel, sand): a body's own doing, before whatever it was at, as
     * its breath is. The block the head is in is broken with what is in hand, and the next, till the head is free.
     */
    static final class Unbury extends Task {

        int[] cell;
        Block block;
        /** The block to break is one over the head, not one the head is in: this block, and then done. */
        boolean lid;
        private float progress;
        private boolean begun;
        int dug;

        Unbury() {
            super("unbury");
        }

        /** The cell a body's head is stuck in, if it is (what the game suffocates it for), or the quicksand it is in. */
        static int[] cell(EntityPlayerMP p) {
            for (int i = 0; i < 8; i++) {
                double fx = ((i >> 0) % 2 - 0.5D) * p.width * 0.8D, fy = ((i >> 1) % 2 - 0.5D) * 0.1D, fz = ((i >> 2) % 2 - 0.5D) * p.width * 0.8D;
                int x = MathHelper.floor_double(p.posX + fx), y = MathHelper.floor_double(p.posY + p.getEyeHeight() + fy), z = MathHelper.floor_double(p.posZ + fz);
                if (p.worldObj.getBlock(x, y, z)
                    .isNormalCube()) return new int[] { x, y, z };
            }
            return Terrain.caught(p); // (no way out of quicksand but to dig oneself free: the head first, then down to the feet)
        }

        @Override
        Map<String, Object> tick(Agent a) {
            EntityPlayerMP p = a.player;
            World w = p.worldObj;
            // (Only while the head is in it: a body pushed out of what it was set down in, a portal's post, lets the post be.)
            int[] in = lid ? cell : cell(p);
            if (lid && (cell == null || w.getBlock(cell[0], cell[1], cell[2]) != block)) return Agent.yes();
            if (cell != null && (in == null || in[0] != cell[0] || in[1] != cell[1] || in[2] != cell[2])) {
                if (begun) Packets.dig(a.handler, Packets.DIG_ABORT, cell[0], cell[1], cell[2], 0);
                cell = null;
            }
            if (cell == null) {
                cell = in;
                if (cell == null) return Agent.yes();
                block = w.getBlock(cell[0], cell[1], cell[2]);
                progress = 0F;
                begun = false;
            }
            if (w.getBlock(cell[0], cell[1], cell[2]) != block) {
                cell = null; // gone (or another come down in its place): looked at again
                return null;
            }
            float speed = block.getPlayerRelativeBlockHardness(p, w, cell[0], cell[1], cell[2]);
            if (speed <= 0F) return Agent.no(Agent.blockName(block) + " cannot be broken");
            if (!begun) {
                if (a.hitDelay > 0) return null;
                Packets.dig(a.handler, Packets.DIG_START, cell[0], cell[1], cell[2], 0);
                Packets.swing(a.handler);
                begun = true;
                if (speed >= 1F) {
                    dug++;
                    cell = null;
                }
                return null;
            }
            progress += speed;
            Packets.swing(a.handler);
            if (progress < 1F) return null;
            Packets.dig(a.handler, Packets.DIG_FINISH, cell[0], cell[1], cell[2], 0);
            a.hitDelay = 5;
            dug++;
            cell = null;
            return null;
        }
    }

    /** Hold the controls as given for some ticks, then let go. (All let go: a wait.) */
    static final class Hold extends Task {

        private final float forward, strafe;
        private final boolean jump, sneak, sprint;
        private final int ticks;

        Hold(float forward, float strafe, boolean jump, boolean sneak, boolean sprint, int ticks) {
            super("hold");
            this.forward = Math.max(-1F, Math.min(1F, forward));
            this.strafe = Math.max(-1F, Math.min(1F, strafe));
            this.jump = jump;
            this.sneak = sneak;
            this.sprint = sprint;
            this.ticks = ticks;
        }

        @Override
        Map<String, Object> tick(Agent a) {
            if (age >= ticks) return a.state();
            a.forward = forward;
            a.strafe = strafe;
            a.jump = jump;
            a.sneak = sneak;
            a.sprint = sprint;
            return null;
        }

        @Override
        void stop(Agent a) {
            a.forward = a.strafe = 0F;
            a.jump = a.sneak = a.sprint = false;
        }
    }

    /**
     * Walk straight at a point till within range of it, jumping at what stands in the way and swimming up in water.
     * No path is found: this is the stand-in a pathfinder takes the place of.
     */
    static final class Walk extends Task {

        private final double x, z, range;
        private final boolean sprint;
        private final int maxTicks;
        private double markX, markZ;
        private int markAge;
        /** Stopped before what would hurt it or hold it, where that was seen (an order from outside; the steps of a way were looked over already). */
        boolean wary;

        Walk(double x, double z, double range, boolean sprint, int maxTicks) {
            super("walk");
            this.x = x;
            this.z = z;
            this.range = Math.max(0.05D, range);
            this.sprint = sprint;
            this.maxTicks = maxTicks;
        }

        @Override
        Map<String, Object> tick(Agent a) {
            EntityPlayerMP p = a.player;
            double dx = x - p.posX, dz = z - p.posZ;
            double d = Math.sqrt(dx * dx + dz * dz);
            // Arrived is there and at rest: a body let go at a walk slides on a quarter block (further on ice).
            double speed = Math.sqrt(p.motionX * p.motionX + p.motionZ * p.motionZ);
            float slide = !p.onGround ? 0.91F
                : p.worldObj.getBlock(MathHelper.floor_double(p.posX), MathHelper.floor_double(p.boundingBox.minY) - 1, MathHelper.floor_double(p.posZ)).slipperiness * 0.91F;
            double coast = speed / (1D - Math.min(slide, 0.99F));
            if (d <= range && speed < 0.003D) return over(a, true, null);
            if (age >= maxTicks) return over(a, false, "out of time, " + Agent.r(d) + " short");
            if (d <= range || coast >= d - range * 0.5D) {
                // Let go and slide in (or back, by the steps below, if the slide goes past).
                a.forward = a.strafe = 0F;
                a.jump = a.sprint = a.sneak = false;
                return null;
            }
            if (age == 0 || age - markAge >= 60) {
                if (age > 0 && Math.abs(p.posX - markX) + Math.abs(p.posZ - markZ) < 0.3D) return over(a, false, "stuck, " + Agent.r(d) + " short");
                markX = p.posX;
                markZ = p.posZ;
                markAge = age;
            }
            String harm = wary ? ahead(p, dx / d, dz / d, d) : null;
            if (harm != null) {
                stop(a);
                return over(a, false, harm + " in the way, " + Agent.r(d) + " short: 'goto' looks for a way round it");
            }
            p.rotationYaw = (float) (Math.atan2(-dx, dz) * 180D / Math.PI);
            p.rotationPitch = 0F;
            a.forward = 1F;
            a.strafe = 0F;
            a.sprint = sprint && d > 2D;
            a.sneak = d < 0.4D;   // the last of it at a creep
            a.jump = p.isInWater() || p.isCollidedHorizontally && p.onGround && !a.brink(p);   // (no jump by a shaft: it is not held back in the air)
            return null;
        }

        /** What a step or two on would do it harm, as far as was seen: at the feet, at the head, or under where the ground ends. */
        private String ahead(EntityPlayerMP p, double ux, double uz, double d) {
            Terrain t = new Terrain(p, true);
            int y = MathHelper.floor_double(p.boundingBox.minY + 0.01D);
            // (In it already: any way out is a good one.)
            if (Terrain.caught(p) != null || Mire.in(p) || p.isBurning() || p.handleLavaMovement()) return null;
            double far = Math.min(d, sprint ? 2.2D : 1.3D);
            for (double s = 0.4D; s <= far + 0.01D; s += 0.3D) for (int side = -1; side <= 1; side++) {
                int cx = MathHelper.floor_double(p.posX + ux * s - uz * 0.3D * side), cz = MathHelper.floor_double(p.posZ + uz * s + ux * 0.3D * side);
                for (int cy = y + 1; cy > y - 24; cy--) {
                    Terrain.Cell c = t.cell(cx, cy, cz);
                    if (c.is(Terrain.HAZARD)) return Agent.blockName(c.block) + " at " + cx + " " + cy + " " + cz;
                    if (cy <= y && (c.is(Terrain.UNLOADED) || !c.is(Terrain.EMPTY) || c.is(Terrain.WATER))) break;
                }
            }
            return null;
        }

        private Map<String, Object> over(Agent a, boolean arrived, String why) {
            Map<String, Object> m = arrived ? Agent.yes() : Agent.no(why);
            m.put("arrived", arrived);
            m.put("ticks", age);
            m.put("pos", new double[] { Agent.r(a.player.posX), Agent.r(a.player.posY), Agent.r(a.player.posZ) });
            return m;
        }

        @Override
        void stop(Agent a) {
            a.forward = a.strafe = 0F;
            a.jump = a.sprint = a.sneak = false;
        }
    }

    /**
     * Break a block as a client does: say the dig has begun, swing at it each tick for as long as the block takes with
     * what is in hand, say it is done. (The server keeps its own count, and breaks nothing said to be done too soon.)
     */
    static final class Dig extends Task {

        private final int x, y, z, maxTicks;
        private Block block;
        private int meta, side, digTicks;
        private float progress;
        private boolean begun, finished;
        /** Whether it may break what somebody built (the player asked for just this block to go). */
        private final boolean built;

        Dig(int x, int y, int z, int maxTicks) {
            this(x, y, z, maxTicks, false);
        }

        Dig(int x, int y, int z, int maxTicks, boolean built) {
            super("dig");
            this.x = x;
            this.y = y;
            this.z = z;
            this.maxTicks = maxTicks;
            this.built = built;
        }

        @Override
        Map<String, Object> tick(Agent a) {
            EntityPlayerMP p = a.player;
            World w = p.worldObj;
            if (!begun) {
                if (a.hitDelay > 0) return null;
                if (!built) {
                    String kept = Built.guard(w, x, y, z);
                    if (kept != null) throw new IllegalStateException(kept + ": it is left standing (broken only at a player's word, with \"built\": true)");
                }
                MovingObjectPosition hit = a.aim(x, y, z, -1);
                block = w.getBlock(x, y, z);
                meta = w.getBlockMetadata(x, y, z);
                side = hit.sideHit;
                boolean creative = p.theItemInWorldManager.isCreative();
                float speed = block.getPlayerRelativeBlockHardness(p, w, x, y, z);
                if (!creative && speed <= 0F) throw new IllegalArgumentException(Agent.blockName(block) + " cannot be broken with what is in hand");
                if (!creative && speed < 1F && 1F / speed > maxTicks) throw new IllegalArgumentException(
                    Agent.blockName(block) + " would take " + (int) Math.ceil(1F / speed) + " ticks with what is in hand (the limit given: " + maxTicks + ")");
                Packets.dig(a.handler, Packets.DIG_START, x, y, z, side);
                Packets.swing(a.handler);
                begun = true;
                if (creative) {
                    a.hitDelay = 5;
                    return over(a, w);
                }
                if (speed >= 1F) return over(a, w); // broken at a touch
                return null;
            }
            if (!same(w)) throw new IllegalStateException("the block changed under the dig");
            a.aim(x, y, z, -1); // still in reach, still in sight
            progress += block.getPlayerRelativeBlockHardness(p, w, x, y, z);
            digTicks++;
            Packets.swing(a.handler);
            if (progress < 1F) return null;
            // (Somebody may have come to stand on it since the dig began, the digger too.)
            String felled = Skill.felled(p, x, y, z, a.bear);
            if (felled != null) {
                Packets.dig(a.handler, Packets.DIG_ABORT, x, y, z, side);
                finished = true;
                return Agent.no(felled + " on the " + Agent.blockName(block) + " at " + x + " " + y + " " + z + ", and no ground near has been seen under it: it is left standing");
            }
            Packets.dig(a.handler, Packets.DIG_FINISH, x, y, z, side);
            a.hitDelay = 5;
            return over(a, w);
        }

        /** Whether the block dug at is still there. (Redstone ore lights up at a touch, and is another block to the game till it goes out.) */
        private boolean same(World w) {
            Block now = w.getBlock(x, y, z);
            return w.getBlockMetadata(x, y, z) == meta && (now == block || Agent.blockName(now)
                .replace("lit_", "")
                .equals(Agent.blockName(block)
                    .replace("lit_", "")));
        }

        private Map<String, Object> over(Agent a, World w) {
            finished = true;
            boolean broken = !same(w);
            Map<String, Object> m = broken ? Agent.yes() : Agent.no("the server did not break it (protected, or a mod said no)");
            m.put("broken", broken);
            m.put("block", Agent.blockName(block));
            m.put("meta", meta);
            m.put("ticks", digTicks);
            return m;
        }

        @Override
        void stop(Agent a) {
            if (begun && !finished) Packets.dig(a.handler, Packets.DIG_ABORT, x, y, z, side);
        }
    }

    /**
     * Use the item in hand on nothing (eat, drink, draw a bow) and keep at it: till the use ends of itself, or for the
     * ticks given and then let go.
     */
    static final class UseItem extends Task {

        private final int release;
        private boolean begun;

        /** release: let go after this many ticks; 0, wait for the use to end of itself. */
        UseItem(int release) {
            super("use");
            this.release = release;
        }

        @Override
        Map<String, Object> tick(Agent a) {
            EntityPlayerMP p = a.player;
            if (!begun) {
                if (p.inventory.getCurrentItem() == null) throw new IllegalArgumentException("nothing in hand");
                Packets.useItem(a.handler, p.inventory.getCurrentItem());
                begun = true;
                if (!p.isUsingItem()) return over(a);
                return null;
            }
            if (!p.isUsingItem()) return over(a);
            if (release > 0 && age >= release || age >= 200) {
                Packets.dig(a.handler, Packets.RELEASE_USE, 0, 0, 0, 255);
                return over(a);
            }
            return null;
        }

        private Map<String, Object> over(Agent a) {
            Map<String, Object> m = a.state();
            m.put("ticks", age);
            return m;
        }

        @Override
        void stop(Agent a) {
            if (begun && a.player.isUsingItem()) Packets.dig(a.handler, Packets.RELEASE_USE, 0, 0, 0, 255);
        }
    }
}
