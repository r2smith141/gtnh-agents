package com.philipxjm.agents;

import java.util.LinkedHashMap;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;
import net.minecraftforge.common.ForgeHooks;

/** What an agent carries: counted, chosen from, and brought to hand by the clicks a player makes in its inventory. */
final class Inv {

    private Inv() {}

    static int count(EntityPlayerMP p, Spec spec) {
        int n = 0;
        for (ItemStack st : p.inventory.mainInventory) if (st != null && spec.matches(st)) n += st.stackSize;
        return n;
    }

    /** The first slot (0 to 35; the hotbar first) holding what the words say, or -1. */
    static int slot(EntityPlayerMP p, Spec spec) {
        ItemStack[] inv = p.inventory.mainInventory;
        for (int i = 0; i < inv.length; i++) if (inv[i] != null && spec.matches(inv[i])) return i;
        return -1;
    }

    private static boolean toldSize;

    static int freeSlots(EntityPlayerMP p) {
        int n = 0;
        ItemStack[] inv = p.inventory.mainInventory;
        // (The 36 places a window shows: what a mod adds beyond them is no room a thing taken can go to.)
        for (int i = 0; i < inv.length && i < 36; i++) if (inv[i] == null) n++;
        if (inv.length != 36 && !toldSize) {
            toldSize = true;
            AgentLog.info("an inventory of " + inv.length + " places (36 are counted)");
        }
        return n;
    }

    /** How many of a stack's kind the inventory still has room for. */
    static int room(EntityPlayerMP p, ItemStack kind) {
        int n = 0;
        ItemStack[] inv = p.inventory.mainInventory;
        for (int i = 0; i < inv.length && i < 36; i++) {
            ItemStack st = inv[i];
            if (st == null) n += kind.getMaxStackSize();
            else if (st.isItemEqual(kind) && ItemStack.areItemStackTagsEqual(st, kind)) n += Math.max(0, st.getMaxStackSize() - st.stackSize);
        }
        return n;
    }

    /** Everything carried, by kind ("id@meta": count). */
    static Map<String, Integer> totals(EntityPlayerMP p) {
        Map<String, Integer> m = new LinkedHashMap<>();
        for (ItemStack st : p.inventory.mainInventory) if (st != null && st.getItem() != null) m.merge(Spec.key(st), st.stackSize, Integer::sum);
        return m;
    }

    /** What was gained between two countings: kinds with more now than before. */
    static Map<String, Integer> gained(Map<String, Integer> before, Map<String, Integer> now) {
        Map<String, Integer> m = new LinkedHashMap<>();
        for (Map.Entry<String, Integer> e : now.entrySet()) {
            int d = e.getValue() - before.getOrDefault(e.getKey(), 0);
            if (d > 0) m.put(e.getKey(), d);
        }
        return m;
    }

    /**
     * How fast a block breaks with a stack in hand (the part of it broken each tick; null the bare hand), as the game
     * would reckon it for this player.
     */
    static float speed(EntityPlayerMP p, ItemStack with, Block b, int x, int y, int z) {
        int cur = p.inventory.currentItem;
        ItemStack keep = p.inventory.mainInventory[cur];
        p.inventory.mainInventory[cur] = with;
        try {
            return b.getPlayerRelativeBlockHardness(p, p.worldObj, x, y, z);
        } catch (RuntimeException e) {
            return 0F;
        } finally {
            p.inventory.mainInventory[cur] = keep;
        }
    }

    /** Whether the block breaks into its drops with the stack in hand (stone by a pickaxe), or into nothing. */
    static boolean harvests(EntityPlayerMP p, ItemStack with, Block b, int meta) {
        int cur = p.inventory.currentItem;
        ItemStack keep = p.inventory.mainInventory[cur];
        p.inventory.mainInventory[cur] = with;
        try {
            return ForgeHooks.canHarvestBlock(b, p, meta);
        } catch (RuntimeException e) {
            return false;
        } finally {
            p.inventory.mainInventory[cur] = keep;
        }
    }

