package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.entity.Entity;
import net.minecraft.entity.EntityList;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.item.EntityItem;
import net.minecraft.entity.monster.IMob;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.network.NetHandlerPlayServer;
import net.minecraft.server.MinecraftServer;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.util.Vec3;
import net.minecraft.world.World;

import cpw.mods.fml.relauncher.ReflectionHelper;

/**
 * One agent: a player entity, and the part of a client the server cannot do without. Each tick it turns what is held
 * down (forward, jump, sneak) into movement by the game's own physics, as a client does for its player, and sees to
 * what that movement costs (hunger, a fall's damage, the chunks loaded round it). What it does to the world goes
 * through {@link Packets}; before that, the checks a client makes and a server only half repeats are made here: a
 * block must be within arm's reach of the eye and in plain sight of it.
 */
final class Agent {

    /** The server heeds no block click from a player it has moved and not heard back from; an agent has heard. */
    private static final Field HAS_MOVED = ReflectionHelper.findField(NetHandlerPlayServer.class, "hasMoved", "field_147380_r");

    final String name;
    final AgentConnection conn;
    final NetHandlerPlayServer handler;
    /** The body. Not final: a death's respawn is a new entity. */
    EntityPlayerMP player;

    float forward, strafe;
    boolean jump, sneak, sprint;
    /** The dropped things it has taken up since an order last asked ({@link Skill}), by their entity ids. */
    final java.util.Set<Integer> took = new java.util.HashSet<>();
    Task task;
    /** The body's own doing, before the task: its head dug out of what came down on it, a way swum to air when its breath is all but out. */
    Task reflex;
    /** Ticks till a way out of what drags it down is looked for again, none having been found. */
    private int mired;
    int unburied;
    /** The task before, over: its answer can be asked for again. */
    Task last;
    /** Ticks till the next block may be hit: a client rests five after each block it breaks. */
    int hitDelay;
    /** The doors and gates it opened on its way and has not yet shut behind it ({@link Navigate#shutBehind}). */
    final List<Navigate.Door> doors = new ArrayList<>();
    /** Its part of the time to think. */
    final Load.Think think = new Load.Think();
    /** Ticks with nothing to do. */
    int idle;
    int deaths;
    /** What last hurt it (the game's name for the cause: lava, inFire, fall, inWall, starve, a mod's own), how much, and when (the world's ticks). */
    String hurtBy;
    float hurtAmount;
    long hurtAt;
    private short action;
    private boolean wasAlive = true;

    Agent(String name, AgentConnection conn, NetHandlerPlayServer handler) {
        this.name = name;
        this.conn = conn;
        this.handler = handler;
        this.player = handler.playerEntity;
    }

    // ---------------------------------------------------------------------------------------------- the tick

    void tick() throws Exception {
        player = handler.playerEntity;
        if (hitDelay > 0) hitDelay--;
        boolean alive = alive();
        if (wasAlive && !alive) {
            deaths++;
            AgentLog.info(name + " died at " + r(player.posX) + " " + r(player.posY) + " " + r(player.posZ) + " in dimension " + player.dimension + (hurtBy == null ? "" : " (" + hurtBy + ")"));
            Line.tell("died", "name", name, "by", hurtBy, "dimension", player.dimension, "pos", new double[] { r(player.posX), r(player.posY), r(player.posZ) });
            fail("died");
        }
        wasAlive = alive;
        long at = System.nanoTime();
        if (alive) Sight.look(player);
        Load.add(Load.EYES, -at + (at = System.nanoTime()));
        // A body's own care for its head: what comes down on it is dug away before anything else is gone on with.
        if (alive && reflex == null && Tasks.Unbury.cell(player) != null) {
            reflex = new Tasks.Unbury();
            boolean sunk = Terrain.caught(player) != null;
            if (sunk) { // (not a step further into it)
                forward = strafe = 0F;
                jump = false;
            }
            AgentLog.info(name + (sunk ? " is in quicksand at " : " is buried at ") + r(player.posX) + " " + r(player.posY) + " " + r(player.posZ) + (sunk ? ": digging itself free" : ": digging its head out"));
        }
        // In what drags a body down, crude oil: out of it at once, by the way there is. (And not over and over where there is none.)
        if (mired > 0) mired--;
        if (alive && reflex == null && mired == 0 && !player.capabilities.isCreativeMode && Mire.in(player)) {
            reflex = new Mire();
            forward = strafe = 0F;
            jump = false;
            AgentLog.info(name + " is in oil, or the like of it, at " + r(player.posX) + " " + r(player.posY) + " " + r(player.posZ) + ": making its way out");
        }
        // And for its breath: under water with the air nearly out and none straight above (a bank's overhang, a
        // hole dug into a lake's bed), a way to air is found and swum, or dug.
        if (alive && reflex == null && Tasks.Surface.wanted(player)) {
            reflex = new Tasks.Surface();
            forward = strafe = 0F;
            jump = false;
            AgentLog.info(name + " is out of breath at " + r(player.posX) + " " + r(player.posY) + " " + r(player.posZ) + ": making for air");
        }
        if (reflex != null) {
            Map<String, Object> over;
            try {
                over = alive ? reflex.tick(this) : no("died");
            } catch (RuntimeException e) {
                over = no(String.valueOf(e.getMessage()));
            }
            if (!alive) reflex.stop(this);
            if (over != null) {
                String bad = Boolean.TRUE.equals(over.get("ok")) ? "" : ": " + over.get("error");
                if (reflex instanceof Tasks.Unbury) {
                    AgentLog.info(name + " dug " + ((Tasks.Unbury) reflex).dug + " blocks off itself" + bad);
                    unburied += ((Tasks.Unbury) reflex).dug;
                } else if (reflex instanceof Mire) {
                    AgentLog.info(name + " is done with the oil at " + r(player.posX) + " " + r(player.posY) + " " + r(player.posZ) + bad);
                    forward = strafe = 0F;
                    jump = false;
                    if (!bad.isEmpty()) mired = 40;
                } else {
                    AgentLog.info(name + " came up for air at " + r(player.posX) + " " + r(player.posY) + " " + r(player.posZ) + bad);
                    forward = strafe = 0F;
                    jump = false;
                }
                reflex = null;
            }
        } else if (task != null) {
            Task t = task;
            Map<String, Object> result;
            try {
                result = t.tick(this);
                t.age++;
            } catch (IllegalArgumentException | IllegalStateException e) {
                result = no(e.getMessage());
            }
            if (result != null && task == t) {
                task = null;
                t.stop(this);
                t.done.complete(result);
                if (!t.courtesy) {
                    last = t;
                    Agents.finished(this, t, result);
                }
            }
        }
        // Left with nothing to do in a doorway (the last thing it reached for was in reach from there): a step aside.
        if (task != null && !task.courtesy || reflex != null || !alive) idle = 0;
        else if (task == null && ++idle == 30 && player.openContainer == player.inventoryContainer && player.onGround
            && Navigate.byDoor(player.worldObj, Terrain.floor(player.posX), Terrain.floor(player.boundingBox.minY + 0.01D), Terrain.floor(player.posZ))) task = Navigate.aside(player);
        // (With nothing to do: the door it came in by is not left standing open.)
        if (alive && task == null && reflex == null && !doors.isEmpty() && player.openContainer == player.inventoryContainer) Navigate.shutBehind(this);
        Load.add(Load.TASKS, -at + (at = System.nanoTime()));
        body();
        Load.add(Load.BODIES, System.nanoTime() - at);
        // The handler's own tick: its counters against spam run down, and an idle player is kicked if the server says so.
        handler.onNetworkTick();
    }

