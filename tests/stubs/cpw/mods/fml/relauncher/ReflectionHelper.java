package cpw.mods.fml.relauncher;

public class ReflectionHelper {

    @SuppressWarnings("unchecked")
    public static <T, E> T getPrivateValue(Class<? super E> c, E of, String... names) {
        try {
            java.lang.reflect.Field f = c.getDeclaredField(names[0]);
            f.setAccessible(true);
            return (T) f.get(of);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        }
    }
}
