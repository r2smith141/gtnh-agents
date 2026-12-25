package com.philipxjm.agents;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/**
 * The agents' homes, by geometry alone (no game): the first hut of the play world, from its list of what the agents
 * put down, or one like it. See tests/home.sh.
 */
public final class HomeTest {

    private static int bad;

    private static void is(boolean ok, String what) {
        System.out.println((ok ? "ok    " : "FAIL  ") + what);
        if (!ok) bad++;
    }

    private static List<int[]> hut(int cx, boolean chest) {
        List<int[]> b = new ArrayList<>();
        for (int x = 0; x < 5; x++) for (int z = 0; z < 5; z++) {
            b.add(new int[] { cx + x, 66, z, 0 });
            boolean wall = x == 0 || z == 0 || x == 4 || z == 4;
            if (wall && !(x == 2 && z == 4)) for (int y = 64; y < 66; y++) b.add(new int[] { cx + x, y, z, 0 });
        }
        if (chest) b.add(new int[] { cx + 1, 64, 1, 1 });
        return b;
    }

    public static void main(String[] a) throws Exception {
        List<Home> h = Home.of(hut(0, true));
        is(h.size() == 1, "a hut with a chest in it is a home");
        Home o = h.get(0);
        is(o.holds(2, 63, 2) && o.holds(1, 62, 3), "its floor and the ground under it are kept");
        is(o.holds(0, 65, 0) && o.holds(2, 66, 2) && o.holds(2, 64, 4), "walls, roof and doorway are kept");
        is(!o.holds(5, 63, 2) && !o.holds(-1, 63, 2) && !o.holds(2, 61, 2) && !o.holds(2, 67, 2), "the ground beside, below and the air above are not");
        is(Home.of(hut(0, false)).isEmpty(), "walls with nothing to live by are no home");
        List<int[]> camp = new ArrayList<>();
        for (int i = 0; i < 4; i++) camp.add(new int[] { i, 30, 0, 1 });
        is(Home.of(camp).isEmpty(), "a camp of four stations in a mine is no home");
        List<int[]> two = hut(0, true);
        two.addAll(hut(20, true));
        is(Home.of(two).size() == 2, "two huts apart are two homes");
        List<int[]> yard = new ArrayList<>();
        for (int i = 0; i < 9; i++) for (int[] c : new int[][] { { i, 0 }, { i, 8 }, { 0, i }, { 8, i } }) yard.add(new int[] { c[0], 64, c[1], i == 0 ? 1 : 0 });
        is(Home.of(yard).get(0).holds(4, 63, 4), "a yard shut in by a wall is of the home");
        yard.clear();
        for (int i = 0; i < 20000; i++) yard.add(new int[] { i % 200, 64 + i / 40000, i / 200, 1 });
        long t = System.nanoTime();
        Home.of(yard);
        long ms = (System.nanoTime() - t) / 1000000;
        is(ms < 1000, "twenty thousand blocks gone through in " + ms + " ms");
        List<String> lines = new ArrayList<>();
        for (int i = 0; i < 50; i++) lines.add("0:" + i + ":64:0");
        List<String> kept = Home.latest(lines, java.util.Arrays.asList("0:3:64:0", "0:45:64:0"), 10);
        is(kept.size() == 11 && kept.get(0).equals("0:3:64:0") && kept.get(1).equals("0:40:64:0"), "of a long list the latest are kept, and what is of a home");
        if (a.length > 0) {
            List<int[]> placed = new ArrayList<>();
            for (String k : Files.readAllLines(Paths.get(a[0]))) {
                String[] p = k.split(":");
                int x = Integer.parseInt(p[1]), y = Integer.parseInt(p[2]), z = Integer.parseInt(p[3]);
                // (The chest, the table, the furnace.)
                boolean lived = y == 64 && (x == 184 && z == 377 || x == 186 && z == 377 || x == 184 && z == 379);
                if (y != 63 || x > 190) placed.add(new int[] { x, y, z, lived ? 1 : 0 });
            }
            List<Home> p = Home.of(placed);
            is(p.size() == 1, "the play world has one home: " + (p.isEmpty() ? "none" : p.get(0).words()));
            if (!p.isEmpty()) for (int[] c : new int[][] { { 183, 378 }, { 184, 378 }, { 185, 378 }, { 184, 379 } }) is(p.get(0).holds(c[0], 63, c[1]), "the clay dug from under it at " + c[0] + " 63 " + c[1] + " is kept");
        }
        System.exit(bad == 0 ? 0 : 1);
    }
}
