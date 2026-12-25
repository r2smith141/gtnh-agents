package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

import net.minecraft.block.Block;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;
import net.minecraftforge.oredict.OreDictionary;

/**
 * What a planner means by a kind of thing, as it writes it: "minecraft:log" (any kind of it), "minecraft:log@1" (one
 * kind: the item's damage, a block's kind), "ore:logWood" (whatever the ore dictionary files under the name; * stands
 * for any run of letters), "~copper ore" (whatever is called so, in part, whatever the case), "any:food" (whatever can
 * be eaten; "any:fuel", whatever a furnace burns; "any:tool", whatever wears with use), and several of these with |
 * between for any of them. Items and blocks are matched by the same words: a block is the item it would be in
 * a hand.
 */
final class Spec {

    private static final class One {

        String id;
        int meta = -1;
        Pattern ore, label;
        /** The ore name itself, if it is written without a *. */
        String oreName;
        /** A thing by what it is for: "food", "fuel", "tool". */
        String use;
    }

    final String words;
    private final List<One> any = new ArrayList<>();

    Spec(String words) {
        if (words == null || words.trim()
            .isEmpty()) throw new IllegalArgumentException("what? (\"minecraft:log\", \"minecraft:log@1\", \"ore:logWood\", \"~copper ore\")");
        this.words = words.trim();
        for (String w : this.words.split("\\|")) {
            w = w.trim();
            if (w.isEmpty()) continue;
            One o = new One();
            if (w.startsWith("ore:")) {
                o.ore = glob(w.substring(4), false);
                if (w.indexOf('*') < 0) o.oreName = w.substring(4);
            } else if (w.startsWith("any:")) {
                o.use = w.substring(4).trim();
                if (!o.use.equals("food") && !o.use.equals("fuel") && !o.use.equals("tool")) throw new IllegalArgumentException("\"" + w + "\": any:food, any:fuel or any:tool");
            } else if (w.startsWith("~")) o.label = Pattern.compile(Pattern.quote(w.substring(1).trim()), Pattern.CASE_INSENSITIVE);
            else {
                int at = w.lastIndexOf('@');
                o.id = at < 0 ? w : w.substring(0, at);
                if (o.id.indexOf(':') < 0) o.id = "minecraft:" + o.id;
                if (at >= 0 && !w.substring(at + 1).equals("*")) {
                    try {
                        o.meta = Integer.parseInt(w.substring(at + 1));
                    } catch (NumberFormatException e) {
                        throw new IllegalArgumentException("\"" + w + "\": after @ a number, or * for any");
                    }
                }
                if (Item.itemRegistry.getObject(o.id) == null && Block.getBlockFromName(o.id) == null) throw new IllegalArgumentException("nothing is called " + o.id);
            }
            any.add(o);
        }
    }

    private static Pattern glob(String g, boolean loose) {
        StringBuilder sb = new StringBuilder();
        for (String part : g.split("\\*", -1)) sb.append(sb.length() == 0 ? "" : ".*").append(Pattern.quote(part));
        return Pattern.compile(sb.toString());
    }

    /**
     * The kinds of these that the words may stand for: none is left out that `matches`. Null if it takes more than an id or
     * an ore name to tell.
     */
    java.util.Set<Lookup.Kind> among(Lookup.Names names) {
        java.util.Set<Lookup.Kind> out = new java.util.HashSet<>();
        for (One o : any) {
            if (o.id != null) {
                java.util.Map<Integer, Lookup.Kind> of = names.byId.get(o.id);
                if (of == null) continue;
                if (o.meta < 0) out.addAll(of.values());
                else if (of.containsKey(o.meta)) out.add(of.get(o.meta));
            } else if (o.oreName != null) {
                List<Lookup.Kind> of = names.byOre.get(o.oreName);
                if (of != null) out.addAll(of);
            } else if (o.ore != null) {
                for (java.util.Map.Entry<String, List<Lookup.Kind>> e : names.byOre.entrySet()) if (o.ore.matcher(e.getKey()).matches()) out.addAll(e.getValue());
            } else return null;
        }
        return out;
    }