    /** One tick of the body: a client's movement code, with the server's entity as the one it moves. */
    private void body() throws Exception {
        EntityPlayerMP p = player;
        if (p.isDead) return; // out of the world till it respawns
        HAS_MOVED.setBoolean(handler, true);
        p.stepHeight = 0.5F;
        if (!alive()) {
            forward = strafe = 0F;
            jump = sneak = sprint = false;
        }
        // A client pushes its body out of a block it finds a corner of itself in (the far side of a portal sets one
        // down against the portal's post, and whoever stays there smothers).
        double half = p.width * 0.35D;
        for (int i = 0; i < 4 && alive(); i++) pushOut(p, p.posX + ((i & 1) == 0 ? -half : half), p.boundingBox.minY + 0.5D, p.posZ + ((i & 2) == 0 ? -half : half));
        // (By a hole it crouches, as anyone would: a crouching body does not go over an edge, pushed or walking.)
        boolean crouch = sneak || brink(p);
        dare = 3;
        if (crouch != p.isSneaking()) Packets.entityAction(handler, crouch ? Packets.SNEAK : Packets.UNSNEAK);
        boolean run = sprint && !crouch
            && forward >= 0.8F
            && p.getFoodStats()
                .getFoodLevel() > 6
            && !p.isUsingItem()
            && !p.isCollidedHorizontally;
        if (run != p.isSprinting()) Packets.entityAction(handler, run ? Packets.SPRINT : Packets.UNSPRINT);
        boolean held = reflex == null || reflex.drives;
        float f = held ? forward : 0F, s = held ? strafe : 0F;
        if (crouch) {
            f *= 0.3F;
            s *= 0.3F;
        }
        if (p.isUsingItem()) {
            f *= 0.2F;
            s *= 0.2F;
        }
        p.moveForward = f;
        p.moveStrafing = s;
        // A body's own care for its breath: with nothing to do it floats, and at work it comes up before the air is out.
        boolean under = alive() && p.isInsideOfMaterial(net.minecraft.block.material.Material.water) && (task == null || p.getAir() < 100) && !(reflex != null && reflex.drives);
        p.setJumping((jump && held) || under);
        double x0 = p.posX, y0 = p.posY, z0 = p.posZ;
        World from = p.worldObj;
        // The living update: gravity, the move itself (and the hunger it costs), breath, food, the item in use, sleep,
        // the items walked over.
        p.onUpdateEntity();
        p = handler.playerEntity;
        // A fall's damage: the server takes a client's word for how far it fell, and so counts it here.
        // (A portal it touched in this move set it down in another world: how much lower that place lies is no fall.)
        if (p.worldObj == from) p.handleFalling(p.posY - y0, p.onGround);
        // Where it is, told each tick as a client's every movement packet tells it: the chunks about it are loaded
        // for where it is told to be, and a body set down elsewhere (by a command, by its own respawn) and standing
        // still was never told of. (Nothing is done by it till the body is eight blocks from where it was last told.)
        // (First of all in which chunk it is. The world sees to that only with all loaded round a body: set down far
        // off, it was still counted to the chunk it came from, went out of the world with that one when it was let go
        // of, and was never ticked again: nothing it dug broke.)
        if (!p.isDead && (!p.addedToChunk || p.chunkCoordX != Terrain.floor(p.posX) >> 4 || p.chunkCoordZ != Terrain.floor(p.posZ) >> 4)) p.worldObj.updateEntityWithOptionalForce(p, false);
        long at = System.nanoTime();
        MinecraftServer.getServer()
            .getConfigurationManager()
            .updatePlayerPertinentChunks(p);
        Load.add(Load.CHUNKS, System.nanoTime() - at);
        // (The world itself ticks a player only with all loaded for two chunks round it; one it leaves out stands
        // outside time, which mods that count a player's ticks take badly: said once, for whoever wonders.)
        if (p.ticksExisted != lived) {
            lived = p.ticksExisted;
            stale = 0;
        } else if (++stale == 100) AgentLog.info(name + " is not ticked by the world at " + r(p.posX) + " " + r(p.posY) + " " + r(p.posZ) + " in dimension " + p.dimension + " (not all is loaded about it?)");
    }

    /** How far down the next step may go, in blocks: more than three only where the way has a deeper drop in it. */
    int dare = 3;
    /** How deep a fall it takes on itself by breaking the block it stands on: more than three only where a dug way has it. */
    int bear = 3;

    /** Whether the body, moving, is by an edge with no ground seen under it as near as it may drop. */
    boolean brink(EntityPlayerMP p) {
        if (!alive() || !p.onGround || p.isInWater() || p.isOnLadder() || p.ridingEntity != null || p.capabilities.isFlying) return false;
        if (forward == 0F && strafe == 0F && Math.abs(p.motionX) + Math.abs(p.motionZ) < 0.005D) return false;
        net.minecraft.util.AxisAlignedBB b = p.boundingBox;
        int y = Terrain.floor(b.minY + 0.01D);
        // (Once a part of it is over the edge, or will be in this tick: soon enough, and it still takes the step down beside a hole.)
        double mx = Math.min(p.motionX, 0D), mz = Math.min(p.motionZ, 0D), px = Math.max(p.motionX, 0D), pz = Math.max(p.motionZ, 0D);
        for (int x = Terrain.floor(b.minX + mx - 0.02D); x <= Terrain.floor(b.maxX + px + 0.02D); x++) for (int z = Terrain.floor(b.minZ + mz - 0.02D); z <= Terrain.floor(b.maxZ + pz + 0.02D); z++) if (hole(p, x, y, z)) return true;
        return false;
    }

