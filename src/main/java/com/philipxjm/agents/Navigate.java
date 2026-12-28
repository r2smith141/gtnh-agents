package com.philipxjm.agents;

import java.util.List;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.block.BlockDoor;
import net.minecraft.block.BlockFenceGate;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.util.AxisAlignedBB;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.world.World;

import com.philipxjm.agents.Pathfinder.Node;
import com.philipxjm.agents.sight.Sight;

/**
 * Go somewhere: find a way ({@link Pathfinder}) and walk it, a move at a time, with the keys a player would hold for
 * each. The way is found again when the body is not where the way has it (pushed, fallen, stopped by something put
 * there since) and when a search that ran out gave only the first part of one. It ends there, or with what stood in
 * the way said in words.
 */
final class Navigate extends Task {

    private static final int NODES = 40000;

    private final Pathfinder.Goal goal;
    private final String words;
    private final double maxFall;
    private final boolean sprint;
    private final int maxTicks;

    /** How many places a search may look at before it gives the way to the nearest it found. */
    int nodes = NODES;
    /** With no way there: go as near as a body gets, and then say there is no way. */
    boolean nearer;
    /** Not a step but on a way that is seen and leads all the way there: no part of one, and no guess. */
    boolean whole;
    /** The way may lead into a portal (the goal is in one): otherwise none does. */
    boolean portals;
    private String shortOf;
    /** Where somebody stood under a drop and did not move on: gone round, if there is a way round. And what to say if there is none. */
    private final java.util.Set<Long> barred = new java.util.HashSet<>();
    private String inTheWay;
    /** The columns of unseen ground that were come to and looked at, and are still not seen: not guessed at again. */
    private final java.util.Set<Long> tried = new java.util.HashSet<>();
    /** The first unseen place on the way being walked (which ends before it), if there is one. */
    private Node unseen;
    private int guessed, looking;
    /** No more guessing: only ways that were seen from here on. */
    private boolean sure;
    /** The nearest to the goal a search has begun, and when: guessing that brings a body no nearer in half a minute is given up. */
    private double closest = Double.MAX_VALUE;
    private int closestAge;
    private static final int PATIENCE = 600;

    private Pathfinder search;
    private List<Node> path;
    private boolean partial;
    private int at, stepAge, waited, wall = -2;
    private int searches, searched, thought, walked, stuck, sinceStuck, doorWait, doorTries;
    private double nearest = Double.MAX_VALUE;
    private double markX, markY, markZ;
    private int markAge;

    Navigate(Pathfinder.Goal goal, String words, double maxFall, boolean sprint, int maxTicks) {
        super("goto");
        this.goal = goal;
        this.words = words;
        this.maxFall = maxFall;
        this.sprint = sprint;
        this.maxTicks = maxTicks;
    }