    /**
     * A tool worn out, that is still a thing carried (a Tinkers tool broken, waiting to be mended): no tool at all;
     * a block is slower broken with it than with a bare hand.
     */
    static boolean spent(ItemStack st) {
        return st != null && st.hasTagCompound() && st.getTagCompound().getCompoundTag("InfiTool").getBoolean("Broken");
    }

    /** How many more uses a tool has in it before it is worn out (a thing that does not wear: no end of them). */
    static int left(ItemStack st) {
        if (st == null) return Integer.MAX_VALUE;
        if (st.hasTagCompound() && st.getTagCompound().hasKey("InfiTool")) {
            net.minecraft.nbt.NBTTagCompound t = st.getTagCompound().getCompoundTag("InfiTool");
            if (t.getBoolean("Broken")) return 0;
            int all = t.getInteger("TotalDurability");
            return all <= 0 ? Integer.MAX_VALUE : Math.max(0, all - t.getInteger("Damage"));
        }
        return st.isItemStackDamageable() ? Math.max(0, st.getMaxDamage() - st.getItemDamage()) : Integer.MAX_VALUE;
    }

    /** A choice of what to break a block with: a slot (-1: any hand will do), how long it takes, whether it drops. */
    static final class Tool {

        int slot = -1;
        float speed;
        boolean harvests;

        int ticks() {
            return speed <= 0F ? Integer.MAX_VALUE : speed >= 1F ? 1 : (int) Math.ceil(1F / speed);
        }
    }

    /**
     * The best of what is carried to break a block with: what gets its drops before what does not, then the fastest,
     * and of those as fast as each other what does not wear (a hand, a block) before a tool.
     */
    static Tool best(EntityPlayerMP p, int x, int y, int z) {
        World w = p.worldObj;
        return best(p, w.getBlock(x, y, z), w.getBlockMetadata(x, y, z), x, y, z);
    }

    /** The same for a block that is only thought to be there. */
    static Tool best(EntityPlayerMP p, Block b, int meta, int x, int y, int z) {
        Tool best = new Tool();
        best.speed = speed(p, null, b, x, y, z);
        best.harvests = harvests(p, null, b, meta);
        // (The slot in hand, if it is as good as a bare one, saves a change of hands.)
        ItemStack[] inv = p.inventory.mainInventory;
        for (int i = 0; i < inv.length; i++) {
            ItemStack st = inv[i];
            if (st == null || st.getMaxStackSize() > 1 || spent(st)) continue; // (a tool is one to a slot)
            float s = speed(p, st, b, x, y, z);
            if (s <= 0F) continue; // (one that does not dig at all, as this pack has the plain pickaxes)
            boolean h = harvests(p, st, b, meta);
            // (Of two tools as good, the one with more uses left in it: a second pick carried is gone over to.)
            boolean fresher = best.slot >= 0 && h == best.harvests && s >= best.speed * 0.96F && s <= best.speed * 1.05F && left(st) > left(inv[best.slot]);
            if (h && !best.harvests || h == best.harvests && s > best.speed * 1.05F || fresher) {
                best.slot = i;
                best.speed = s;
                best.harvests = h;
            }
        }
        // (And the one in hand kept while it is not far behind: no change of hands at every block.)
        int cur = p.inventory.currentItem;
        if (best.slot >= 0 && best.slot != cur && inv[cur] != null && inv[cur].getMaxStackSize() == 1 && !spent(inv[cur]) && harvests(p, inv[cur], b, meta) == best.harvests) {
            float s = speed(p, inv[cur], b, x, y, z);
            if (s >= best.speed * 0.96F && left(inv[cur]) + 16 >= left(inv[best.slot])) {
                best.slot = cur;
                best.speed = s;
            }
        }
        if (best.slot < 0) {
            // A hand: the one held if it wears nothing, else any slot that does not.
            ItemStack held = inv[p.inventory.currentItem];
            if (held != null && held.getMaxStackSize() == 1) {
                for (int i = 0; i < 9; i++) if (inv[i] == null || inv[i].getMaxStackSize() > 1) {
                    best.slot = i;
                    break;
                }
            }
        }
        return best;
    }

    /** A tool with no more uses left in it than this is not taken where a better one is carried too. */
    static final int WORN = 16;

