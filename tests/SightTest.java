package com.philipxjm.agents;

import java.io.File;
import java.io.PrintStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

import net.minecraft.block.Block;
import net.minecraft.block.material.Material;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.init.Blocks;
import net.minecraft.world.World;
import net.minecraft.world.chunk.Chunk;

import com.philipxjm.agents.sight.Sight;

/**
 * What agents see in made-up worlds, and what searches find in it, written down cell by cell. Run by tests/sight_same.sh
 * with the vision of two versions, which must write the same. SightTest [seed] [file] [the world's folder]; "time" instead of a seed: how fast.
 */
public final class SightTest {

    private static final Block[] KINDS = { Blocks.stone, new Block("dirt", Material.rock, 1D, false), new Block("ore", Material.rock, 1D, false), new Block("leaves", Material.leaves, 1D, false),
        new Block("water", Material.water, 1D, false), new Block("lava", Material.lava, 1D, false), new Block("slab", Material.rock, 0.5D, false), new Block("glass", Material.glass, 1D, false),
        new Block("grass", Material.plants, 1D, false), new Block("chest", Material.rock, 0.9D, true), new Block("machine", Material.rock, 1D, true), new Block("log", Material.rock, 1D, false),
        new Block("cave_air", Material.air, 1D, false) };
    private static final int R = 7;

