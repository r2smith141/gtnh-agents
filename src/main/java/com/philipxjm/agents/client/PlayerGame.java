package com.philipxjm.agents.client;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

import net.minecraft.client.Minecraft;
import net.minecraft.client.network.NetHandlerPlayClient;
import net.minecraft.client.settings.KeyBinding;
import net.minecraft.util.ChatComponentText;
import net.minecraftforge.common.MinecraftForge;

import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;
import org.lwjgl.input.Keyboard;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.philipxjm.agents.GameSide;
import com.philipxjm.agents.Wire;

import cpw.mods.fml.client.registry.ClientRegistry;
import cpw.mods.fml.common.FMLCommonHandler;
import cpw.mods.fml.common.Loader;
import cpw.mods.fml.common.eventhandler.SubscribeEvent;
import cpw.mods.fml.common.gameevent.InputEvent;
import cpw.mods.fml.common.gameevent.TickEvent;

/**
 * The mod in a player's own game: it tells the server that it is there, keeps the board the server sends, puts the
 * agents' pins on JourneyMap, opens the board on a key and shows what the agent looked at is doing ({@link TaskBubble}).
 */
public final class PlayerGame extends GameSide {

    static final Logger LOG = LogManager.getLogger("gtnhagents");
    static final KeyBinding KEY = new KeyBinding("key.gtnhagents.board", Keyboard.KEY_L, "key.categories.gtnhagents");

    /** What the server last sent; null until it has, and on a server without the mod. */
    static List<JsonObject> pins, jobs;
    /** What each agent is at, by its name, in a line or two; null until the server has said (one with an older jar never does). */
    static Map<String, List<String>> tasks;

    private final AtomicReference<String> post = new AtomicReference<>(), taskPost = new AtomicReference<>();
    private NetHandlerPlayClient greeted;
    private MapPins map;
    private int ticks;

    @Override
    public void init() {
        ClientRegistry.registerKeyBinding(KEY);
        FMLCommonHandler.instance()
            .bus()
            .register(this);
        MinecraftForge.EVENT_BUS.register(new TaskBubble());
        // (JourneyMap's classes are named in MapPins alone, which is not loaded without it.)
        if (Loader.isModLoaded("journeymap")) map = new MapPins();
    }

    @Override
    public void heard(String json) {
        // (Each is the whole board, or the tasks of all agents: only the latest of either matters.)
        (json.startsWith("{\"tasks\"") ? taskPost : post).set(json);
    }

    @SubscribeEvent
    public void onTick(TickEvent.ClientTickEvent event) {
        if (event.phase != TickEvent.Phase.END) return;
        Minecraft mc = Minecraft.getMinecraft();
        NetHandlerPlayClient line = mc.getNetHandler();
        if (line == null || mc.thePlayer == null || mc.theWorld == null) {
            if (greeted != null && line == null) forget();
            return;
        }
        if (line != greeted) {
            forget();
            greeted = line;
            JsonObject hello = new JsonObject();
            hello.addProperty("hello", Wire.PROTOCOL);
            hello.addProperty("tasks", true);
            Wire.toServer(hello);
        }
        String json = post.getAndSet(null);
        if (json != null) read(json);
        String told = taskPost.getAndSet(null);
        if (told != null) readTasks(told);
        if (map != null && pins != null) try {
            map.watch(mc.currentScreen);
            if (json != null || ++ticks % 20 == 0) map.show(pins);
        } catch (Throwable t) {
            LOG.error("the agents' pins do not go on JourneyMap", t);
            map = null;
            say("the agents' pins could not be put on JourneyMap (see the log); the board (" + key() + ") lists them");
        }
    }

    private void forget() {
        greeted = null;
        post.set(null);
        taskPost.set(null);
        pins = jobs = null;
        tasks = null;
        if (map != null) try {
            map.clear();
        } catch (Throwable t) {
            LOG.error("taking the agents' pins off JourneyMap", t);
            map = null;
        }
    }

    private void read(String json) {
        try {
            JsonObject o = new JsonParser().parse(json)
                .getAsJsonObject();
            boolean first = pins == null;
            if (first && o.get("protocol")
                .getAsInt() != Wire.PROTOCOL) say("the server's GTNH Agents is of another version than yours: the board may show wrong");
            pins = list(o.getAsJsonArray("pins"));
            jobs = list(o.getAsJsonArray("jobs"));
            if (first) say("press " + key() + " for the agents' job board and pins");
        } catch (RuntimeException e) {
            LOG.error("the board as the server sent it", e);
        }
    }

    private static void readTasks(String json) {
        try {
            Map<String, List<String>> all = new HashMap<>();
            for (Map.Entry<String, JsonElement> e : new JsonParser().parse(json)
                .getAsJsonObject()
                .getAsJsonObject("tasks")
                .entrySet()) {
                List<String> lines = new ArrayList<>();
                for (JsonElement line : e.getValue()
                    .getAsJsonArray()) lines.add(line.getAsString());
                all.put(e.getKey(), lines);
            }
            tasks = all;
        } catch (RuntimeException e) {
            LOG.error("the agents' tasks as the server sent them", e);
        }
    }

    private static List<JsonObject> list(JsonArray a) {
        List<JsonObject> out = new ArrayList<>();
        for (JsonElement e : a) out.add(e.getAsJsonObject());
        return out;
    }

    static String key() {
        return KEY.getKeyCode() == 0 ? "(no key set)" : net.minecraft.client.settings.GameSettings.getKeyDisplayString(KEY.getKeyCode());
    }

    private static void say(String line) {
        ChatComponentText c = new ChatComponentText("[agents] " + line);
        c.getChatStyle()
            .setColor(net.minecraft.util.EnumChatFormatting.GRAY);
        Minecraft.getMinecraft().thePlayer.addChatMessage(c);
    }

    @SubscribeEvent
    public void onKey(InputEvent.KeyInputEvent event) {
        if (KEY.isPressed()) Minecraft.getMinecraft()
            .displayGuiScreen(new BoardScreen());
    }
}