    @Override
    Map<String, Object> tick(Agent a) {
        EntityPlayerMP p = a.player;
        if (age >= maxTicks) return over(a, false, "out of time on the way to " + words);
        if (doorWait > 0) doorWait--;
        else shutBehind(a);
        if (path == null) {
            still(a);
            if (search == null) {
                if (!p.onGround && !Terrain.afloat(p) && !p.isOnLadder()) return null; // in the air: wait to land
                if (looking > 0) { // (come to the edge of what is seen: a look, before the way on is reckoned)
                    looking--;
                    return null;
                }
                if (searches - guessed >= 40 || guessed >= 400) return over(a, false, "the way to " + words + " keeps changing under the agent");
                search = new Pathfinder(p, goal, maxFall, nodes, portals, whole || sure || age - closestAge > PATIENCE ? null : tried);
                if (!barred.isEmpty()) search.barred = barred;
                if (search.start != null && search.start.h < closest - 2D) {
                    closest = search.start.h;
                    closestAge = age;
                }
                searches++;
                if (search.start == null) return over(a, false, "the agent is nowhere a body can stand (inside a block, or over nothing)");
            }
            thought++;
            // (Out of the time all of them share: with none left this tick, it stands and thinks on in the next.)
            long slice = Load.slice(a.think);
            if (slice == 0L) return null;
            long since = System.nanoTime();
            boolean done = search.step(slice);
            Load.thought(System.nanoTime() - since);
            if (!done) return null;
            Pathfinder s = search;
            search = null;
            searched += s.expanded;
            List<Node> way = s.path();
            unseen = null;
            for (int i = 1; i < way.size() && unseen == null; i++) if (way.get(i).kind == Pathfinder.GUESS) {
                unseen = way.get(i);
                way = new java.util.ArrayList<>(way.subList(0, i));
            }
            if (unseen != null) {
                // The seen part of a way over unseen ground: walked, and the way on reckoned from what is seen then.
                guessed++;
                // (A guess at a way many times as long as the goal is far is a guess at anything but a way: a body that
                // follows it wanders off, from one place that might lead round to the next.)
                if (s.best.g + s.best.h > 3.5D * s.start.h + 60D) {
                    sure = true;
                    unseen = null;
                    return null;
                }
                if (way.size() < 2 && off(p, way.get(0)) < 0.7D) {
                    for (int dx = -1; dx <= 1; dx++) for (int dz = -1; dz <= 1; dz++) tried.add(Terrain.key(unseen.x + dx, 0, unseen.z + dz));
                    looking = 12;
                    return null;
                }
                partial = true;
                path = way;
                at = off(p, way.get(0)) > 0.3D || way.size() < 2 ? 0 : 1;
                begin(p);
                return follow(a, 0);
            }
            if (s.found && way.size() < 2 && off(p, way.get(0)) < 0.3D) return over(a, true, null);
            if (!s.found && whole) return over(a, false, noWay(s));
            if (!s.found) {
                // Part of a way is worth walking only where the search stopped short of all there is to see (out of
                // places to look at, or at chunks not loaded), and only while each part ends nearer than the last.
                boolean more = s.expanded >= nodes || s.t.sawUnloaded;
                if (!more || way.size() < 2 || s.best.h > nearest - 2D) {
                    if (shortOf != null || !nearer || way.size() < 2) return over(a, false, shortOf != null ? shortOf : noWay(s));
                    shortOf = noWay(s); // walk what there is of a way, and end there
                }
                nearest = s.best.h;
            }
            partial = !s.found && shortOf == null;
            path = way;
            at = off(p, way.get(0)) > 0.3D || way.size() < 2 ? 0 : 1;
            begin(p);
        }
        // (What was guessed at has come in sight: it is known better now, and not walked up to first.)
        if (unseen != null && age % 10 == 0 && p.onGround && Sight.known(p.worldObj, unseen.x, unseen.y - 1, unseen.z) && Sight.known(p.worldObj, unseen.x, unseen.y, unseen.z)
            && Sight.known(p.worldObj, unseen.x, unseen.y + 1, unseen.z)) {
            path = null;
            unseen = null;
            return null;
        }
        return follow(a, 0);
    }