    /**
     * What to break a block with when there is no hurry: the good pick is kept for what needs it. Of the tools made for
     * the block that do the same with it as the best would (get its drops, or not) it is the weakest: the lowest level,
     * of one level the slowest. Not one that is nearly worn out (no more than 'keep' uses left), nor one that is far
     * slower: twice the best one's time at the most, and no more than three seconds longer.
     */
    static Tool fit(EntityPlayerMP p, Block b, int meta, int x, int y, int z, int keep) {
        Tool best = best(p, b, meta, x, y, z);
        ItemStack[] inv = p.inventory.mainInventory;
        String kind = b.getHarvestTool(meta);
        if (best.slot < 0 || inv[best.slot] == null || kind == null) return best;
        int low = level(inv[best.slot], kind), cur = p.inventory.currentItem;
        if (low < 0) return best;
        Tool fit = best;
        for (int n = -1; n < inv.length; n++) {
            // (The one in hand first: of two as good it is kept, unless the other has many more uses left.)
            int i = n < 0 ? cur : n;
            ItemStack st = inv[i];
            if (st == null || i == fit.slot || st.getMaxStackSize() > 1 || spent(st) || left(st) <= keep) continue;
            int l = level(st, kind);
            if (l < 0 || l > low || harvests(p, st, b, meta) != best.harvests) continue;
            Tool t = new Tool();
            t.slot = i;
            t.speed = speed(p, st, b, x, y, z);
            t.harvests = best.harvests;
            if (t.speed <= 0F || t.ticks() > Math.min(2L * best.ticks(), best.ticks() + 60L)) continue;
            boolean alike = l == low && t.speed <= fit.speed * 1.05F && t.speed >= fit.speed * 0.95F;
            if (l < low || l == low && t.speed < fit.speed * 0.95F || alike && left(st) > left(inv[fit.slot]) + (fit.slot == cur ? 16 : 0)) {
                fit = t;
                low = l;
            }
        }
        return fit;
    }

    static Tool fit(EntityPlayerMP p, int x, int y, int z, int keep) {
        World w = p.worldObj;
        return fit(p, w.getBlock(x, y, z), w.getBlockMetadata(x, y, z), x, y, z, keep);
    }

    /** What level a stack is as a tool of a kind ("pickaxe"); -1: it is none. */
    private static int level(ItemStack st, String kind) {
        try {
            return st.getItem()
                .getHarvestLevel(st, kind);
        } catch (RuntimeException e) {
            return -1;
        }
    }

    /**
     * Bring an inventory slot (0 to 35) to hand: a hotbar slot is chosen; one of the rest is swapped into the hotbar
     * by a click in the agent's own window (any other window is closed first).
     */
    static void hold(Agent a, int slot) {
        EntityPlayerMP p = a.player;
        if (slot < 0 || slot >= 36) throw new IllegalArgumentException("inventory slots are 0 to 35");
        if (slot < 9) {
            if (p.inventory.currentItem != slot) Packets.held(a.handler, slot);
            return;
        }
        if (p.openContainer != p.inventoryContainer) Packets.closeWindow(a.handler);
        // Into the slot in hand if it is empty or no tool, else the first empty hotbar slot, else the one in hand.
        int to = p.inventory.currentItem;
        ItemStack held = p.inventory.mainInventory[to];
        if (held != null && held.getMaxStackSize() == 1) for (int i = 0; i < 9; i++) if (p.inventory.mainInventory[i] == null) {
            to = i;
            break;
        }
        // (The agent's own window: slots 9 to 35 are the inventory's, by the same numbers.)
        Packets.click(a.handler, slot, to, 2, a.nextAction());
        if (p.inventory.currentItem != to) Packets.held(a.handler, to);
    }

    /** Bring what the words say to hand; false if none is carried. */
    static boolean hold(Agent a, Spec spec) {
        EntityPlayerMP p = a.player;
        ItemStack held = p.inventory.getCurrentItem();
        if (held != null && spec.matches(held)) return true;
        int s = slot(p, spec);
        if (s < 0) return false;
        hold(a, s);
        return true;
    }
}
