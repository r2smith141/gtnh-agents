package gregtech.api.recipe;

public class RecipeMap {

    public static final java.util.Map<String, RecipeMap> ALL_RECIPE_MAPS = new java.util.LinkedHashMap<>();
    public final java.util.List<gregtech.api.util.GTRecipe> all = new java.util.ArrayList<>();

    public java.util.Collection<gregtech.api.util.GTRecipe> getAllRecipes() {
        return java.util.Collections.unmodifiableList(all);
    }
}