    private boolean hole(EntityPlayerMP p, int x, int y, int z) {
        World w = p.worldObj;
        com.philipxjm.agents.sight.Sight.glance(p, x, y - 1, z);
        for (int k = 0; k <= 12; k++) {
            net.minecraft.block.Block b = com.philipxjm.agents.sight.Sight.block(w, x, y - k, z);
            if (b == null && k > 1 && k <= dare + 1) {
                // (Not seen yet: looked at now, or a step down into what was just dug would be shied from.)
                com.philipxjm.agents.sight.Sight.glance(p, x, y - k, z);
                b = com.philipxjm.agents.sight.Sight.block(w, x, y - k, z);
            }
            // (Under a plant or a layer of snow the ground is not seen, and is there.)
            if (b == null) return k != 1 || com.philipxjm.agents.sight.Sight.block(w, x, y, z) == net.minecraft.init.Blocks.air;
            net.minecraft.block.material.Material m = b.getMaterial();
            if (m == net.minecraft.block.material.Material.lava || m == net.minecraft.block.material.Material.fire) return true;
            if (m == net.minecraft.block.material.Material.water || m == net.minecraft.block.material.Material.vine || b instanceof net.minecraft.block.BlockLadder) return false;
            if (m.blocksMovement()) {
                if (k < 2 || k - 1 > dare) return k - 1 > dare;
                // (Ground remembered some way down: looked at, for it may have been dug away since.)
                com.philipxjm.agents.sight.Sight.glance(p, x, y - k, z);
                b = com.philipxjm.agents.sight.Sight.block(w, x, y - k, z);
                if (b != null && b.getMaterial().blocksMovement()) return false;
                k--;
                continue;
            }
        }
        return true;
    }

    /** The body's count of the ticks it has lived, as the world keeps it, and for how many ticks it has stood still. */
    private int lived = -1, stale;

    /** The client's own: a point of the body in a whole block is given a push to the nearest side of it that is free. */
    private static void pushOut(EntityPlayerMP p, double x, double y, double z) {
        World w = p.worldObj;
        int i = Terrain.floor(x), j = Terrain.floor(y), k = Terrain.floor(z);
        if (!cube(w, i, j, k) && !cube(w, i, j + 1, k)) return;
        double dx = x - i, dz = z - k, least = 9999D;
        int way = -1;
        if (!cube(w, i - 1, j, k) && !cube(w, i - 1, j + 1, k) && dx < least) {
            least = dx;
            way = 0;
        }
        if (!cube(w, i + 1, j, k) && !cube(w, i + 1, j + 1, k) && 1D - dx < least) {
            least = 1D - dx;
            way = 1;
        }
        if (!cube(w, i, j, k - 1) && !cube(w, i, j + 1, k - 1) && dz < least) {
            least = dz;
            way = 2;
        }
        if (!cube(w, i, j, k + 1) && !cube(w, i, j + 1, k + 1) && 1D - dz < least) way = 3;
        if (way == 0) p.motionX = -0.1D;
        if (way == 1) p.motionX = 0.1D;
        if (way == 2) p.motionZ = -0.1D;
        if (way == 3) p.motionZ = 0.1D;
    }

    private static boolean cube(World w, int x, int y, int z) {
        return w.blockExists(x, y, z) && w.getBlock(x, y, z).isNormalCube();
    }

    boolean alive() {
        return player.getHealth() > 0F && !player.isDead;
    }

    Task start(Task t) {
        if (!alive()) throw new IllegalStateException("dead (respawn first)");
        if (task != null && task.courtesy) {
            // (What it was doing of itself gives way to an order.)
            Task c = task;
            task = null;
            c.stop(this);
            c.done.complete(no("an order came"));
        }
        if (task != null) throw new IllegalStateException("busy: " + task.what + " (stop it first)");
        task = t;
        return t;
    }

    /** End what the agent is at, unfinished. */
    void fail(String why) {
        Task t = task;
        if (t == null) return;
        task = null;
        if (!t.courtesy) last = t;
        try {
            t.stop(this);
        } catch (Throwable e) {
            AgentLog.error(name + " stopping " + t.what, e);
        }
        Map<String, Object> answer = no(why);
        t.done.complete(answer);
        if (!t.courtesy) Agents.finished(this, t, answer);
    }

    short nextAction() {
        return ++action < 0 ? (action = 1) : action;
    }

    // ---------------------------------------------------------------------------------------------- eye and arm

    double reach() {
        return player.theItemInWorldManager.isCreative() ? 5.0D : 4.5D;
    }

    Vec3 eye() {
        return Vec3.createVectorHelper(player.posX, player.posY + player.getEyeHeight(), player.posZ);
    }

    void look(double x, double y, double z) {
        EntityPlayerMP p = player;
        double dx = x - p.posX, dy = y - (p.posY + p.getEyeHeight()), dz = z - p.posZ;
        double h = Math.sqrt(dx * dx + dz * dz);
        if (h > 1e-6 || Math.abs(dy) > 1e-6) {
            if (h > 1e-6) p.rotationYaw = (float) (Math.atan2(-dx, dz) * 180D / Math.PI);
            p.rotationPitch = (float) (-Math.atan2(dy, h) * 180D / Math.PI);
            p.rotationYawHead = p.rotationYaw;
        }
    }

    /**
     * Find a line from the eye to the block (to one side of it, if a side is asked for; -1 for any) that nothing stands
     * in and that is no longer than the arm, turn to it, and say where it lands. No such line: an error saying why.
     */
    MovingObjectPosition aim(int x, int y, int z, int wantSide) {
        String[] why = new String[1];
        if (!Sight.known(player.worldObj, x, y, z)) throw new IllegalArgumentException(unseen(x, y, z));
        MovingObjectPosition hit = sight(player.worldObj, eye(), x, y, z, reach(), wantSide, why);
        if (hit == null) throw new IllegalArgumentException(why[0]);
        look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
        return hit;
    }

    /** The same, where GregTech takes the click for a side ({@link #grid}). */
    MovingObjectPosition aim(int x, int y, int z, int side, int toward) {
        String[] why = new String[1];
        if (!Sight.known(player.worldObj, x, y, z)) throw new IllegalArgumentException(unseen(x, y, z));
        if (player.worldObj.isAirBlock(x, y, z)) throw new IllegalArgumentException("nothing at " + x + " " + y + " " + z);
        MovingObjectPosition hit = grid(player.worldObj, eye(), x, y, z, reach(), side, toward, player.inventory.getCurrentItem(), why, null);
        if (hit == null) throw new IllegalArgumentException(why[0]);
        look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
        return hit;
    }

    /** Where a line from an eye lands on a block, in sight and within an arm of it; or null, and why not. */
    static MovingObjectPosition sight(World w, Vec3 eye, int x, int y, int z, double reach, int wantSide, String[] why) {
        return sight(w, eye, x, y, z, reach, wantSide, why, null);
    }