    private Map<String, Object> follow(Agent a, int depth) {
        EntityPlayerMP p = a.player;
        Node to = path.get(at), next = at + 1 < path.size() ? path.get(at + 1) : null;
        int move = at == 0 ? Pathfinder.WALK : to.move;
        double dx = to.x + 0.5D - p.posX, dz = to.z + 0.5D - p.posZ, d = Math.sqrt(dx * dx + dz * dz), feet = p.boundingBox.minY;
        boolean wet = Terrain.afloat(p), last = next == null && !partial;
        if (move == Pathfinder.DROP || next != null && next.move == Pathfinder.DROP) a.dare = Math.max(3, (int) maxFall);
        // Stop on the mark: at the end, on a ladder, and before a drop that must be made from a standstill.
        boolean exact = next == null || to.kind == Pathfinder.CLING || next.move == Pathfinder.DROP && next.careful || next.move == Pathfinder.UP || next.move == Pathfinder.DOWN;
        double speed = Math.sqrt(p.motionX * p.motionX + p.motionZ * p.motionZ);

        // ---- there?
        boolean there;
        if (to.kind == Pathfinder.STAND) {
            boolean through = !exact && at > 0 && (move == Pathfinder.WALK || move == Pathfinder.DIAGONAL) && next.move == move && next.x - to.x == to.x - to.from.x && next.z - to.z == to.z - to.from.z;
            there = (p.onGround || wet) && Math.abs(feet - to.feet) < 0.3D && d < (through ? 0.5D : 0.25D) && (!exact || speed < 0.05D);
        } else if (to.kind == Pathfinder.FLOAT) {
            there = wet && d < 0.4D && Math.abs(feet - to.feet) < 0.8D;
        } else {
            there = d < 0.45D && Math.abs(feet - to.y) < 0.35D && (move != Pathfinder.DROP && move != Pathfinder.WALK || speed < 0.05D);
        }
        if (there) {
            walked++;
            if (++sinceStuck >= 3) stuck = 0;
            if (next == null) {
                if (shortOf != null) return over(a, false, shortOf);
                if (!partial) return over(a, true, null);
                path = null; // as far as the search saw: look again from here
                still(a);
                return null;
            }
            at++;
            begin(p);
            // (The move after, in the same tick: a body in stride does not lose a tick's push.)
            return depth < 3 ? follow(a, depth + 1) : null;
        }

        // ---- somebody where it is to come down? (It would come down on them and be pushed off to the side.)
        String who = move == Pathfinder.DROP && p.onGround && feet > to.feet + 0.5D ? taken(p, to) : null;
        if (who != null) {
            still(a);
            markAge = age;
            if (++waited <= 100) return null;
            String why = who + " stands at " + to.x + " " + to.y + " " + to.z + ", where the way to " + words + " drops down, by a deep hole";
            if (barred.size() >= 3 || !barred.add(Terrain.key(to.x, to.y, to.z))) return over(a, false, why);
            if (inTheWay == null) inTheWay = why;
            path = null;
            unseen = null;
            return null;
        }

        // ---- not where the way has it?
        stepAge++;
        boolean lost = d > 2.5D || (p.onGround && feet < Math.min(to.feet, at > 0 ? path.get(at - 1).feet : to.feet) - 1.2D);
        // (Come to the place and standing higher or lower than the way has it: if what was remembered there is seen to have changed, the way is reckoned anew.)
        if (stepAge > 5 && p.onGround && to.kind == Pathfinder.STAND && d < 0.3D && Math.abs(feet - to.feet) >= 0.3D && !(Math.abs(new Terrain(p).stand(to.x, to.y, to.z) - to.feet) < 0.01D)) {
            path = null;
            still(a);
            return null;
        }
        if (age - markAge >= 40) {
            boolean moved = Math.abs(p.posX - markX) + Math.abs(p.posY - markY) + Math.abs(p.posZ - markZ) > 0.15D;
            markX = p.posX;
            markY = p.posY;
            markZ = p.posZ;
            markAge = age;
            if (!moved && doorWait == 0) lost = true;
        }
        if (lost || stepAge > 160) {
            sinceStuck = 0;
            if (++stuck > 3) return over(a, false, "stuck on the way to " + words + ": could not " + Pathfinder.MOVES[move] + " to " + to.x + " " + to.y + " " + to.z);
            path = null;
            still(a);
            return null;
        }

        // ---- the ground still there? (Another may have dug it away since the way was reckoned: looked at before the foot is on it.)
        if (p.onGround && stepAge % 3 == 1 && at > 0 && (gone(p, to) || next != null && gone(p, next))) {
            path = null;
            unseen = null;
            still(a);
            return null;
        }

        // ---- a door in the way?
        if (door(a, to)) {
            if (doorTries > 6) return over(a, false, "a door on the way to " + words + " does not open");
            still(a);
            return null;
        }

        // ---- the keys for this move
        a.sneak = false;
        a.strafe = 0F;
        a.jump = false;
        a.sprint = false;
        boolean air = !p.onGround && !wet && !p.isOnLadder();
        switch (move) {
            case Pathfinder.UP: {
                if (wall < 0) wall = new Terrain(p).wall(Terrain.floor(p.posX), feet, Terrain.floor(p.posZ));
                if (wall < 0) wall = new Terrain(p).wall(to.x, to.y, to.z);
                if (wall >= 0) {
                    p.rotationYaw = (float) (Math.atan2(-Terrain.wallX(wall), Terrain.wallZ(wall)) * 180D / Math.PI);
                    p.rotationPitch = 0F;
                    a.forward = 1F;
                } else steer(a, dx, dz, d, true, 1F);
                break;
            }
            case Pathfinder.DOWN:
                // Let go and the ladder lets the body down; a nudge only when it has drifted off the middle.
                if (d > 0.15D) steer(a, dx, dz, d, true, 0.3F);
                else a.forward = 0F;
                break;
            case Pathfinder.JUMP:
                steer(a, dx, dz, d, exact && feet > to.feet - 0.1D, 1F);
                a.jump = feet < to.feet - 0.1D && (p.onGround || wet) && d < 1.4D;
                break;
            case Pathfinder.DROP:
                if (air || p.isOnLadder() || feet < to.feet + 0.5D) steer(a, dx, dz, d, true, 1F);
                else steer(a, dx, dz, d, false, to.careful ? 0.3F : 1F); // off the edge: at a creep when it matters
                a.jump = wet;
                break;
            case Pathfinder.SWIM:
                steer(a, dx, dz, d, false, 1F);
                a.jump = wet && feet < to.feet + 0.1D;
                break;
            default:
                steer(a, dx, dz, d, exact || air, to.kind == Pathfinder.CLING && d < 1.2D ? 0.3F : 1F);
                a.jump = wet && to.kind == Pathfinder.STAND && feet < to.feet - 0.1D; // (afloat by a bank, it hangs half a block under the edge)
                a.sneak = last && d < 0.4D && p.onGround && to.kind == Pathfinder.STAND; // the last of it at a creep
                a.sprint = sprint && !exact && d > 0.5D && (move == Pathfinder.WALK || move == Pathfinder.DIAGONAL) && next.move == move && to.kind == Pathfinder.STAND;
        }
        return null;
    }

