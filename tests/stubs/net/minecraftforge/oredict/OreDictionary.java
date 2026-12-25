package net.minecraftforge.oredict;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;

/** As Forge 1.7.10 has it: names by item, or by item and damage, and lists that grow. */
public class OreDictionary {

    public static final int WILDCARD_VALUE = 32767;
    private static final List<String> NAMES = new ArrayList<>();
    private static final Map<String, Integer> NUMBERS = new HashMap<>();
    private static final List<List<ItemStack>> STACKS = new ArrayList<>(), SHOWN = new ArrayList<>();
    private static final Map<Item, Map<Integer, List<Integer>>> IDS = new HashMap<>();

    public static void registerOre(String name, ItemStack st) {
        int id = NUMBERS.getOrDefault(name, -1);
        if (id < 0) {
            id = NAMES.size();
            NAMES.add(name);
            NUMBERS.put(name, id);
            STACKS.add(new ArrayList<>());
            SHOWN.add(Collections.unmodifiableList(STACKS.get(id)));
        }
        List<Integer> ids = IDS.computeIfAbsent(st.getItem(), k -> new HashMap<>())
            .computeIfAbsent(st.getItemDamage(), k -> new ArrayList<>());
        if (ids.contains(id)) return;
        ids.add(id);
        STACKS.get(id)
            .add(st);
    }

    public static String[] getOreNames() {
        return NAMES.toArray(new String[0]);
    }

    public static String getOreName(int id) {
        return NAMES.get(id);
    }

    public static List<ItemStack> getOres(String name) {
        return SHOWN.get(NUMBERS.getOrDefault(name, -1));
    }

    public static int[] getOreIDs(ItemStack st) {
        Set<Integer> out = new HashSet<>();
        Map<Integer, List<Integer>> of = IDS.getOrDefault(st.getItem(), Collections.emptyMap());
        out.addAll(of.getOrDefault(WILDCARD_VALUE, Collections.emptyList()));
        out.addAll(of.getOrDefault(st.getItemDamage(), Collections.emptyList()));
        return out.stream()
            .mapToInt(i -> i)
            .toArray();
    }

    public static boolean itemMatches(ItemStack target, ItemStack input, boolean strict) {
        if (input == null || target == null) return input == target;
        return target.getItem() == input.getItem() && (target.getItemDamage() == WILDCARD_VALUE && !strict || target.getItemDamage() == input.getItemDamage());
    }
}