    /**
     * The same for an eye that is not where its body now stands (a place it thinks of going to): the body itself is not
     * in its way, and the line goes by what has been seen. Through a cell nobody has seen there is none: that it is
     * clear is found out by going to look, not by the choice of a place to look from.
     */
    static MovingObjectPosition sight(World w, Vec3 eye, int x, int y, int z, double reach, int wantSide, String[] why, Entity self) {
        // (What was seen and has changed since is, to who only thinks of it, what it was: a whole block of it.)
        boolean old = self != null && !Sight.fresh(w, x, y, z);
        Block b = old ? Sight.block(w, x, y, z) : w.getBlock(x, y, z);
        if (b == null) return not(why, unseen(x, y, z));
        if (b.getMaterial() == net.minecraft.block.material.Material.air || !old && b.isAir(w, x, y, z)) return not(why, "nothing at " + x + " " + y + " " + z);
        if (!old) b.setBlockBoundsBasedOnState(w, x, y, z);
        double x0 = x + (old ? 0D : b.getBlockBoundsMinX()), x1 = x + (old ? 1D : b.getBlockBoundsMaxX());
        double y0 = y + (old ? 0D : b.getBlockBoundsMinY()), y1 = y + (old ? 1D : b.getBlockBoundsMaxY());
        double z0 = z + (old ? 0D : b.getBlockBoundsMinZ()), z1 = z + (old ? 1D : b.getBlockBoundsMaxZ());
        double nx = Math.max(x0, Math.min(eye.xCoord, x1)), ny = Math.max(y0, Math.min(eye.yCoord, y1)), nz = Math.max(z0, Math.min(eye.zCoord, z1));
        double nearest = eye.distanceTo(Vec3.createVectorHelper(nx, ny, nz));
        if (nearest > reach) return not(why, "the block at " + x + " " + y + " " + z + " is out of reach (" + r(nearest) + " from the eye, " + r(reach) + " the arm)");
        String blocked = null;
        boolean near = false;
        // (Whoever stands between: a click meant for a block lands on a body that is nearer, as a player's own does.
        // The looker is the one the eye is in. A plant, which stops no one, is clicked through: this pack turns a
        // swing at grass or a crop into a blow at whoever stands near the line of it, so such a block is in sight
        // only with nobody within half a block of the line.)
        final double wide = old ? b.getMaterial().blocksMovement() ? 0D : 0.5D : wide(w, x, y, z);
        List<Entity> bodies = bodies(w, eye, x0, y0, z0, x1, y1, z1, wide, self);
        // (Water and lava are looked at as a bucket looks: the line stops at a source.)
        boolean liquid = b.getMaterial()
            .isLiquid();
        final double[] at = { 0.5D, 0.15D, 0.85D };
        for (double fy : at) for (double fx : at) for (double fz : at) {
            double tx = x0 + (x1 - x0) * fx, ty = y0 + (y1 - y0) * fy, tz = z0 + (z1 - z0) * fz;
            double dx = tx - eye.xCoord, dy = ty - eye.yCoord, dz = tz - eye.zCoord;
            double d = Math.sqrt(dx * dx + dy * dy + dz * dz);
            if (d < 1e-6) continue;
            double k = (reach + 0.5D) / d;
            // (The trace moves the vector it starts from: a fresh one each time.)
            Vec3 end = Vec3.createVectorHelper(eye.xCoord + dx * k, eye.yCoord + dy * k, eye.zCoord + dz * k);
            MovingObjectPosition hit = self != null ? thought(w, eye, end, x, y, z, liquid) : w.func_147447_a(Vec3.createVectorHelper(eye.xCoord, eye.yCoord, eye.zCoord), end, liquid, false, false);
            if (hit == null || hit.typeOfHit != MovingObjectPosition.MovingObjectType.BLOCK || hit.sideHit < 0) continue;
            if (hit.blockX != x || hit.blockY != y || hit.blockZ != z) {
                if (blocked == null) blocked = blockName(w.getBlock(hit.blockX, hit.blockY, hit.blockZ)) + " at " + hit.blockX + " " + hit.blockY + " " + hit.blockZ;
                continue;
            }
            if (eye.distanceTo(hit.hitVec) > reach) continue;
            if (bodies != null) {
                Entity between = between(bodies, eye, hit.hitVec, wide);
                if (between != null) {
                    if (blocked == null) blocked = between.getCommandSenderName() + " stands";
                    continue;
                }
            }
            near = true;
            if (wantSide >= 0 && hit.sideHit != wantSide) continue;
            return hit;
        }
        if (near) return not(why, "side " + wantSide + " of the block at " + x + " " + y + " " + z + " is not in sight");
        if (blocked != null) return not(why, "the block at " + x + " " + y + " " + z + " is not in sight: " + blocked + (blocked.endsWith(" stands") ? " in the way" : " is in the way"));
        return not(why, "no part of the block at " + x + " " + y + " " + z + " is both in sight and within " + r(reach) + " of the eye");
    }

    /** Where a line lands on a block, by what is known of the cells it goes through; null if it stops before, or one of them was never seen. Side -1: the line comes to the block's cell and not to its shape. */
    private static MovingObjectPosition thought(World w, Vec3 eye, Vec3 end, int x, int y, int z, boolean liquid) {
        int i = Terrain.floor(eye.xCoord), j = Terrain.floor(eye.yCoord), k = Terrain.floor(eye.zCoord);
        double dx = end.xCoord - eye.xCoord, dy = end.yCoord - eye.yCoord, dz = end.zCoord - eye.zCoord;
        int sx = dx > 0D ? 1 : -1, sy = dy > 0D ? 1 : -1, sz = dz > 0D ? 1 : -1;
        double ax = dx == 0D ? Double.MAX_VALUE : Math.abs(1D / dx), ay = dy == 0D ? Double.MAX_VALUE : Math.abs(1D / dy), az = dz == 0D ? Double.MAX_VALUE : Math.abs(1D / dz);
        double tx = dx == 0D ? Double.MAX_VALUE : ((dx > 0D ? i + 1 : i) - eye.xCoord) / dx, ty = dy == 0D ? Double.MAX_VALUE : ((dy > 0D ? j + 1 : j) - eye.yCoord) / dy,
            tz = dz == 0D ? Double.MAX_VALUE : ((dz > 0D ? k + 1 : k) - eye.zCoord) / dz;
        while (true) {
            Block b = Sight.block(w, i, j, k);
            if (b == null) return null;
            boolean there = i == x && j == y && k == z;
            MovingObjectPosition hit = null;
            if (b.getMaterial() != net.minecraft.block.material.Material.air) {
                Vec3 from = Vec3.createVectorHelper(eye.xCoord, eye.yCoord, eye.zCoord), to = Vec3.createVectorHelper(end.xCoord, end.yCoord, end.zCoord);
                if (Sight.fresh(w, i, j, k)) {
                    if (b.canCollideCheck(w.getBlockMetadata(i, j, k), liquid)) hit = b.collisionRayTrace(w, i, j, k, from, to);
                } else if (there || b.getMaterial().blocksMovement()) {
                    hit = net.minecraft.util.AxisAlignedBB.getBoundingBox(i, j, k, i + 1, j + 1, k + 1).calculateIntercept(from, to);
                    if (hit != null) hit = new MovingObjectPosition(i, j, k, hit.sideHit, hit.hitVec);
                }
            }
            if (hit != null) return there ? hit : null;
            if (there) return new MovingObjectPosition(x, y, z, -1, end); // (come to it, and past its shape)
            if (Math.min(tx, Math.min(ty, tz)) > 1D) return null;
            if (tx <= ty && tx <= tz) {
                i += sx;
                tx += ax;
            } else if (ty <= tz) {
                j += sy;
                ty += ay;
            } else {
                k += sz;
                tz += az;
            }
        }
    }