    /** Whether there is nothing to stand on at a place of the way any more, by a look at it from here. */
    private boolean gone(EntityPlayerMP p, Node n) {
        if (n.kind != Pathfinder.STAND) return false;
        int x = Terrain.floor(p.posX), y = Terrain.floor(p.boundingBox.minY + 0.01D), z = Terrain.floor(p.posZ);
        if (x == n.x && z == n.z && y <= n.y) return false;
        Sight.glance(p, n.x, n.y - 1, n.z);
        Block under = Sight.block(p.worldObj, n.x, n.y - 1, n.z), in = Sight.block(p.worldObj, n.x, n.y, n.z);
        return under != null && under.getMaterial() == net.minecraft.block.material.Material.air && in != null && in.getMaterial() == net.minecraft.block.material.Material.air;
    }

    /** Whose body is where a drop comes down, when beside that place it is deeper still, or not known; else null. */
    private static String taken(EntityPlayerMP p, Node to) {
        World w = p.worldObj;
        String who = null;
        for (Object o : w.playerEntities) {
            net.minecraft.entity.player.EntityPlayer q = (net.minecraft.entity.player.EntityPlayer) o;
            if (q == p || q.isDead) continue;
            AxisAlignedBB b = q.boundingBox;
            if (b.maxX > to.x - 0.3D && b.minX < to.x + 1.3D && b.maxZ > to.z - 0.3D && b.minZ < to.z + 1.3D && b.maxY > to.feet && b.minY < p.boundingBox.minY - 0.5D)
                who = Agent.aware(p, q) ? q.getCommandSenderName() : "somebody";
        }
        if (who == null) return null;
        for (int[] d : new int[][] { { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } }) for (int y = to.y; y < p.boundingBox.minY; y++) {
            Block b = Sight.block(w, to.x + d[0], y, to.z + d[1]);
            if ((b == null || !b.getMaterial().blocksMovement()) && !Skill.caught(w, to.x + d[0], y, to.z + d[1], 3 + y - to.y)) return who;
        }
        return null;
    }