    boolean matches(ItemStack st) {
        if (st == null || st.getItem() == null) return false;
        String id = null, label = null;
        int[] ores = null;
        for (One o : any) {
            if (o.use != null) {
                if (used(o.use, st)) return true;
            } else if (o.id != null) {
                if (id == null) id = String.valueOf(Item.itemRegistry.getNameForObject(st.getItem()));
                if (o.id.equals(id) && (o.meta < 0 || o.meta == st.getItemDamage())) return true;
            } else if (o.ore != null) {
                if (ores == null) ores = OreDictionary.getOreIDs(st);
                for (int i : ores) if (o.ore.matcher(OreDictionary.getOreName(i)).matches()) return true;
            } else {
                if (label == null) label = label(st);
                if (o.label.matcher(label).find()) return true;
            }
        }
        return false;
    }

    /** A block where it stands: by its own name and kind, or as the item it is in a hand. */
    boolean matches(World w, int x, int y, int z, Block b, int meta) {
        return matches(b, meta, () -> stack(w, x, y, z, b));
    }

    /** A block as it was last seen, which may stand there no more: the world is not asked. */
    boolean matches(Block b, int meta) {
        return matches(b, meta, () -> stack(b, meta));
    }

    /** A block as it was last seen there, whether it still stands or not ({@link Looks}). */
    boolean seen(World w, int x, int y, int z, Block b, int meta) {
        return matches(b, meta, () -> Looks.stack(w, x, y, z, b, meta));
    }

    static ItemStack stack(Block b, int meta) {
        try {
            Item item = Item.getItemFromBlock(b);
            return item == null ? null : new ItemStack(item, 1, b.damageDropped(meta));
        } catch (RuntimeException e) {
            return null;
        }
    }

    private boolean matches(Block b, int meta, java.util.function.Supplier<ItemStack> item) {
        String id = null;
        ItemStack st = null;
        boolean made = false;
        for (One o : any) {
            if (o.id != null) {
                if (id == null) id = Agent.blockName(b);
                if (o.id.equals(id)) {
                    if (o.meta < 0 || o.meta == meta) return true;
                    if (!made) {
                        st = item.get();
                        made = true;
                    }
                    if (st != null && o.meta == st.getItemDamage()) return true;
                }
                continue;
            }
            if (!made) {
                st = item.get();
                made = true;
            }
            if (st == null) continue;
            if (o.use != null) {
                if (used(o.use, st)) return true;
            } else if (o.ore != null) {
                for (int i : OreDictionary.getOreIDs(st)) if (o.ore.matcher(OreDictionary.getOreName(i)).matches()) return true;
            } else if (o.label.matcher(label(st)).find()) return true;
        }
        return false;
    }

    private static boolean used(String use, ItemStack st) {
        try {
            if (use.equals("food")) return st.getItem() instanceof net.minecraft.item.ItemFood;
            if (use.equals("fuel")) return net.minecraft.tileentity.TileEntityFurnace.getItemBurnTime(st) > 0;
            return st.getMaxStackSize() == 1 && (st.getItem().isDamageable() || st.hasTagCompound() && st.getTagCompound().hasKey("InfiTool"));
        } catch (RuntimeException e) {
            return false;
        }
    }

    /** Whether a block's kind (its meta in the world) is all there is to know of it for these words. */
    boolean byName() {
        for (One o : any) if (o.id == null) return false;
        return true;
    }

    /** A block as the item it would be in a hand; null for what is no item (water, fire, a door's upper half). */
    static ItemStack stack(World w, int x, int y, int z, Block b) {
        try {
            Item item = Item.getItemFromBlock(b);
            if (item == null) return null;
            return new ItemStack(item, 1, b.getDamageValue(w, x, y, z));
        } catch (RuntimeException e) {
            return null;
        }
    }

    static String label(ItemStack st) {
        try {
            return String.valueOf(st.getDisplayName());
        } catch (Throwable e) {
            return "";
        }
    }

    static String key(ItemStack st) {
        return Item.itemRegistry.getNameForObject(st.getItem()) + "@" + st.getItemDamage();
    }

    @Override
    public String toString() {
        return words;
    }
}