    /** How near the line to a block nobody may stand: to a thing with a body of its own as near as they like, to a plant half a block. */
    private static double wide(World w, int x, int y, int z) {
        return w.getBlock(x, y, z)
            .getCollisionBoundingBoxFromPool(w, x, y, z) == null ? 0.5D : 0D;
    }

    /** Whoever may stand between an eye and a block's box (whole for 'wide' 0: a thing with a body of its own); null for nobody. */
    private static List<Entity> bodies(World w, Vec3 eye, double x0, double y0, double z0, double x1, double y1, double z1, double wide, Entity self) {
        List<Entity> bodies = null;
        for (Object o : w.getEntitiesWithinAABBExcludingEntity(null, net.minecraft.util.AxisAlignedBB.getBoundingBox(Math.min(eye.xCoord, x0) - 1D, Math.min(eye.yCoord, y0) - 2D, Math.min(eye.zCoord, z0) - 1D, Math.max(eye.xCoord, x1) + 1D, Math.max(eye.yCoord, y1) + 1D, Math.max(eye.zCoord, z1) + 1D))) {
            Entity e = (Entity) o;
            if (e == self || e.isDead || !e.canBeCollidedWith() || self != null && !aware(self, e)) continue;
            // (Another agent before a thing with a body of its own, a table, a chest, a furnace: reached past, as
            // people at one bench reach past each other. A click on such a block is the block's whoever stands by.)
            if (wide == 0D && e instanceof net.minecraft.entity.player.EntityPlayerMP && ((net.minecraft.entity.player.EntityPlayerMP) e).playerNetServerHandler != null
                && ((net.minecraft.entity.player.EntityPlayerMP) e).playerNetServerHandler.netManager instanceof AgentConnection) continue;
            if (e.boundingBox.expand(0.15D, 0.15D, 0.15D).isVecInside(eye) || eye.xCoord > e.boundingBox.minX - 0.15D && eye.xCoord < e.boundingBox.maxX + 0.15D && eye.zCoord > e.boundingBox.minZ - 0.15D && eye.zCoord < e.boundingBox.maxZ + 0.15D && eye.yCoord >= e.boundingBox.minY && eye.yCoord <= e.boundingBox.maxY + 0.3D) continue;
            if (bodies == null) bodies = new ArrayList<>();
            bodies.add(e);
        }
        return bodies;
    }

    /** The one of them who stands in the line to a point, or null. */
    private static Entity between(List<Entity> bodies, Vec3 eye, Vec3 to, double wide) {
        Entity between = null;
        for (Entity e : bodies) {
            double border = Math.max(e.getCollisionBorderSize(), wide);
            if (e.boundingBox.expand(border, border, border).calculateIntercept(Vec3.createVectorHelper(eye.xCoord, eye.yCoord, eye.zCoord), Vec3.createVectorHelper(to.xCoord, to.yCoord, to.zCoord)) != null) between = e;
        }
        return between;
    }

    /**
     * Where to click a block so that GregTech takes the click for one of its sides ('toward'). A wrench or a wire cutter
     * reads a face as a grid: its middle is the side itself, a strip along an edge the side that edge is at, a corner
     * the side behind (GTUtility.determineWrenchingSide). The place must be on the block's own shape, as it is seen. Only
     * a GregTech pipe or cable is a whole cube to a player, and only with one of GregTech's tools in hand ('held'); the
     * other pipes are whole cubes then too, and in the way of it.
     */
    static MovingObjectPosition grid(World w, Vec3 eye, int x, int y, int z, double reach, int side, int toward, ItemStack held, String[] why, Entity self) {
        String blocked = null;
        // (For an eye only thought of, by what was seen: as in {@link #sight}.)
        if (self != null && !Sight.known(w, x, y, z)) return not(why, unseen(x, y, z));
        boolean old = self != null && !Sight.fresh(w, x, y, z), cubes = Gt.showsCubes(held), cube = old || cubes && Gt.pipe(w, x, y, z);
        final double wide = old ? 0D : wide(w, x, y, z);
        List<Entity> bodies = bodies(w, eye, x, y, z, x + 1D, y + 1D, z + 1D, wide, self);
        double[] from = { eye.yCoord - y, eye.zCoord - z, eye.xCoord - x };   // by axis, as the sides are numbered
        int[] faces = { toward, 0, 1, 2, 3, 4, 5 };
        for (int n = 0; n < faces.length; n++) {
            int f = faces[n], axis = f >> 1;
            if (n > 0 && f == toward || side >= 0 && f != side) continue;
            if ((f & 1) == 1 ? from[axis] <= 1D : from[axis] >= 0D) continue;   // turned away from the eye
            for (double u : GRID) for (double v : GRID) {
                double[] c = new double[3];
                int a1 = (axis + 1) % 3, a2 = (axis + 2) % 3;
                c[axis] = f & 1;
                c[a1] = u;
                c[a2] = v;
                if (cell(f, axis, a1, a2, u, v) != toward) continue;
                Vec3 to = Vec3.createVectorHelper(x + c[2], y + c[0], z + c[1]);
                if (eye.distanceTo(to) > reach) continue;
                String in = inTheWay(w, eye, to, x, y, z, f, cube, cubes, self != null);
                Entity body = in == null && bodies != null ? between(bodies, eye, to, wide) : null;
                if (body != null) in = body.getCommandSenderName() + " stands in the way";
                if (in == null) return new MovingObjectPosition(x, y, z, f, to);
                if (blocked == null) blocked = in;
            }
        }
        return not(why, "no place on " + (side < 0 ? "the block" : "side " + side + " of the block") + " at " + x + " " + y + " " + z + " that means side " + toward + " is in sight and within " + r(reach) + " of the eye"
            + (blocked == null ? "" : ": " + blocked));
    }