    /** Hills with caves, ores, trees, pools and things set about; some chunks not loaded. */
    private static World world(Random dice, int dim) {
        World w = new World();
        w.provider.dimensionId = dim;
        for (int cx = -R; cx <= R; cx++) for (int cz = -R; cz <= R; cz++) if (Math.abs(cx) + Math.abs(cz) < 2 || dice.nextInt(25) != 0) w.chunks.put(World.key(cx, cz), new Chunk());
        double a = dice.nextDouble() * 6D, b = dice.nextDouble() * 6D;
        for (int x = -16 * R; x < 16 * R + 16; x++) for (int z = -16 * R; z < 16 * R + 16; z++) {
            int top = 62 + (int) (9D * Math.sin(x / 17D + a) * Math.cos(z / 23D + b));
            for (int y = 0; y <= top; y++) {
                double cave = Math.sin(x / 5D + a) + Math.sin(y / 4D) + Math.sin(z / 6D + b);
                if (cave > 1.7D && y > 3) {
                    if (y < 12) w.set(x, y, z, KINDS[5], 0);
                    else if (dice.nextInt(30) == 0) w.set(x, y, z, KINDS[12], 0);
                    continue;
                }
                int d = dice.nextInt(200);
                w.set(x, y, z, d < 3 ? KINDS[2] : y > top - 3 ? KINDS[1] : KINDS[0], d < 3 ? d : 0);
            }
            for (int y = top + 1; y <= 58; y++) w.set(x, y, z, KINDS[4], 0);
            int d = dice.nextInt(300);
            if (d < 40) w.set(x, top + 1, z, KINDS[8], d % 4);
            else if (d < 60) w.set(x, top + 1, z, KINDS[6 + d % 6], d % 3);
            else if (d == 60) for (int y = 1; y < 6; y++) {
                w.set(x, top + y, z, KINDS[11], 0);
                for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++) if (y > 2 && (i | j) != 0) w.set(x + i, top + y, z + j, KINDS[3], 1);
            }
        }
        return w;
    }

    private static int ground(World w, int x, int z) {
        for (int y = 200; y > 0; y--) if (w.blockExists(x, y, z) && w.getBlock(x, y, z)
            .getMaterial()
            .blocksMovement()) return y;
        return 64;
    }

    private static Method look;
    private static Random eyes;

    private static void look(EntityPlayerMP p, long nanos) throws Exception {
        look.invoke(null, p, nanos);
    }

    private static final String[] WORDS = { "stone", "ore", "ore@1|chest", "~chest|machine", "~ore|chest|log", "nothing", "water|lava", "leaves@1", "~stone" };

    private static void find(World w, EntityPlayerMP p, Random dice, PrintStream out) {
        for (String words : WORDS) for (int limit : new int[] { 1, 8, 200, 3000 }) {
            int radius = 4 + dice.nextInt(93), y0 = dice.nextInt(3) == 0 ? 50 : 0, y1 = dice.nextInt(3) == 0 ? 64 : 255;
            boolean open = dice.nextInt(3) == 0;
            // (And places so far apart, by turns; 0: every block.)
            for (int apart : new int[] { 0, 5 + dice.nextInt(20) }) {
                Scan.Found f = Scan.find(p, new Spec(words), radius, y0, y1, limit, open, apart);
                long sum = 17L;
                for (Scan.Hit h : f.hits) sum = sum * 1000003L + (((h.x * 31L + h.y) * 31L + h.z) * 31L + h.block.id) * 31L + h.meta;
                out.println("find " + words + " " + radius + " " + limit + " " + open + " " + apart + ": " + f.count + " in " + f.chunks + " " + f.unloaded + ", " + f.hits.size() + " " + sum);
            }
        }
    }

    /** Places apart from each other, from many points: a nearer one that comes later puts others out, and makes room for one farther off. */
    private static void apart(EntityPlayerMP p, Random dice, PrintStream out) {
        double x = p.posX, y = p.posY, z = p.posZ;
        for (int i = 0; i < 80; i++) {
            p.to(dice.nextInt(100) - 50, 40 + dice.nextInt(30), dice.nextInt(100) - 50);
            Scan.Found f = Scan.find(p, new Spec(i % 2 == 0 ? "ore" : "~chest|machine"), 60, 0, 255, 1 + dice.nextInt(12), false, 3 + dice.nextInt(30));
            for (Scan.Hit h : f.hits) out.print(h.x + "," + h.y + "," + h.z + " ");
            out.println("of " + f.count);
        }
        p.to(x, y, z);
    }

    private static long known(World w, PrintStream out, String when) {
        long all = 0L;
        for (int cx = -R - 1; cx <= R + 1; cx++) for (int cz = -R - 1; cz <= R + 1; cz++) {
            long sum = 0L, n = 0L, air = 0L;
            for (int x = 0; x < 16; x++) for (int z = 0; z < 16; z++) for (int y = 0; y < 256; y++) {
                Block b = Sight.block(w, cx << 4 | x, y, cz << 4 | z);
                if (b == null) continue;
                if (b == Blocks.air) air++;
                else n++;
                sum += ((long) ((x << 4 | z) << 8 | y) + 1L) * 0x9E3779B97F4A7C15L * (b.id * 64L + Sight.meta(w, cx << 4 | x, y, cz << 4 | z) + 1L) ^ sum >>> 29;
            }
            all += n + air;
            if (n + air > 0L) out.println(when + " chunk " + cx + " " + cz + ": " + n + " blocks " + air + " air " + sum);
        }
        return all;
    }

    private static void same(long seed, String to, File folder) throws Exception {
        Random dice = new Random(seed);
        Sight.load(folder);
        eyes.setSeed(seed);
        long cells = 0L, looks = 0L;
        try (PrintStream out = new PrintStream(to)) {
            World w = world(dice, (int) seed % 3);
            List<EntityPlayerMP> all = new ArrayList<>();
            for (int i = 0; i < 3; i++) all.add(new EntityPlayerMP(w, i));
            // Looks over an edge by themselves, where nothing else has looked yet.
            for (int i = 0; i < 600; i++) {
                EntityPlayerMP p = all.get(i % 3);
                int x = dice.nextInt(160) - 80, z = dice.nextInt(160) - 80, y = dice.nextInt(4) == 0 ? 6 + dice.nextInt(50) : ground(w, x, z) + 1;
                p.to(x + dice.nextDouble(), y, z + dice.nextDouble());
                Sight.glance(p, x + dice.nextInt(5) - 2, y - 1 - dice.nextInt(12), z + dice.nextInt(5) - 2);
            }
            known(w, out, "glances");
            for (int t = 0; t < 400; t++) {
                for (EntityPlayerMP p : all) {
                    if (t % 80 == 0) {
                        // Somewhere else: on the ground, in the rock or a cave, over the hills, at the world's top.
                        int x = dice.nextInt(120) - 60, z = dice.nextInt(120) - 60, how = dice.nextInt(6);
                        p.to(x + dice.nextDouble(), how == 0 ? 5 + dice.nextInt(50) + dice.nextDouble() : how == 1 ? 90 : how == 2 && t > 200 ? 252.5D : ground(w, x, z) + 1D, z + dice.nextDouble());
                    } else if (t % 9 > 2) p.to(p.posX + dice.nextDouble() * 0.5D - 0.2D, p.posY + (dice.nextInt(5) == 0 ? dice.nextDouble() - 0.5D : 0D), p.posZ + dice.nextDouble() * 0.5D - 0.25D);
                    // (All the lines of a round, now and then; else as many as go before the clock is asked: sixteen.)
                    look(p, t % 40 == 7 ? Long.MAX_VALUE / 4L : -1_000_000_000L);
                    if (t % 13 == 0) Sight.near(p);
                    if (t % 7 == 0) Sight.glance(p, (int) Math.floor(p.posX) + dice.nextInt(5) - 2, (int) Math.floor(p.posY) - 1 - dice.nextInt(12), (int) Math.floor(p.posZ) + dice.nextInt(5) - 2);
                    looks++;
                    if (t % 10 == 0) for (int i = 0; i < 20; i++) {
                        int x = (int) p.posX + dice.nextInt(17) - 8, y = (int) p.posY + dice.nextInt(9) - 4, z = (int) p.posZ + dice.nextInt(17) - 8;
                        out.print(Sight.inView(p, x, y, z) ? '1' : '0');
                    }
                }
                // The world changes under them: blocks go and come, chunks too.
                for (int i = 0; i < 30; i++) {
                    EntityPlayerMP p = all.get(i % 3);
                    w.set((int) p.posX + dice.nextInt(13) - 6, (int) p.posY + dice.nextInt(9) - 4, (int) p.posZ + dice.nextInt(13) - 6, dice.nextBoolean() ? Blocks.air : KINDS[dice.nextInt(KINDS.length)], dice.nextInt(4));
                }
                if (t % 50 == 49) {
                    long k = World.key(dice.nextInt(9) - 4, dice.nextInt(9) - 4);
                    if (w.chunks.remove(k) == null) w.chunks.put(k, new Chunk());
                }
                if (t % 100 == 99) {
                    out.println();
                    cells = known(w, out, "tick " + t);
                    find(w, all.get(0), dice, out);
                    apart(all.get(0), dice, out);
                }
                if (t == 250) { // (Kept, and read again.)
                    Sight.save(true);
                    Sight.load(folder);
                    eyes.setSeed(seed + 1L);
                }
            }
        }
        System.err.println("seed " + seed + ": " + looks + " looks, " + cells + " cells known at the end");
    }

    private static void time() throws Exception {
        World w = world(new Random(5), 0);
        Sight.load(null);
        eyes.setSeed(5L);
        EntityPlayerMP p = new EntityPlayerMP(w, 1L);
        Random dice = new Random(6);
        Field next = Class.forName("com.philipxjm.agents.sight.Sight$Eye")
            .getDeclaredField("next"), map = Sight.class.getDeclaredField("EYES");
        next.setAccessible(true);
        map.setAccessible(true);
        for (int round = 0; round < 6; round++) {
            long near = 0L, lines = 0L, far = 0L, search = 0L, common = 0L;
            for (int i = 0; i < 1500; i++) {
                int x = dice.nextInt(120) - 60, z = dice.nextInt(120) - 60;
                p.to(x + 0.5D, ground(w, x, z) + 1D, z + 0.5D);
                long at = System.nanoTime();
                Sight.near(p);
                near += System.nanoTime() - at;
                look(p, -1_000_000_000L);
                Object e = ((java.util.Map<?, ?>) map.get(null)).get(p.getUniqueID());
                int was = next.getInt(e);
                at = System.nanoTime();
                look(p, 300_000L);
                far += System.nanoTime() - at;
                lines += next.getInt(e) - was & (1 << 17) - 1;
            }
            for (int i = 0; i < 20; i++) {
                long at = System.nanoTime();
                Scan.find(p, new Spec("ore@1"), 96, 0, 255, 8, false);
                search += System.nanoTime() - at;
                at = System.nanoTime();
                Scan.find(p, new Spec("stone"), 96, 0, 255, 200, false);
                common += System.nanoTime() - at;
            }
            if (round == 5) System.out.printf("near %.0f us; far %.2f us a line; a rare block sought %.2f ms, a common one %.2f ms%n", near / 1500 / 1e3, far / 1e3 / lines, search / 20 / 1e6, common / 20 / 1e6);
        }
    }

    public static void main(String[] args) throws Exception {
        look = Sight.class.getDeclaredMethod("look", EntityPlayerMP.class, long.class);
        look.setAccessible(true);
        Field f = Sight.class.getDeclaredField("DICE");
        f.setAccessible(true);
        eyes = (Random) f.get(null);
        if (args[0].equals("time")) time();
        else same(Long.parseLong(args[0]), args[1], new File(args[2]));
    }
}
