package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NBTTagCompound;

/**
 * Mend the Tinkers tools carried, at a Tool Station standing near: each worn one laid in the station with a piece of
 * what its head is made of, and the mended tool taken out; again while it is still worn and a piece does it good.
 * (Such a tool is never thrown away: what was learned on it stays in it.)
 */
final class Mend extends Skill {

    private static Spec stations;

    private final Spec what, with;
    private final double[] near;
    private final int radius, below;

    /** 'what' null: every tool carried; 'below': only tools with fewer uses than this left in them (0: any wear). */
    Mend(Spec what, Spec with, double[] near, int radius, int below) {
        super("mend");
        this.what = what;
        this.with = with;
        this.near = near;
        this.radius = radius;
        this.below = below;
    }

    private static NBTTagCompound tag(ItemStack st) {
        return st != null && st.hasTagCompound() && st.getTagCompound().hasKey("InfiTool") ? st.getTagCompound().getCompoundTag("InfiTool") : null;
    }

    private boolean worn(ItemStack st) {
        NBTTagCompound t = tag(st);
        if (t == null || what != null && !what.matches(st)) return false;
        if (t.getBoolean("Broken")) return true;
        return t.getInteger("Damage") > 0 && (below <= 0 || Inv.left(st) < below);
    }

    /** The slot of the window that holds the first worn tool carried, after those passed over. */
    private int next(List<Integer> passed) {
        int[] own = owns();
        for (int s = 0; s < 36; s++) if (own[s] >= 0 && !passed.contains(s) && worn(in(own[s]))) return s;
        return -1;
    }

    @Override
    Map<String, Object> run() {
        List<String> names = new ArrayList<>();
        for (ItemStack st : p().inventory.mainInventory) if (worn(st)) names.add(st.getDisplayName());
        Map<String, Object> m = Agent.yes();
        Map<String, Integer> mended = new LinkedHashMap<>();
        m.put("mended", mended);
        if (names.isEmpty()) {
            m.put("note", "nothing carried is worn" + (what == null ? "" : " (of " + what + ")"));
            return m;
        }
        if (Inv.count(p(), with) == 0) throw new Failed("carries no " + with + " to mend the " + names.get(0) + " with");
        // (By its number: the Part Builder, the Stencil Table and the pattern chest are the same block, and take no tool.)
        if (stations == null) stations = new Spec("TConstruct:ToolStationBlock@0|TConstruct:ToolForgeBlock");
        double[] c = near != null ? near : new double[] { p().posX, p().posY, p().posZ };
        int y = Terrain.floor(c[1]);
        List<Scan.Hit> hits = new ArrayList<>(Scan.find(w(), c[0], c[1], c[2], stations, radius, y - 12, y + 12, 16, false).hits);
        if (hits.isEmpty()) throw new Failed("no Tool Station within " + radius + " blocks of " + Agent.r(c[0]) + " " + Agent.r(c[1]) + " " + Agent.r(c[2]));
        Collections.sort(hits);
        List<String> notes = new ArrayList<>();
        // A station with parts lying in it is another's work half done: left as it is, and the next one tried.
        Scan.Hit h = null;
        String held = null;
        for (Scan.Hit t : hits) {
            say("going to the Tool Station at " + t.x + " " + t.y + " " + t.z);
            open(t.x, t.y, t.z);
            ItemStack lies = in(1) != null ? in(1) : in(2) != null ? in(2) : in(3);
            if (lies == null) {
                h = t;
                break;
            }
            if (held == null) held = "the Tool Station at " + t.x + " " + t.y + " " + t.z + " has " + lies.getDisplayName() + " lying in it (another's work: left as it is)";
            shut();
        }
        if (h == null) throw new Failed(held + (hits.size() > 1 ? ", and so have the other " + (hits.size() - 1) + " about" : ", and no other stands within " + radius + " blocks"));
        List<Integer> passed = new ArrayList<>();
        int used = 0;
        for (int round = 0; round < 40; round++) {
            int s = next(passed);
            if (s < 0) break;
            int[] own = owns();
            ItemStack tool = in(own[s]);
            String name = tool.getDisplayName();
            int was = Inv.left(tool);
            int piece = -1;
            for (int i = 0; i < 36; i++) if (own[i] >= 0 && in(own[i]) != null && with.matches(in(own[i]))) piece = own[i];
            if (piece < 0) {
                notes.add("no more " + with + " is carried: the " + name + " is left worn (" + was + " uses in it)");
                break;
            }
            say("mending the " + name + " (" + was + " uses left in it)");
            // The tool in the first place, the piece in the second, and what the station makes of them taken.
            if (move(own[s], 1, 1) == 0) throw new Failed("the " + name + " would not go into the Tool Station");
            int went = move(piece, 2, 1);
            pause(2);
            ItemStack made = in(0);
            if (went == 0 || made == null || Inv.left(made) <= was) {
                // (No mending comes of this pair: both taken back.)
                take(null, Tend.ALL, 1);
                take(null, Tend.ALL, 2);
                notes.add("the " + with + " does not mend the " + name);
                passed.add(s);
                continue;
            }
            int now = Inv.left(made);
            take(null, Tend.ALL, 0);
            pause(1);
            // (What the station did not use up comes back too.)
            if (in(1) != null) take(null, Tend.ALL, 1);
            if (in(2) != null) take(null, Tend.ALL, 2);
            used++;
            mended.put(name, now);
        }
        shut();
        m.put("used", used);
        if (!notes.isEmpty()) {
            if (mended.isEmpty()) return fail(m, String.join("; ", notes));
            m.put("notes", notes);
        }
        return m;
    }

    private static Map<String, Object> fail(Map<String, Object> m, String why) {
        Map<String, Object> no = Agent.no(why);
        no.put("mended", m.get("mended"));
        return no;
    }
}