    /**
     * Where a click lands on one of several places on a side of a block ({x, y, z} as parts of the block), in sight and
     * within an arm; or null, and why not. For a front that is several things, as that of drawers.
     */
    static MovingObjectPosition front(World w, Vec3 eye, int x, int y, int z, double reach, int side, List<double[]> places, String[] why) {
        if (!Sight.known(w, x, y, z)) return not(why, unseen(x, y, z));
        final double wide = wide(w, x, y, z);
        List<Entity> bodies = bodies(w, eye, x, y, z, x + 1D, y + 1D, z + 1D, wide, null);
        String blocked = null;
        for (double[] c : places) {
            Vec3 to = Vec3.createVectorHelper(x + c[0], y + c[1], z + c[2]);
            if (eye.distanceTo(to) > reach) {
                if (blocked == null) blocked = "it is out of reach";
                continue;
            }
            String in = inTheWay(w, eye, to, x, y, z, side, false, false, false);
            Entity body = in == null && bodies != null ? between(bodies, eye, to, wide) : null;
            if (body != null) in = body.getCommandSenderName() + " stands in the way";
            if (in == null) return new MovingObjectPosition(x, y, z, side, to);
            blocked = in;
        }
        return not(why, blocked == null ? "it has no such place" : blocked);
    }

    /** Where on a face is tried: the middle first, the strips (a quarter wide) well inside. */
    private static final double[] GRID = { 0.5D, 0.12D, 0.88D, 0.35D, 0.65D };

    /** Which side a place on a face means. */
    private static int cell(int f, int axis, int a1, int a2, double u, double v) {
        boolean du = u < 0.25D || u >= 0.75D, dv = v < 0.25D || v >= 0.75D;
        if (du && dv) return f ^ 1;
        if (du) return a1 * 2 + (u < 0.5D ? 0 : 1);
        if (dv) return a2 * 2 + (v < 0.5D ? 0 : 1);
        return f;
    }

    /**
     * Why a line from an eye does not land on a place on a block's outside: what it meets first, or that the block's
     * shape does not come out as far as that. Null if it does. 'cube': the block is a whole cube; 'cubes': so are pipes; 'thought': by what was seen alone.
     */
    private static String inTheWay(World w, Vec3 eye, Vec3 place, int x, int y, int z, int face, boolean cube, boolean cubes, boolean thought) {
        // (A hair further than the place, so that what is there is met and not just come up to.)
        double far = eye.distanceTo(place), on = cube && !thought ? 1D : (far + 0.02D) / far;
        Vec3 to = Vec3.createVectorHelper(eye.xCoord + (place.xCoord - eye.xCoord) * on, eye.yCoord + (place.yCoord - eye.yCoord) * on, eye.zCoord + (place.zCoord - eye.zCoord) * on);
        MovingObjectPosition hit = thought ? thought(w, eye, to, x, y, z, false) : w.func_147447_a(Vec3.createVectorHelper(eye.xCoord, eye.yCoord, eye.zCoord), Vec3.createVectorHelper(to.xCoord, to.yCoord, to.zCoord), false, false, false);
        if (thought && hit == null) return "what is before it, or what nobody has seen there, is in the way";
        if (hit != null && hit.typeOfHit == MovingObjectPosition.MovingObjectType.BLOCK && !(hit.blockX == x && hit.blockY == y && hit.blockZ == z)) return inWay(w, hit.blockX, hit.blockY, hit.blockZ);
        if (!cube && (hit == null || hit.typeOfHit != MovingObjectPosition.MovingObjectType.BLOCK || hit.sideHit != face)) return blockName(w.getBlock(x, y, z)) + " has nothing at that place: its shape is smaller than its cube";
        if (!cubes) return null;
        int steps = (int) Math.ceil(eye.distanceTo(to) / 0.02D);
        for (int i = 0; i < steps; i++) {
            double k = (double) i / steps;
            int bx = Terrain.floor(eye.xCoord + (to.xCoord - eye.xCoord) * k), by = Terrain.floor(eye.yCoord + (to.yCoord - eye.yCoord) * k), bz = Terrain.floor(eye.zCoord + (to.zCoord - eye.zCoord) * k);
            if (bx == x && by == y && bz == z) break;
            if ((!thought || Sight.fresh(w, bx, by, bz)) && Gt.pipe(w, bx, by, bz)) return inWay(w, bx, by, bz);
        }
        return null;
    }

    private static String inWay(World w, int x, int y, int z) {
        return blockName(w.getBlock(x, y, z)) + " at " + x + " " + y + " " + z + " is in the way";
    }

    /** Whether a body knows where another is: it is an agent (they tell each other), near enough to be heard, or in sight. */
    static boolean aware(Entity self, Entity other) {
        if (self.getDistanceSqToEntity(other) <= Sight.hearing * Sight.hearing) return true;
        if (other instanceof EntityPlayerMP && ((EntityPlayerMP) other).playerNetServerHandler != null && ((EntityPlayerMP) other).playerNetServerHandler.netManager instanceof AgentConnection) return true;
        return self instanceof net.minecraft.entity.EntityLivingBase && ((net.minecraft.entity.EntityLivingBase) self).canEntityBeSeen(other);
    }

    private static MovingObjectPosition not(String[] why, String words) {
        if (why != null) why[0] = words;
        return null;
    }

    /** An entity within the arm's reach and in sight, turned to; an error if it is not. */
    Entity aimEntity(int id) {
        Entity e = player.worldObj.getEntityByID(id);
        if (e == null || e.isDead || e == player) throw new IllegalArgumentException("no entity " + id);
        Vec3 eye = eye();
        double cx = Math.max(e.boundingBox.minX, Math.min(eye.xCoord, e.boundingBox.maxX));
        double cy = Math.max(e.boundingBox.minY, Math.min(eye.yCoord, e.boundingBox.maxY));
        double cz = Math.max(e.boundingBox.minZ, Math.min(eye.zCoord, e.boundingBox.maxZ));
        double d = eye.distanceTo(Vec3.createVectorHelper(cx, cy, cz));
        double reach = player.theItemInWorldManager.isCreative() ? 5.0D : 3.0D;
        if (d > reach) throw new IllegalArgumentException("entity " + id + " is out of reach (" + r(d) + " away, " + r(reach) + " the arm)");
        if (!player.canEntityBeSeen(e)) throw new IllegalArgumentException("entity " + id + " is not in sight");
        look(e.posX, e.boundingBox.minY + e.height * 0.5D, e.posZ);
        return e;
    }

