package net.minecraftforge.oredict;

public class ShapedOreRecipe implements net.minecraft.item.crafting.IRecipe {

    private final Object[] in;
    private final int width, height;
    private final net.minecraft.item.ItemStack out;

    public ShapedOreRecipe(int w, int h, Object[] in, net.minecraft.item.ItemStack out) {
        width = w;
        height = h;
        this.in = in;
        this.out = out;
    }

    @Override
    public net.minecraft.item.ItemStack getRecipeOutput() {
        return out;
    }

    public Object[] getInput() {
        return in;
    }
}
