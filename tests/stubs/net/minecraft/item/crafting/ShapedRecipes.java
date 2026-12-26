package net.minecraft.item.crafting;

public class ShapedRecipes implements IRecipe {

    public final int recipeWidth, recipeHeight;
    public final net.minecraft.item.ItemStack[] recipeItems;
    private final net.minecraft.item.ItemStack out;

    public ShapedRecipes(int w, int h, net.minecraft.item.ItemStack[] in, net.minecraft.item.ItemStack out) {
        recipeWidth = w;
        recipeHeight = h;
        recipeItems = in;
        this.out = out;
    }

    @Override
    public net.minecraft.item.ItemStack getRecipeOutput() {
        return out;
    }
}
