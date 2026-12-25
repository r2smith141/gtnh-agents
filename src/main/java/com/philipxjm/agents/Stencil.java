package com.philipxjm.agents;

import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;

import net.minecraft.inventory.Container;
import net.minecraft.item.ItemStack;

/**
 * The buttons of Tinkers' Construct's Stencil Table: which pattern a blank one is to be cut to. A player's client tells
 * the server of a press in a packet of its own, no click in a slot does it. Here the same is asked of the table, and
 * only for what its window has a button for. Found by reflection: the mod need not be there.
 */
final class Stencil {

    private Stencil() {}

    /** Press the button of the pattern named, in the window open; without a name, only what there is to choose. */
    static Map<String, Object> choose(Agent a, String what) {
        Container open = a.player.openContainer;
        String window = open.getClass()
            .getName();
        if (!window.equals("tconstruct.tools.inventory.PatternShaperContainer") && !window.equals("tconstruct.tools.inventory.PatternShaperChestContainer"))
            throw new IllegalArgumentException("no Stencil Table's window is open (use the table, or 'tend' it with \"keep\")");
        try {
            Collection<?> all = (Collection<?>) Class.forName("tconstruct.library.crafting.StencilBuilder")
                .getMethod("getStencils")
                .invoke(null);
            Spec spec = what == null ? null : new Spec(what);
            ItemStack chosen = null;
            List<String> offered = new ArrayList<>();
            for (Object o : all) {
                ItemStack s = (ItemStack) o;
                if (s == null) continue;
                offered.add(net.minecraft.item.Item.itemRegistry.getNameForObject(s.getItem()) + "@" + s.getItemDamage() + " " + s.getDisplayName());
                if (chosen == null && spec != null && spec.matches(s)) chosen = s;
            }
            if (chosen == null) {
                Map<String, Object> m = spec == null ? Agent.yes() : Agent.no("the Stencil Table has no button for " + what + " (\"offers\" lists what it has)");
                m.put("offers", offered);
                return m;
            }
            // (A player's window sends the press only with a blank pattern in the table: without one nothing may come of it.)
            ItemStack blank = open.getSlot(0)
                .getStack();
            if (blank == null || !"TConstruct:blankPattern".equals(net.minecraft.item.Item.itemRegistry.getNameForObject(blank.getItem())))
                return Agent.no("there is no blank pattern in slot 0 of the Stencil Table");
            Field f = open.getClass()
                .getField("logic");
            Object logic = f.get(open);
            logic.getClass()
                .getMethod("setSelectedPattern", ItemStack.class)
                .invoke(logic, chosen.copy());
            open.detectAndSendChanges();
            Map<String, Object> m = Agent.yes();
            m.put("chosen", Agent.stack(chosen));
            m.put("window", a.window());
            return m;
        } catch (InvocationTargetException e) {
            throw new IllegalStateException("the Stencil Table failed: " + e.getCause(), e);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("this Tinkers' Construct is not the one this was written for: " + e, e);
        }
    }
}
