package net.minecraft.item.crafting;

public class FurnaceRecipes {

    private static final FurnaceRecipes ONE = new FurnaceRecipes();
    private final java.util.Map<net.minecraft.item.ItemStack, net.minecraft.item.ItemStack> all = new java.util.HashMap<>();

    public static FurnaceRecipes smelting() {
        return ONE;
    }

    public java.util.Map<net.minecraft.item.ItemStack, net.minecraft.item.ItemStack> getSmeltingList() {
        return all;
    }

    public net.minecraft.item.ItemStack getSmeltingResult(net.minecraft.item.ItemStack st) {
        return null;
    }
}
