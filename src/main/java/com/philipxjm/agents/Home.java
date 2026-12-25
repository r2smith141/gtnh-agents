package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * The agents' own homes: what they themselves have put down and live by. A building is known by its made blocks
 * ({@link Built}), and a first hut has none: walls of plain earth on the ground as it lay, which an order for clay or
 * dirt would dig up again. So a home is read off what the agents put down, whatever it is of: a dozen blocks or more
 * standing near each other with a thing to live by among them (a chest, a furnace, a table, a bed, a door). Kept are
 * the columns of those blocks and all that is shut in by them, from a little under the lowest to the highest.
 * Only geometry here, no world: what stands where is told to it.
 */
final class Home {

    /** Blocks with no more than one cell between them are of one home. */
    private static final int NEAR = 2;
    /** So many blocks make a home: a chest and a furnace on a mine's floor do not. */
    static final int LEAST = 12;
    /** The ground under it that goes with it. */
    private static final int UNDER = 2;

    int x0 = Integer.MAX_VALUE, y0 = Integer.MAX_VALUE, z0 = Integer.MAX_VALUE;
    int x1 = Integer.MIN_VALUE, y1 = Integer.MIN_VALUE, z1 = Integer.MIN_VALUE;
    /** Its blocks, as they were told. */
    List<int[]> cells;
    private boolean[] in;

    private Home() {}

    boolean holds(int x, int y, int z) {
        return x >= x0 && x <= x1 && z >= z0 && z <= z1 && y >= y0 && y <= y1 && in[x - x0 + (z - z0) * (x1 - x0 + 1)];
    }

    String words() {
        return "the agents' own home from " + x0 + " " + z0 + " to " + x1 + " " + z1;
    }

    int[] box() {
        return new int[] { x0, y0, z0, x1, y1, z1 };
    }

    /** The homes among blocks the agents put down: each {x, y, z, 1 if it is a thing to live by}. */
    static List<Home> of(Collection<int[]> placed) {
        Map<Long, int[]> left = new HashMap<>();
        for (int[] b : placed) left.put(key(b[0], b[1], b[2]), b);
        List<Home> out = new ArrayList<>();
        for (int[] b : placed) {
            if (left.remove(key(b[0], b[1], b[2])) == null) continue;
            List<int[]> all = new ArrayList<>();
            all.add(b);
            boolean lived = false;
            for (int i = 0; i < all.size(); i++) {
                int[] c = all.get(i);
                lived |= c[3] != 0;
                for (int dy = -NEAR; dy <= NEAR; dy++) for (int dz = -NEAR; dz <= NEAR; dz++) for (int dx = -NEAR; dx <= NEAR; dx++) {
                    int[] d = left.remove(key(c[0] + dx, c[1] + dy, c[2] + dz));
                    if (d != null) all.add(d);
                }
            }
            if (lived && all.size() >= LEAST) out.add(home(all));
        }
        return out;
    }

    /**
     * Which places of a long list are kept: the latest of them, up to a number, and whatever is of a home, however
     * long ago it was put down (a home is the first thing built, and would be the first forgotten).
     */
    static List<String> latest(List<String> lines, Collection<String> homes, int most) {
        if (lines.size() <= most) return lines;
        List<String> out = new ArrayList<>();
        int from = lines.size() - most;
        for (int i = 0; i < lines.size(); i++) if (i >= from || homes.contains(lines.get(i))) out.add(lines.get(i));
        return out;
    }

    private static long key(int x, int y, int z) {
        return (x & 0x3FFFFFFL) << 38 | (z & 0x3FFFFFFL) << 12 | y & 0xFFFL;
    }

    private static Home home(List<int[]> all) {
        Home h = new Home();
        h.cells = all;
        for (int[] b : all) {
            h.x0 = Math.min(h.x0, b[0]);
            h.y0 = Math.min(h.y0, b[1]);
            h.z0 = Math.min(h.z0, b[2]);
            h.x1 = Math.max(h.x1, b[0]);
            h.y1 = Math.max(h.y1, b[1]);
            h.z1 = Math.max(h.z1, b[2]);
        }
        int w = h.x1 - h.x0 + 1, l = h.z1 - h.z0 + 1;
        h.y0 = Math.max(0, h.y0 - UNDER);
        h.in = new boolean[w * l];
        // (Homes far strung out, a road of blocks from one to the next: the columns alone, with no look for rooms.)
        boolean wide = (long) w * l > 65536L;
        for (int[] b : all) h.in[b[0] - h.x0 + (b[2] - h.z0) * w] = true;
        if (wide) return h;
        // What the outside does not reach over the columns that are not of it is a room, or a yard.
        boolean[] out = new boolean[(w + 2) * (l + 2)];
        int[] q = new int[out.length];
        int top = 0;
        q[top++] = 0;
        out[0] = true;
        while (top > 0) {
            int g = q[--top], x = g % (w + 2), z = g / (w + 2);
            for (int f = 0; f < 4; f++) {
                int nx = x + (f == 0 ? 1 : f == 1 ? -1 : 0), nz = z + (f == 2 ? 1 : f == 3 ? -1 : 0);
                if (nx < 0 || nz < 0 || nx >= w + 2 || nz >= l + 2 || out[nx + nz * (w + 2)]) continue;
                if (nx >= 1 && nz >= 1 && nx <= w && nz <= l && h.in[nx - 1 + (nz - 1) * w]) continue;
                out[nx + nz * (w + 2)] = true;
                q[top++] = nx + nz * (w + 2);
            }
        }
        for (int z = 0; z < l; z++) for (int x = 0; x < w; x++) if (!out[x + 1 + (z + 1) * (w + 2)]) h.in[x + z * w] = true;
        return h;
    }
}