    private void begin(EntityPlayerMP p) {
        stepAge = 0;
        waited = 0;
        wall = -2;
        doorTries = 0;
        markX = p.posX;
        markY = p.posY;
        markZ = p.posZ;
        markAge = age;
    }

    private static double off(EntityPlayerMP p, Node n) {
        double dx = n.x + 0.5D - p.posX, dz = n.z + 0.5D - p.posZ;
        return Math.sqrt(dx * dx + dz * dz);
    }

    /**
     * Face a point and walk at it. Braking: let go when the body would slide to it of itself, and step back when it
     * would slide past (in the air, where nothing else slows it).
     */
    private static void steer(Agent a, double dx, double dz, double d, boolean brake, float push) {
        EntityPlayerMP p = a.player;
        if (d < 0.03D) {
            a.forward = 0F;
            return;
        }
        p.rotationYaw = (float) (Math.atan2(-dx, dz) * 180D / Math.PI);
        p.rotationPitch = 0F;
        p.rotationYawHead = p.rotationYaw;
        if (!brake) {
            a.forward = push;
            return;
        }
        double closing = (p.motionX * dx + p.motionZ * dz) / d;
        float slide = !p.onGround ? 0.91F
            : p.worldObj.getBlock(Terrain.floor(p.posX), Terrain.floor(p.boundingBox.minY - 0.01D), Terrain.floor(p.posZ)).slipperiness * 0.91F;
        double coast = closing <= 0D ? 0D : closing / (1D - Math.min(slide, 0.99F));
        a.forward = coast > d + 0.1D ? -push : coast >= d - 0.05D ? 0F : push;
    }

    private static void still(Agent a) {
        a.forward = a.strafe = 0F;
        a.sprint = false;
        a.jump = a.player.isInWater();        // afloat
        a.sneak = a.player.isOnLadder();      // holding on
    }

    /** Open a door or gate that stands shut between the body and the next place. True while seeing to one. */
    private boolean door(Agent a, Node to) {
        EntityPlayerMP p = a.player;
        World w = p.worldObj;
        double feet = p.boundingBox.minY, tx = to.x + 0.5D, tz = to.z + 0.5D;
        // (The middle of the body's way: a door that stands across it is opened; one swung open beside it is brushed past, not clicked shut again.)
        AxisAlignedBB lane = AxisAlignedBB.getBoundingBox(Math.min(p.posX, tx) - 0.1D, feet + 0.05D, Math.min(p.posZ, tz) - 0.1D, Math.max(p.posX, tx) + 0.1D, feet + 1.8D, Math.max(p.posZ, tz) + 0.1D);
        int x0 = Terrain.floor(lane.minX), x1 = Terrain.floor(lane.maxX), z0 = Terrain.floor(lane.minZ), z1 = Terrain.floor(lane.maxZ), y0 = Terrain.floor(feet + 0.05D);
        for (int x = x0; x <= x1; x++) for (int z = z0; z <= z1; z++) for (int y = y0; y <= y0 + 1; y++) {
            Block b = w.getBlock(x, y, z);
            if (!(b instanceof BlockDoor) && !(b instanceof BlockFenceGate)) continue;
            AxisAlignedBB box = b.getCollisionBoundingBoxFromPool(w, x, y, z);
            if (box == null || !box.intersectsWith(lane)) continue;
            if (doorWait > 0) return true;
            try {
                MovingObjectPosition hit = a.aim(x, y, z, -1);
                Packets.place(a.handler, x, y, z, hit.sideHit, p.inventory.getCurrentItem(), (float) (hit.hitVec.xCoord - x), (float) (hit.hitVec.yCoord - y), (float) (hit.hitVec.zCoord - z));
                Packets.swing(a.handler);
                doorWait = SWING;
                doorTries++;
                opened(a, w, x, y, z);
                return true;
            } catch (IllegalArgumentException e) {
                return false; // not in reach yet: walk on up to it
            }
        }
        return false;
    }

