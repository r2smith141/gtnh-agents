package net.minecraftforge.oredict;

public class ShapelessOreRecipe implements net.minecraft.item.crafting.IRecipe {

    private final java.util.ArrayList<Object> in;
    private final net.minecraft.item.ItemStack out;

    public ShapelessOreRecipe(java.util.ArrayList<Object> in, net.minecraft.item.ItemStack out) {
        this.in = in;
        this.out = out;
    }

    @Override
    public net.minecraft.item.ItemStack getRecipeOutput() {
        return out;
    }

    public java.util.ArrayList<Object> getInput() {
        return in;
    }
}