    // ---------------------------------------------------------------------------------------------- what it knows

    Map<String, Object> state() {
        EntityPlayerMP p = player;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", true);
        m.put("name", name);
        m.put("dimension", p.dimension);
        m.put("pos", new double[] { r(p.posX), r(p.posY), r(p.posZ) });
        m.put("yaw", r(p.rotationYaw));
        m.put("pitch", r(p.rotationPitch));
        m.put("health", r(p.getHealth()));
        m.put("food", p.getFoodStats().getFoodLevel());
        m.put("saturation", r(p.getFoodStats().getSaturationLevel()));
        m.put("air", p.getAir());
        m.put("level", p.experienceLevel);
        m.put("time", p.worldObj.getWorldTime() % 24000L);
        m.put("onGround", p.onGround);
        m.put("inWater", p.isInWater());
        m.put("sleeping", p.isPlayerSleeping());
        m.put("alive", alive());
        m.put("deaths", deaths);
        // (What hurt it last, while that is news: within the last minute.)
        if (hurtBy != null && p.worldObj.getTotalWorldTime() - hurtAt < 1200L && p.worldObj.getTotalWorldTime() >= hurtAt) {
            Map<String, Object> h = new LinkedHashMap<>();
            h.put("by", hurtBy);
            h.put("amount", r(hurtAmount));
            h.put("ticksAgo", p.worldObj.getTotalWorldTime() - hurtAt);
            m.put("hurt", h);
        }
        m.put("gameMode", p.theItemInWorldManager.getGameType().getName());
        m.put("task", task == null ? null : task.what);
        if (task != null && task.doing() != null) m.put("doing", task.doing());
        m.put("usingItem", p.isUsingItem());
        m.put("held", p.inventory.currentItem);
        m.put("cursor", stack(p.inventory.getItemStack()));
        List<Object> inv = new ArrayList<>();
        for (int i = 0; i < p.inventory.mainInventory.length; i++) slot(inv, i, p.inventory.mainInventory[i]);
        for (int i = 0; i < p.inventory.armorInventory.length; i++) slot(inv, 100 + i, p.inventory.armorInventory[i]);
        m.put("inventory", inv);
        m.put("window", window());
        synchronized (conn.heard) {
            m.put("heardCount", conn.heardCount);
            m.put("heard", new ArrayList<>(conn.heard));
        }
        return m;
    }

    /** The open window (the agent's own inventory when no other is): its slots by the numbers clicks go by. */
    Map<String, Object> window() {
        EntityPlayerMP p = player;
        Container c = p.openContainer;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", c.windowId);
        m.put("own", c == p.inventoryContainer);
        m.put("type", c.getClass().getName());
        m.put("size", c.inventorySlots.size());
        List<Object> slots = new ArrayList<>();
        for (int i = 0; i < c.inventorySlots.size(); i++) {
            Slot s = (Slot) c.inventorySlots.get(i);
            ItemStack st = s.getStack();
            if (st == null) continue;
            Map<String, Object> e = stack(st);
            e.put("slot", i);
            Integer mine = mine(s);
            if (mine != null) e.put("mine", mine);
            slots.add(e);
        }
        m.put("slots", slots);
        m.put("free", free());
        return m;
    }

    /**
     * The slot of the agent's own inventory a window's slot shows, or null for a slot of the thing opened. Vanilla
     * slots say whose they are; the slots of the GUI libraries (ModularUI, both) stand on an item handler, the
     * player's own being one named for it.
     */
    Integer mine(Slot s) {
        EntityPlayerMP p = player;
        if (s.inventory == p.inventory) return s.getSlotIndex();
        ItemStack st = s.getStack();
        if (st != null) for (int i = 0; i < p.inventory.mainInventory.length; i++) if (p.inventory.mainInventory[i] == st) return i;
        try {
            Object handler = s.getClass()
                .getMethod("getItemHandler")
                .invoke(s);
            String kind = handler == null ? "" : handler.getClass().getSimpleName();
            if (kind.startsWith("Player") && kind.endsWith("InvWrapper")) return s.getSlotIndex();
        } catch (ReflectiveOperationException | RuntimeException e) {
            // Not a slot of that kind.
        }
        return null;
    }

    /** The window's slots that are the agent's own and empty: where a stack in hand can be put down. */
    List<Integer> free() {
        List<Integer> out = new ArrayList<>();
        Container c = player.openContainer;
        for (int i = 0; i < c.inventorySlots.size(); i++) {
            Slot s = (Slot) c.inventorySlots.get(i);
            Integer mine = s.getStack() == null ? mine(s) : null;
            if (mine != null && mine < 36) out.add(i);
        }
        return out;
    }

    private static void slot(List<Object> out, int slot, ItemStack st) {
        if (st == null) return;
        Map<String, Object> e = stack(st);
        e.put("slot", slot);
        out.add(e);
    }

    static Map<String, Object> stack(ItemStack st) {
        if (st == null) return null;
        Map<String, Object> e = new LinkedHashMap<>();
        Item item = st.getItem();
        e.put("id", item == null ? null : Item.itemRegistry.getNameForObject(item));
        e.put("meta", st.getItemDamage());
        e.put("count", st.stackSize);
        try {
            e.put("label", st.getDisplayName());
        } catch (Throwable t) {
            // A name is a nicety, and some items' names need a client.
        }
        if (st.hasTagCompound()) {
            e.put("nbt", true);
            // A tool's state, as its tooltip tells it: a Tinkers tool's level, wear and experience; a GregTech one's wear.
            for (String k : new String[] { "InfiTool", "GT.ToolStats" }) if (st.getTagCompound()
                .hasKey(k, 10)) {
                    Map<String, Object> tool = numbers(st.getTagCompound()
                        .getCompoundTag(k));
                    tool.keySet()
                        .retainAll(java.util.Arrays.asList("Broken", "Damage", "TotalDurability", "MaxDamage", "HarvestLevel", "HeadEXP", "ToolEXP", "ToolLevel"));
                    if (!tool.isEmpty()) e.put("tool", tool);
                }
        }
        return e;
    }

    /** The plain numbers and words of a tag (not what is nested in it). */
    static Map<String, Object> numbers(net.minecraft.nbt.NBTTagCompound tag) {
        Map<String, Object> m = new java.util.TreeMap<>();
        for (Object o : tag.func_150296_c()) {
            String k = (String) o;
            net.minecraft.nbt.NBTBase v = tag.getTag(k);
            if (v instanceof net.minecraft.nbt.NBTTagByte || v instanceof net.minecraft.nbt.NBTTagShort || v instanceof net.minecraft.nbt.NBTTagInt || v instanceof net.minecraft.nbt.NBTTagLong) m.put(k, ((net.minecraft.nbt.NBTBase.NBTPrimitive) v).func_150291_c());
            else if (v instanceof net.minecraft.nbt.NBTBase.NBTPrimitive) m.put(k, r(((net.minecraft.nbt.NBTBase.NBTPrimitive) v).func_150286_g()));
            else if (v instanceof net.minecraft.nbt.NBTTagString) m.put(k, ((net.minecraft.nbt.NBTTagString) v).func_150285_a_());
        }
        return m;
    }