    /** A door or gate this body opened, to be shut again behind it. */
    static final class Door {

        final int x, y, z;
        /** Where the body stood when it opened it. */
        final double fromX, fromZ;
        /** When it was last clicked (the world's time), and how often to shut it. */
        long clicked;
        int tries;

        Door(int x, int y, int z, double fromX, double fromZ, long clicked) {
            this.x = x;
            this.y = y;
            this.z = z;
            this.fromX = fromX;
            this.fromZ = fromZ;
            this.clicked = clicked;
        }
    }

    /** A door swings for some ticks after a click (and a mod's door heeds no click while it swings): how long to leave it be. */
    private static final int SWING = 12;

    private static void opened(Agent a, World w, int x, int y, int z) {
        // (A door is known by its lower half.)
        if (w.getBlock(x, y, z) instanceof BlockDoor && (w.getBlockMetadata(x, y, z) & 8) != 0) y--;
        for (Door d : a.doors) if (d.x == x && d.y == y && d.z == z) {
            d.clicked = w.getTotalWorldTime();
            return;
        }
        a.doors.add(new Door(x, y, z, a.player.posX, a.player.posZ, w.getTotalWorldTime()));
        if (a.doors.size() > 8) a.doors.remove(0);
    }

    private static boolean open(World w, int x, int y, int z) {
        Block b = w.getBlock(x, y, z);
        return (b instanceof BlockDoor || b instanceof BlockFenceGate) && (w.getBlockMetadata(x, y, z) & 4) != 0;
    }

    /**
     * The doors and gates this body opened are shut again once it is through them (or has turned away from them):
     * a door left open lets the night into a house, a gate the animals out of a pen. A door is clicked, and looked at
     * again when it has had time to swing: one still open is clicked once more.
     */
    static void shutBehind(Agent a) {
        if (a.doors.isEmpty()) return;
        EntityPlayerMP p = a.player;
        World w = p.worldObj;
        long now = w.getTotalWorldTime();
        for (java.util.Iterator<Door> it = a.doors.iterator(); it.hasNext();) {
            Door d = it.next();
            if (now - d.clicked < SWING && now >= d.clicked) continue;
            Block b = w.getBlock(d.x, d.y, d.z);
            if (!(b instanceof BlockDoor) && !(b instanceof BlockFenceGate) || !open(w, d.x, d.y, d.z)) {
                it.remove(); // shut (by this hand or another), or gone
                continue;
            }
            double dx = p.posX - (d.x + 0.5D), dz = p.posZ - (d.z + 0.5D), far = Math.sqrt(dx * dx + dz * dz);
            if (far > 10D || Math.abs(p.posY - d.y) > 5D || d.tries >= 4) {
                it.remove(); // left behind
                continue;
            }
            // Through it: on the other side from where it was opened, and clear of it. Or turned away from it.
            AxisAlignedBB body = p.boundingBox;
            boolean out = body.maxX < d.x - 0.05D || body.minX > d.x + 1.05D || body.maxZ < d.z - 0.05D || body.minZ > d.z + 1.05D;
            boolean through = dx * (d.fromX - (d.x + 0.5D)) + dz * (d.fromZ - (d.z + 0.5D)) < 0D && out;
            if (!through && far < 3.5D) continue;
            // (Not on another who is in the doorway.)
            boolean clear = true;
            for (Object o : w.playerEntities) {
                net.minecraft.entity.player.EntityPlayer q = (net.minecraft.entity.player.EntityPlayer) o;
                if (Math.abs(q.posX - (d.x + 0.5D)) < 0.9D && Math.abs(q.posZ - (d.z + 0.5D)) < 0.9D && Math.abs(q.posY - d.y) < 2D) clear = false;
            }
            if (!clear) continue;
            float yaw = p.rotationYaw, pitch = p.rotationPitch;
            try {
                MovingObjectPosition hit = a.aim(d.x, d.y, d.z, -1);
                Packets.place(a.handler, d.x, d.y, d.z, hit.sideHit, p.inventory.getCurrentItem(), (float) (hit.hitVec.xCoord - d.x), (float) (hit.hitVec.yCoord - d.y), (float) (hit.hitVec.zCoord - d.z));
                Packets.swing(a.handler);
                d.clicked = now;
                d.tries++;
            } catch (IllegalArgumentException e) {
                // Out of reach or sight from here: a little further on, perhaps; too far, and it is left.
                if (far > 5D) it.remove();
            }
            p.rotationYaw = yaw;
            p.rotationPitch = pitch;
        }
    }

