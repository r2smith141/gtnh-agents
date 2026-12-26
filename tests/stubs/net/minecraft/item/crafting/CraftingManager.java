package net.minecraft.item.crafting;

public class CraftingManager {

    private static final CraftingManager ONE = new CraftingManager();
    private final java.util.List<IRecipe> all = new java.util.ArrayList<>();

    public static CraftingManager getInstance() {
        return ONE;
    }

    public java.util.List<IRecipe> getRecipeList() {
        return all;
    }
}