    static String blockName(Block b) {
        return String.valueOf(Block.blockRegistry.getNameForObject(b));
    }

    static String unseen(int x, int y, int z) {
        return "nobody has seen what is at " + x + " " + y + " " + z;
    }

    Map<String, Object> block(int x, int y, int z) {
        World w = player.worldObj;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", true);
        if (!w.blockExists(x, y, z)) {
            m.put("loaded", false);
            return m;
        }
        Block b = Sight.block(w, x, y, z);
        m.put("seen", b != null);
        if (b == null) {
            m.put("note", unseen(x, y, z));
            return m;
        }
        m.put("id", blockName(b));
        int meta = Sight.meta(w, x, y, z);
        m.put("meta", meta);
        m.put("air", b.isAir(w, x, y, z));
        Float hard = Looks.hardness(w, x, y, z, b, meta);
        if (hard != null) m.put("hardness", r(hard));
        String tile = Looks.tile(w, x, y, z, b, meta);
        if (tile != null) m.put("tile", tile);
        return m;
    }

    /**
     * What a machine shows of itself (as its window and a look at it tell a player): the plain numbers it keeps (its
     * progress, whether it is at work), the liquids in it, and of a GregTech machine whether it is whole.
     */
    Map<String, Object> machine(int x, int y, int z) {
        Map<String, Object> m = block(x, y, z);
        if (!Boolean.TRUE.equals(m.get("seen"))) return m;
        if (!Sight.inView(player, x, y, z)) {
            m.put("inSight", false);
            m.put("note", "not in " + name + "'s sight from here: what a machine shows is told only to one who can see it");
            return m;
        }
        TileEntity te = player.worldObj.getTileEntity(x, y, z);
        if (te == null) return m;
        try {
            net.minecraft.nbt.NBTTagCompound tag = new net.minecraft.nbt.NBTTagCompound();
            te.writeToNBT(tag);
            Map<String, Object> n = numbers(tag);
            n.remove("x");
            n.remove("y");
            n.remove("z");
            n.remove("id");
            m.put("keeps", n);
        } catch (Throwable t) {
            // Not every tile entity can be written at any moment.
        }
        if (te instanceof net.minecraftforge.fluids.IFluidHandler) try {
            List<Object> tanks = new ArrayList<>();
            net.minecraftforge.fluids.FluidTankInfo[] info = ((net.minecraftforge.fluids.IFluidHandler) te).getTankInfo(net.minecraftforge.common.util.ForgeDirection.UNKNOWN);
            if (info != null) for (net.minecraftforge.fluids.FluidTankInfo i : info) {
                Map<String, Object> t = new LinkedHashMap<>();
                t.put("fluid", i.fluid == null || i.fluid.getFluid() == null ? null : i.fluid.getFluid().getName());
                t.put("amount", i.fluid == null ? 0 : i.fluid.amount);
                t.put("capacity", i.capacity);
                tanks.add(t);
            }
            m.put("tanks", tanks);
        } catch (Throwable t) {
            // No tanks told.
        }
        try {
            Object mte = te.getClass()
                .getMethod("getMetaTileEntity")
                .invoke(te);
            if (mte != null) {
                Map<String, Object> g = new LinkedHashMap<>();
                g.put("kind", mte.getClass().getSimpleName());
                for (String f : new String[] { "mMachine", "mTemperature", "mProgresstime", "mMaxProgresstime", "mSteam", "mEUt", "mWrench", "mScrewdriver" }) for (Class<?> c = mte.getClass(); c != null; c = c.getSuperclass()) try {
                    java.lang.reflect.Field fd = c.getDeclaredField(f);
                    fd.setAccessible(true);
                    Object v = fd.get(mte);
                    if (v instanceof Number || v instanceof Boolean) g.put(f, v);
                    else if (v instanceof net.minecraftforge.fluids.FluidStack) g.put(f, ((net.minecraftforge.fluids.FluidStack) v).amount);
                    break;
                } catch (NoSuchFieldException e) {
                    // Further up, or not this machine's.
                }
                for (String f : new String[] { "isActive", "isAllowedToWork", "getStoredSteam", "getSteamCapacity", "getProgress", "getMaxProgress", "getFrontFacing" }) try {
                    g.put(f, te.getClass()
                        .getMethod(f)
                        .invoke(te));
                } catch (NoSuchMethodException e) {
                    // Not told.
                }
                m.put("gregtech", g);
            }
        } catch (Throwable t) {
            // Not a GregTech machine.
        }
        return m;
    }

    List<Object> entities(double range) {
        EntityPlayerMP p = player;
        List<Object> out = new ArrayList<>();
        for (Object o : p.worldObj.getEntitiesWithinAABBExcludingEntity(p, p.boundingBox.expand(range, range, range))) {
            Entity e = (Entity) o;
            // (What lives is heard a little way off, through walls too; all else, and from farther, is to be seen.)
            boolean heard = e instanceof EntityLivingBase && p.getDistanceToEntity(e) <= Sight.hearing;
            boolean seen = p.canEntityBeSeen(e);
            if (!heard && !seen) continue;
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", e.getEntityId());
            String type = EntityList.getEntityString(e);
            m.put("type", type != null ? type : e.getClass().getSimpleName());
            m.put("name", e.getCommandSenderName());
            m.put("pos", new double[] { r(e.posX), r(e.posY), r(e.posZ) });
            m.put("distance", r(p.getDistanceToEntity(e)));
            // (What is not seen is heard, or it would not be here. How hurt it is, nobody hears.)
            m.put("seen", seen);
            if (seen && e instanceof EntityLivingBase) m.put("health", r(((EntityLivingBase) e).getHealth()));
            if (e instanceof IMob) m.put("monster", true);
            if (e instanceof EntityItem) m.put("item", stack(((EntityItem) e).getEntityItem()));
            out.add(m);
        }
        return out;
    }

    static Map<String, Object> no(String why) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", false);
        m.put("error", why);
        return m;
    }

    static Map<String, Object> yes() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("ok", true);
        return m;
    }

    static double r(double v) {
        return Double.isNaN(v) || Double.isInfinite(v) ? 0D : Math.round(v * 1000D) / 1000D;
    }
}
