package net.minecraft.util;

public class RegistryNamespaced {

    private final java.util.Map<String, Object> by = new java.util.HashMap<>();
    private final java.util.Map<Object, String> names = new java.util.IdentityHashMap<>();

    public void put(String name, Object o) {
        by.put(name, o);
        names.put(o, name);
    }

    public Object getObject(String name) {
        return by.get(name);
    }

    public String getNameForObject(Object o) {
        return names.get(o);
    }
}
