package net.minecraft.item.crafting;

public class ShapelessRecipes implements IRecipe {

    public final java.util.List<net.minecraft.item.ItemStack> recipeItems;
    private final net.minecraft.item.ItemStack out;

    public ShapelessRecipes(java.util.List<net.minecraft.item.ItemStack> in, net.minecraft.item.ItemStack out) {
        recipeItems = in;
        this.out = out;
    }

    @Override
    public net.minecraft.item.ItemStack getRecipeOutput() {
        return out;
    }
}