    /** Whether a cell is a doorway or right before one: where a body standing about is in everybody's way. */
    static boolean byDoor(World w, int x, int y, int z) {
        for (int f = -1; f < 4; f++) {
            int nx = x + (f == 0 ? 1 : f == 1 ? -1 : 0), nz = z + (f == 2 ? 1 : f == 3 ? -1 : 0);
            for (int yy = y; yy <= y + 1; yy++) {
                Block b = Sight.block(w, nx, yy, nz);
                if (b instanceof BlockDoor || b instanceof BlockFenceGate) return true;
            }
        }
        return false;
    }

    /** A few steps to the nearest place that is no doorway: what a body left standing in one does of itself. */
    static Navigate aside(final EntityPlayerMP p) {
        Pathfinder.Goal goal = new Pathfinder.Goal() {

            @Override
            public boolean met(Node n) {
                if (n.kind != Pathfinder.STAND || byDoor(p.worldObj, n.x, Terrain.floor(n.feet + 0.01D), n.z)) return false;
                for (Object o : p.worldObj.playerEntities) {
                    net.minecraft.entity.player.EntityPlayer q = (net.minecraft.entity.player.EntityPlayer) o;
                    if (q != p && Terrain.floor(q.posX) == n.x && Terrain.floor(q.posZ) == n.z && Math.abs(q.posY - n.feet) < 2D) return false;
                }
                return true;
            }

            @Override
            public double left(Node n) {
                return 0D;
            }
        };
        Navigate nav = new Navigate(goal, "a place out of the doorway", 1D, false, 160);
        nav.nodes = 300;
        nav.courtesy = true;
        return nav;
    }

    private String noWay(Pathfinder s) {
        Node n = s.best;
        String why = "no way to " + words + ": the nearest a body gets is " + n.x + " " + n.y + " " + n.z;
        if (inTheWay != null) return inTheWay + "; and there is no other way: the nearest a body gets is " + n.x + " " + n.y + " " + n.z;
        if (s.expanded >= nodes) why += " (of " + s.expanded + " places searched; there may be a way further round)";
        else if (s.t.sawUnloaded) why += " (the search stopped where nothing has been seen yet)";
        return why;
    }

    private Map<String, Object> over(Agent a, boolean arrived, String why) {
        shutBehind(a);
        Map<String, Object> m = arrived ? Agent.yes() : Agent.no(why);
        m.put("arrived", arrived);
        m.put("ticks", age);
        m.put("pos", new double[] { Agent.r(a.player.posX), Agent.r(a.player.posY), Agent.r(a.player.posZ) });
        m.put("moves", walked);
        m.put("searches", searches);
        m.put("searched", searched);
        m.put("thought", thought);
        return m;
    }

    @Override
    void stop(Agent a) {
        a.forward = a.strafe = 0F;
        a.jump = a.sprint = a.sneak = false;
    }
}
