package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.util.MovingObjectPosition;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

/**
 * The planner's way in: JSON over HTTP on a local port. An order is answered when it is over (a walk when the agent
 * has arrived or given up), so whoever plans can think in orders and outcomes. Every answer has "ok", and with it
 * false an "error" that says in words what stood in the way.
 */
final class Control {

    private static final Gson GSON = new GsonBuilder().serializeNulls()
        .disableHtmlEscaping()
        .create();

    private final HttpServer server;
    /** The orders by name: what a POST to /name runs, and what the tool of that name runs for a planner over /mcp. */
    private final Map<String, Route> routes = new LinkedHashMap<>();
    private final String token;

    private interface Route {

        Object run(JsonObject q) throws Exception;
    }

    Control(String host, int port, String token) throws IOException {
        this.token = token == null ? "" : token.trim();
        server = HttpServer.create(new InetSocketAddress(host, port), 0);
        server.setExecutor(Executors.newCachedThreadPool(r -> {
            Thread t = new Thread(r, "gtnhagents-control");
            t.setDaemon(true);
            return t;
        }));

        route("/agents", q -> now(() -> {
            List<Object> out = new ArrayList<>();
            for (Agent a : Agents.INSTANCE.all()) out.add(a.state());
            Map<String, Object> m = Agent.yes();
            m.put("agents", out);
            return m;
        }));
        if (LabWorld.on) for (Map.Entry<String, LabOrders.Order> e : LabOrders.ALL.entrySet()) route("/" + e.getKey(), q -> e.getValue().run(q));
        route("/spawn", q -> now(() -> {
            if (LabWorld.on && q.has("dimension") && num(q, "dimension", 0).intValue() == AgentsMod.labDimension) throw new IllegalArgumentException("agents do not go into the lab: its orders need none");
            double[] at = q.has("at") ? doubles(q, "at", 3) : null;
            Agent a = Agents.INSTANCE.join(str(q, "name"), q.has("dimension") ? num(q, "dimension", 0).intValue() : null, at);
            return a.state();
        }));
        route("/despawn", q -> now(() -> {
            Agents.INSTANCE.leave(agent(q), "despawned");
            return Agent.yes();
        }));
        route("/load", q -> now(() -> {
            // How much of a tick goes where ("anew": and count from now on). "think", "view" (the server's
            // view-distance, never over its own setting: an agent sees no farther than what is loaded), "eyes" (sight.micros, never over what the config gives) and "look" (that of all together) try another setting till the server starts again.
            if (q.has("think")) Load.think(Math.max(0, Math.min(40, num(q, "think", 15).intValue())));
            if (q.has("view")) net.minecraft.server.MinecraftServer.getServer()
                .getConfigurationManager()
                .func_152611_a(Math.max(3, Math.min(Load.view(), num(q, "view", 8).intValue())));
            if (q.has("look")) Load.look(Math.max(0, Math.min(40, num(q, "look", 10).intValue())));
            if (q.has("eyes")) Load.eyes(num(q, "eyes", 700).intValue());
            return Load.told(flag(q, "anew"));
        }));
        route("/state", q -> now(() -> agent(q).state()));
        route("/block", q -> now(() -> {
            int[] at = ints(q, "at", 3);
            return flag(q, "machine") ? agent(q).machine(at[0], at[1], at[2]) : agent(q).block(at[0], at[1], at[2]);
        }));
        route("/region", q -> now(() -> {
            // What stands in a box, cell by cell (y rising, then z, then x): for telling what an errand changed.
            int[] b = ints(q, "box", 6);
            int[] box = { Math.min(b[0], b[3]), Math.max(0, Math.min(b[1], b[4])), Math.min(b[2], b[5]), Math.max(b[0], b[3]), Math.min(255, Math.max(b[1], b[4])), Math.max(b[2], b[5]) };
            if ((long) (box[3] - box[0] + 1) * (box[4] - box[1] + 1) * (box[5] - box[2] + 1) > 400000L) throw new IllegalArgumentException("box: 400000 cells at the most");
            net.minecraft.world.World w = net.minecraft.server.MinecraftServer.getServer()
                .worldServerForDimension(num(q, "dimension", 0).intValue());
            Map<String, Integer> palette = new LinkedHashMap<>();
            List<Integer> cells = new ArrayList<>();
            for (int x = box[0]; x <= box[3]; x++) for (int z = box[2]; z <= box[5]; z++) for (int y = box[1]; y <= box[4]; y++) {
                net.minecraft.block.Block bl = Sight.block(w, x, y, z);
                String k = bl == null ? "unseen" : bl == net.minecraft.init.Blocks.air ? "air" : Agent.blockName(bl) + "@" + Sight.meta(w, x, y, z);
                Integer i = palette.get(k);
                if (i == null) palette.put(k, i = palette.size());
                cells.add(i);
            }
            Map<String, Object> m = Agent.yes();
            m.put("box", box);
            m.put("kinds", new ArrayList<>(palette.keySet()));
            m.put("cells", cells);
            return m;
        }));
        route("/ground", q -> now(() -> {
            Agent a = living(q);
            int[] at = q.has("at") ? ints(q, "at", 2) : new int[] { Terrain.floor(a.player.posX), Terrain.floor(a.player.posZ) };
            return Scan.ground(a.player.worldObj, at[0], at[1], Math.max(1, Math.min(40, num(q, "radius", 16).intValue())), num(q, "y", Terrain.floor(a.player.posY + 0.2D)).intValue());
        }));
        route("/store", q -> {
            int radius = Math.max(1, Math.min(64, num(q, "radius", 16).intValue()));
            Spec in = q.has("in") ? new Spec(str(q, "in")) : Store.chests();
            // With 'look': the chests not opened yet (or with "all", every one) are gone to and looked into first.
            if (q.has("look")) return skill(q, new Store.Look(q.has("near") ? doubles(q, "near", 3) : null, radius, in, "all".equals(q.get("look").getAsString())), 2400);
            return now(() -> {
                Agent a = living(q);
                double[] c = q.has("near") ? doubles(q, "near", 3) : new double[] { a.player.posX, a.player.posY, a.player.posZ };
                return Store.told(a.player.worldObj, c, radius, in);
            });
        });
        route("/entities", q -> now(() -> {
            Map<String, Object> m = Agent.yes();
            m.put("entities", agent(q).entities(Math.min(64D, num(q, "range", 16).doubleValue())));
            return m;
        }));
        route("/stop", q -> now(() -> {
            agent(q).fail("stopped");
            return Agent.yes();
        }));

        // ---- orders that take time
        route("/wait", q -> {
            // What the agent is at, waited on (again): the answer of the order that began it, when it is over.
            Task t = now(() -> {
                Agent a = agent(q);
                return a.task != null && !a.task.courtesy ? a.task : a.last;
            });
            if (t == null) {
                Map<String, Object> m = Agent.yes();
                m.put("idle", true);
                return m;
            }
            if (!q.has("wait")) q.addProperty("wait", 45);
            return await(q, t, 12000);
        });
        route("/queue", q -> {
            if (!q.has("orders") || !q.get("orders").isJsonArray() || q.getAsJsonArray("orders").size() == 0) throw new IllegalArgumentException("orders must be a list of orders");
            String name = str(q, "name");
            List<JsonObject> steps = new ArrayList<>();
            for (JsonElement e : q.getAsJsonArray("orders")) {
                if (!e.isJsonObject() || !e.getAsJsonObject().has("order")) throw new IllegalArgumentException("each of orders is {\"order\": its name, and what the order takes}");
                JsonObject o = e.getAsJsonObject();
                String order = o.get("order").getAsString();
                if (!routes.containsKey(order) || "queue wait next spawn despawn stop agents".contains(order)) throw new IllegalArgumentException("not an order for a queue: " + order);
                o.addProperty("name", name);
                o.remove("wait");
                steps.add(o);
            }
            int repeat = Math.max(1, Math.min(1000, num(q, "repeat", 1).intValue()));
            return skill(q, new Sequence(steps, repeat, this::build), 72000);
        });
        route("/next", q -> {
            long after = num(q, "after", -1).longValue();
            if (after < 0) after = Agents.seq();
            List<Map<String, Object>> ended = Agents.after(after, Math.max(0D, Math.min(600D, num(q, "wait", 60).doubleValue())));
            return now(() -> {
                Map<String, Object> m = Agent.yes();
                m.put("seq", ended.isEmpty() ? Agents.seq() : ended.get(ended.size() - 1).get("seq"));
                m.put("ended", ended);
                List<String> idle = new ArrayList<>();
                Map<String, Object> busy = new LinkedHashMap<>();
                for (Agent a : Agents.INSTANCE.all()) {
                    if (a.task == null || a.task.courtesy) idle.add(a.name);
                    else busy.put(a.name, a.task.what + (a.task.doing() == null ? "" : ": " + a.task.doing()));
                }
                m.put("idle", idle);
                m.put("busy", busy);
                return m;
            });
        });
        route("/inbox", q -> {
            long after = num(q, "after", -1).longValue();
            if (after < 0) after = Inbox.seq();
            List<Map<String, Object>> asks = Inbox.after(after, Math.max(0D, Math.min(600D, num(q, "wait", 30).doubleValue())));
            Map<String, Object> m = Agent.yes();
            m.put("seq", asks.isEmpty() ? Math.max(after, 0L) : asks.get(asks.size() - 1).get("seq"));
            m.put("asks", asks);
            return m;
        });
        route("/tell", q -> now(() -> {
            // An ask from outside the game (another front end, a test): as if said in chat.
            String to = str(q, "to");
            if (!"*".equals(to)) {
                String[] hail = Inbox.hail(to + ", x");
                if (hail == null) throw new IllegalArgumentException("to: an agent's name, or \"*\" for the agents at large");
                to = hail[0];
            }
            Map<String, Object> m = Agent.yes();
            Map<String, Object> looking = null;
            if (q.has("looking")) {
                // (What the asker points at, for a front end that knows it: a block's place.)
                int[] l = ints(q, "looking", 3);
                net.minecraft.world.World w = net.minecraft.server.MinecraftServer.getServer()
                    .worldServerForDimension(q.has("dimension") ? num(q, "dimension", 0).intValue() : 0);
                looking = new LinkedHashMap<>();
                looking.put("at", l);
                net.minecraft.block.Block there = Sight.block(w, l[0], l[1], l[2]);
                if (there != null) looking.put("id", Agent.blockName(there));
            }
            m.put("ask", Inbox.add(q.has("from") ? str(q, "from") : "console", to, str(q, "text"), q.has("at") ? doubles(q, "at", 3) : null, q.has("dimension") ? num(q, "dimension", 0).intValue() : null, looking));
            return m;
        }));
        route("/time", q -> {
            if (BUILDING.get() != null) throw new IllegalArgumentException("not an order for a queue: time");
            return now(() -> Time.ask(whole(q, "rate"), whole(q, "ticks"), whole(q, "auto"), q.has("hold") ? num(q, "hold", 0).doubleValue() : null, flag(q, "idle")));
        });
        route("/say", q -> now(() -> {
            Map<String, Object> m = Agent.yes();
            m.put("heardBy", Inbox.note(q.has("player") ? str(q, "player") : null, str(q, "text")));
            return m;
        }));
        route("/pin", q -> now(() -> {
            // (Where the agent says, and not a word of what stands there: see Board.)
            Agent a = agent(q);
            int[] at = q.has("at") ? ints(q, "at", 3) : new int[] { Terrain.floor(a.player.posX), Terrain.floor(a.player.posY), Terrain.floor(a.player.posZ) };
            Map<String, Object> m = Agent.yes();
            m.put("pin", Board.pin(a.name, at, num(q, "dimension", a.player.dimension).intValue(), str(q, "label"), str(q, "note"), str(q, "color")));
            return m;
        }));
        route("/unpin", q -> now(() -> {
            Board.unpin(str(q, "id"), "a planner");
            return Agent.yes();
        }));
        route("/pins", q -> now(() -> {
            Map<String, Object> m = Agent.yes();
            m.put("pins", Board.pins());
            return m;
        }));
        route("/job", q -> now(() -> {
            Map<String, Object> m = Agent.yes();
            try {
                m.put("job", Board.job(str(q, "id"), str(q, "expect"), str(q, "routine"), q.has("args") && q.get("args").isJsonObject() ? q.getAsJsonObject("args") : null, str(q, "team"), q.has("data") && q.get("data").isJsonObject() ? q.getAsJsonObject("data") : null, str(q, "goal"), str(q, "done"), str(q, "items"), q.has("area") ? ints(q, "area", 6) : null, q.has("at") ? ints(q, "at", 3) : null, q.has("dimension") ? num(q, "dimension", 0).intValue() : null, str(q, "who"), str(q, "status"), str(q, "note")));
            } catch (Board.Lost e) {
                m = Agent.no(e.getMessage());
                m.put("kind", "expect");
            }
            return m;
        }));
        route("/jobs", q -> now(() -> {
            Map<String, Object> m = Agent.yes();
            m.put("jobs", Board.jobs(str(q, "status")));
            return m;
        }));
        route("/players", q -> now(() -> {
            List<Object> out = new ArrayList<>();
            for (Object o : net.minecraft.server.MinecraftServer.getServer()
                .getConfigurationManager().playerEntityList) {
                EntityPlayerMP p = (EntityPlayerMP) o;
                Map<String, Object> one = new LinkedHashMap<>();
                one.put("name", p.getCommandSenderName());
                one.put("agent", Agents.INSTANCE.is(p));
                one.put("pos", new double[] { Agent.r(p.posX), Agent.r(p.posY), Agent.r(p.posZ) });
                one.put("dimension", p.dimension);
                one.put("health", p.getHealth());
                if (!Agents.INSTANCE.is(p)) {
                    Map<String, Object> looking = Inbox.looking(p, 48D);
                    if (looking != null) one.put("looking", looking);
                }
                out.add(one);
            }
            Map<String, Object> m = Agent.yes();
            m.put("players", out);
            m.put("roster", Agents.INSTANCE.roster());
            return m;
        }));
        route("/base", q -> now(() -> {
            // What is built about a place (the agent's, a point, or where a player stands), and the claims.
            Agent a = living(q);
            net.minecraft.world.World w = a.player.worldObj;
            if (q.has("claim")) {
                Built.Claim c = Built.claim(w, q.has("as") ? str(q, "as") : "claim", ints(q, "claim", 6), q.has("by") ? str(q, "by") : null);
                Map<String, Object> m = Agent.yes();
                m.put("claimed", c.json());
                return m;
            }
            if (q.has("unclaim")) {
                if (!Built.unclaim(w, str(q, "unclaim"))) throw new IllegalArgumentException("no claim called " + str(q, "unclaim"));
                return Agent.yes();
            }
            double[] c;
            if (q.has("player")) {
                EntityPlayerMP other = net.minecraft.server.MinecraftServer.getServer()
                    .getConfigurationManager()
                    .func_152612_a(str(q, "player"));
                if (other == null) throw new IllegalArgumentException("no player named " + str(q, "player") + " is in the world");
                if (other.dimension != a.player.dimension) throw new IllegalStateException(str(q, "player") + " is in another dimension (" + other.dimension + ")");
                c = new double[] { other.posX, other.posY, other.posZ };
            } else c = q.has("near") ? doubles(q, "near", 3) : new double[] { a.player.posX, a.player.posY, a.player.posZ };
            int radius = Math.max(8, Math.min(96, num(q, "radius", 48).intValue()));
            List<Object> sites = new ArrayList<>();
            List<Built.Site> found = Built.about(w, c[0], c[2], radius);
            // (A house nobody has seen a sign of is not told of.)
            found.removeIf(s -> s.marks.stream().noneMatch(k -> Sight.known(w, k[0], k[1], k[2])) || !Built.shown(w, s).any);
            final double[] from = c;
            found.removeIf(s -> {
                Built.Shown v = Built.shown(w, s);
                return v.x1 < from[0] - radius || v.x0 > from[0] + radius || v.z1 < from[2] - radius || v.z0 > from[2] + radius;
            });
            found.sort(java.util.Comparator.comparingDouble(s -> {
                Built.Shown v = Built.shown(w, s);
                return Math.max(Math.max(v.x0 - from[0], from[0] - v.x1), Math.max(v.z0 - from[2], from[2] - v.z1));
            }));
            for (Built.Site s : found) {
                if (sites.size() >= 6) break;
                sites.add(Built.told(w, s, a.player.posX, a.player.posY, a.player.posZ));
            }
            Map<String, Object> m = Agent.yes();
            m.put("about", new double[] { Agent.r(c[0]), Agent.r(c[1]), Agent.r(c[2]) });
            m.put("built", sites);
            if (found.size() > sites.size()) m.put("more", found.size() - sites.size());
            List<Object> homes = new ArrayList<>();
            for (Home h : Built.homes(w)) if (h.x1 >= c[0] - radius && h.x0 <= c[0] + radius && h.z1 >= c[2] - radius && h.z0 <= c[2] + radius) homes.add(h.box());
            if (!homes.isEmpty()) m.put("homes", homes);
            List<Object> claims = new ArrayList<>();
            for (Built.Claim cl : Built.claims(w)) claims.add(cl.json());
            if (!claims.isEmpty()) m.put("claims", claims);
            if (sites.isEmpty()) m.put("note", "nothing built has been seen within " + radius + " blocks: no door, chest, bed or table among made blocks");
            else m.put("note", "what is in a box here (and a claim) is somebody's: walked through by its doors, its chests and machines used, nothing of it broken or dug unless the player asks");
            return m;
        }));
        route("/made", q -> now(() -> {
            // What counts as made about an agent, by kind (for whoever tunes what a building is known by).
            Agent a = living(q);
            int r = Math.max(1, Math.min(96, num(q, "radius", 48).intValue()));
            net.minecraft.world.World w = a.player.worldObj;
            int px = Terrain.floor(a.player.posX), pz = Terrain.floor(a.player.posZ);
            Map<String, Integer> kinds = new java.util.TreeMap<>();
            for (int x = px - r; x <= px + r; x++) for (int z = pz - r; z <= pz + r; z++) {
                if (!w.blockExists(x, 64, z)) continue;
                for (int y = 0; y < 256; y++) {
                    net.minecraft.block.Block b = Sight.block(w, x, y, z);
                    if (b != null && b != net.minecraft.init.Blocks.air && Built.made(b, Sight.meta(w, x, y, z))) kinds.merge(Agent.blockName(b) + "@" + Sight.meta(w, x, y, z), 1, Integer::sum);
                }
            }
            Map<String, Object> m = Agent.yes();
            m.put("made", kinds);
            return m;
        }));
        route("/follow", q -> {
            String who = str(q, "player");
            if (who == null) throw new IllegalArgumentException("player: whom to follow");
            return skill(q, new Skills.Follow(who, Math.max(1.5D, Math.min(16D, num(q, "range", 3).doubleValue())), span(q, 12000)), 12000);
        });
        route("/give", q -> {
            List<Tend.Move> what = q.has("take") ? moves(q, "take", true) : new ArrayList<>();
            if (q.has("what")) what.add(new Tend.Move(new Spec(str(q, "what")), q.has("count") ? Math.max(1, num(q, "count", 1).intValue()) : Tend.ALL, -1));
            if (what.isEmpty()) throw new IllegalArgumentException("what to give? (what, count)");
            return skill(q, new Skills.Give(str(q, "to"), what, span(q, 2400)), 2400);
        });
        route("/explore", q -> {
            int[] y = q.has("y") ? ints(q, "y", 2) : new int[] { 0, 255 };
            Skills.Explore ex = new Skills.Explore(new Spec(str(q, "what")), Math.max(128, Math.min(4096, num(q, "far", 512).intValue())), y[0], y[1], flag(q, "exposed"), span(q, 12000));
            if (q.has("heading")) {
                String h = str(q, "heading").toLowerCase(java.util.Locale.ROOT);
                double dx = (h.contains("east") ? 1 : 0) - (h.contains("west") ? 1 : 0), dz = (h.contains("south") ? 1 : 0) - (h.contains("north") ? 1 : 0);
                if (dx == 0 && dz == 0) throw new IllegalArgumentException("heading: north, south, east, west, or two of them (northeast)");
                double len = Math.sqrt(dx * dx + dz * dz);
                ex.heading = new double[] { dx / len, dz / len };
            }
            return skill(q, ex, 12000);
        });
        route("/hold", q -> order(q, new Tasks.Hold(num(q, "forward", 0).floatValue(), num(q, "strafe", 0).floatValue(), flag(q, "jump"), flag(q, "sneak"), flag(q, "sprint"), ticks(q, "ticks", 20))));
        route("/walk", q -> {
            double[] to = doubles(q, "to", 2);
            Tasks.Walk walk = new Tasks.Walk(to[0], to[1], num(q, "range", 0.3).doubleValue(), flag(q, "sprint"), ticks(q, "ticks", 600));
            walk.wary = true;
            return order(q, walk);
        });
        route("/goto", q -> {
            // to: [x, y, z] or [x, z]; or block: [x, y, z], to come to where the block can be touched.
            double range = num(q, "range", 0).doubleValue(), maxFall = Math.max(0D, Math.min(20D, num(q, "maxFall", 3).doubleValue()));
            Pathfinder.Goal goal;
            String words;
            if (q.has("player")) {
                // To a player (or another agent), where they stand now.
                String who = str(q, "player");
                double[] at = now(() -> {
                    EntityPlayerMP other = net.minecraft.server.MinecraftServer.getServer()
                        .getConfigurationManager()
                        .func_152612_a(who);
                    if (other == null) throw new IllegalArgumentException("no player named " + who + " is in the world");
                    if (other.dimension != living(q).player.dimension) throw new IllegalStateException(who + " is in another dimension (" + other.dimension + ")");
                    return new double[] { other.posX, other.posY, other.posZ };
                });
                goal = Pathfinder.near(at[0], at[1], at[2], Math.max(range, 2.5D));
                return skill(q, new Skills.Travel(goal, at[0], at[1], at[2], who, span(q, 2400)), 2400);
            } else if (q.has("block")) {
                int[] b = ints(q, "block", 3);
                EntityPlayerMP body = now(() -> living(q).player);
                goal = Pathfinder.reach(body, b[0], b[1], b[2]);
                words = "within reach of the block at " + b[0] + " " + b[1] + " " + b[2];
            } else if (q.has("to") && q.getAsJsonArray("to").size() == 2) {
                double[] to = doubles(q, "to", 2);
                goal = Pathfinder.near(to[0], null, to[1], Math.max(range, 0.5D));
                words = Agent.r(to[0]) + " " + Agent.r(to[1]);
                if (!flag(q, "walk")) return skill(q, new Skills.Travel(goal, to[0], null, to[1], words, span(q, 2400)), 2400);
            } else {
                double[] to = doubles(q, "to", 3);
                goal = Pathfinder.near(to[0], to[1], to[2], Math.max(range, 0.75D));
                words = Agent.r(to[0]) + " " + Agent.r(to[1]) + " " + Agent.r(to[2]);
                if (!flag(q, "walk")) return skill(q, new Skills.Travel(goal, to[0], to[1], to[2], words, span(q, 2400)), 2400);
            }
            return order(q, new Navigate(goal, words, maxFall, flag(q, "sprint"), ticks(q, "ticks", 2400)));
        });
        route("/dig", q -> {
            int[] at = ints(q, "at", 3);
            return order(q, new Tasks.Dig(at[0], at[1], at[2], ticks(q, "ticks", 1200), flag(q, "built")));
        });
        route("/find", q -> now(() -> {
            Agent a = living(q);
            Spec what = new Spec(str(q, "what"));
            int radius = Math.max(1, Math.min(96, num(q, "radius", 32).intValue())), limit = Math.max(1, Math.min(200, num(q, "limit", 16).intValue()));
            int[] y = q.has("y") ? ints(q, "y", 2) : new int[] { 0, 255 };
            int apart = Math.max(0, Math.min(96, num(q, "apart", 0).intValue()));
            Scan.Found f = Scan.find(a.player, what, radius, y[0], y[1], limit, flag(q, "exposed"), apart);
            Map<String, Object> m = Agent.yes();
            m.put("count", f.count);
            if (apart > 0) m.put("apart", apart);
            List<Object> hits = new ArrayList<>();
            for (Scan.Hit h : f.hits) hits.add(h.json(a.player.worldObj));
            m.put("nearest", hits);
            if (f.unloaded > 0) m.put("note", f.unloaded + " of the " + (f.chunks + f.unloaded) + " chunks in the radius are not loaded, and were not looked in");
            return m;
        }));
        route("/equip", q -> now(() -> {
            Agent a = living(q);
            Spec what = new Spec(str(q, "what"));
            if (!Inv.hold(a, what)) return Agent.no("no " + what + " is carried");
            Map<String, Object> m = Agent.yes();
            m.put("held", a.player.inventory.currentItem);
            m.put("item", Agent.stack(a.player.inventory.getCurrentItem()));
            return m;
        }));
        route("/break", q -> {
            int[] at = ints(q, "at", 3);
            return skill(q, new Skills.Break(at[0], at[1], at[2], flag(q, "anyhow"), span(q, 2400)), 2400);
        });
        route("/collect", q -> skill(q, new Skills.Collect(Math.max(1D, Math.min(32D, num(q, "range", 8).doubleValue())), q.has("what") ? new Spec(str(q, "what")) : null, span(q, 1200)), 1200));
        route("/eat", q -> skill(q, new Skills.Eat(q.has("what") ? new Spec(str(q, "what")) : null, Math.max(1, Math.min(20, num(q, "upTo", 20).intValue()))), 1200));
        route("/place", q -> {
            int[] at = ints(q, "at", 3);
            int side = num(q, "side", -1).intValue();
            if (side < -1 || side > 5) throw new IllegalArgumentException("side must be 0 to 5");
            Skills.Place pl = new Skills.Place(at[0], at[1], at[2], new Spec(str(q, "what")), side, flag(q, "stay"));
            if (q.has("from")) pl.from = ints(q, "from", 3);
            return skill(q, pl, 2400);
        });
        route("/cast", q -> {
            int[] at = ints(q, "at", 3);
            Portal.Cast c = new Portal.Cast(at[0], at[1], at[2]);
            if (q.has("from")) c.from = ints(q, "from", 3);
            return skill(q, c, 1200);
        });
        route("/portal", q -> {
            int[] at = ints(q, "at", 3);
            String axis = q.has("axis") ? str(q, "axis") : "x";
            if (!axis.equals("x") && !axis.equals("z")) throw new IllegalArgumentException("axis: \"x\" or \"z\" (the way the frame's four blocks run from 'at')");
            return skill(q, new Portal.Frame(at[0], at[1], at[2], axis.equals("x"), !q.has("light") || flag(q, "light")), 6000);
        });
        route("/through", q -> {
            Portal.Through t = new Portal.Through(q.has("at") ? ints(q, "at", 3) : null, Math.max(2, Math.min(96, num(q, "radius", 32).intValue())), span(q, 2400));
            t.to = q.has("to") ? ints(q, "to", 3) : null;
            t.stay = flag(q, "stay");
            if (t.stay && t.to != null) throw new IllegalArgumentException("'to' or 'stay', not both");
            return skill(q, t, 2400);
        });
        route("/gather", q -> {
            Spec what = new Spec(str(q, "what"));
            int[] y = q.has("y") ? ints(q, "y", 2) : new int[] { 0, 255 };
            int n = Math.max(1, num(q, "count", 1).intValue()), radius = Math.max(1, Math.min(96, num(q, "radius", 32).intValue()));
            Skills.Gather g = new Skills.Gather(what, q.has("want") ? new Spec(str(q, "want")) : null, n, radius, y[0], y[1], !flag(q, "exposed"), span(q, 12000));
            if (q.has("near")) g.near = doubles(q, "near", 3);
            g.hanging = flag(q, "hanging");
            if (q.has("spare")) g.spare = Math.max(0, num(q, "spare", 10).intValue());
            return skill(q, g, 12000);
        });
        route("/quests", q -> now(() -> {
            // A player's quest book: the agent's own, or that of the player named.
            java.util.UUID who;
            if (q.has("player")) {
                EntityPlayerMP other = net.minecraft.server.MinecraftServer.getServer()
                    .getConfigurationManager()
                    .func_152612_a(str(q, "player"));
                if (other == null) throw new IllegalArgumentException("no player named " + str(q, "player") + " is in the world");
                who = other.getUniqueID();
            } else who = agent(q).player.getUniqueID();
            return Quests.told(who, q.has("like") ? str(q, "like") : null, q.has("id") ? str(q, "id") : null, Math.max(1, Math.min(40, num(q, "limit", 10).intValue())));
        }));
        route("/tick", q -> now(() -> Claims.tick(living(q), str(q, "id"))));
        route("/handin", q -> now(() -> Claims.handIn(living(q), str(q, "id"))));
        route("/claim", q -> now(() -> Claims.claim(living(q), str(q, "id"), q.has("choice") ? num(q, "choice", -1).intValue() : null)));
        route("/party", q -> now(() -> Party.told(agent(q), q.has("accept") ? num(q, "accept", -1).intValue() : null)));
        route("/items", q -> looked(() -> {
            Map<String, Object> m = Agent.yes();
            // 'what': every kind the words stand for (all that goes by an ore name), for a planner that counts stock.
            if (q.has("what")) m.put("items", Machines.matching(new Spec(str(q, "what")), Math.max(1, Math.min(2000, num(q, "limit", 200).intValue()))));
            else m.put("items", Machines.named(str(q, "like"), Math.max(1, Math.min(100, num(q, "limit", 20).intValue()))));
            return m;
        }));
        route("/recipes", q -> looked(() -> {
            // 'of': what is made of a thing, instead of what makes it.
            boolean of = q.has("of");
            Spec what = new Spec(str(q, of ? "of" : "what"));
            // (The scheduler wants every way there is; a planner who asks for eight gets eight.)
            int limit = Math.max(1, Math.min(2000, num(q, "limit", 8).intValue()));
            String machine = q.has("machine") ? str(q, "machine") : null;
            List<Map<String, Object>> machines = Machines.recipes(what, of, machine, limit);
            if (of) {
                Map<String, Object> m = Agent.yes();
                List<Object> list = new ArrayList<>();
                List<Recipes.Entry> taking = Recipes.taking(what);
                for (Recipes.Entry e : taking) {
                    if (list.size() >= limit) break;
                    list.add(e.json());
                }
                m.put("count", taking.size());
                m.put("crafting", list);
                net.minecraft.item.ItemStack burnt = Recipes.burnt(what);
                if (burnt != null) m.put("furnace", Agent.stack(burnt));
                if (!machines.isEmpty()) m.put("machines", machines);
                else if (Machines.failed() != null) m.put("note", Machines.failed());
                return m;
            }
            List<Recipes.Entry> made = machine != null ? new ArrayList<>() : Recipes.making(what);
            Map<String, Object> m = Agent.yes();
            m.put("count", made.size());
            List<Object> list = new ArrayList<>();
            for (Recipes.Entry e : made) {
                if (list.size() >= limit) break;
                list.add(e.json());
            }
            m.put("crafting", list);
            List<Object> smelt = new ArrayList<>();
            for (net.minecraft.item.ItemStack[] io : Recipes.smelting(what)) {
                if (smelt.size() >= limit) break;
                Map<String, Object> one = new LinkedHashMap<>();
                one.put("makes", Agent.stack(io[1]));
                one.put("of", Recipes.name(io[0]));
                smelt.add(one);
            }
            if (!smelt.isEmpty()) m.put("furnace", smelt);
            if (!machines.isEmpty()) m.put("machines", machines);
            else if (Machines.failed() != null) m.put("note", Machines.failed());
            return m;
        }));
        route("/craft", q -> {
            Spec what = new Spec(str(q, "what"));
            int n = Math.max(1, Math.min(2304, num(q, "count", 1).intValue()));
            return skill(q, new Craft(what, n, q.has("using") ? new Spec(str(q, "using")) : null), 2400);
        });
        route("/fetch", q -> {
            List<Tend.Move> takes = moves(q, "take", false);
            if (q.has("what")) takes.add(new Tend.Move(new Spec(str(q, "what")), q.has("count") ? Math.max(1, num(q, "count", 1).intValue()) : Tend.ALL, -1));
            if (takes.isEmpty()) throw new IllegalArgumentException("what to fetch: 'what' (and 'count'), or 'take': [{what, count}, ...]");
            for (Tend.Move t : takes) if (t.what == null) throw new IllegalArgumentException("each thing to fetch needs a 'what'");
            return skill(q, new Store.Fetch(takes, q.has("near") ? doubles(q, "near", 3) : null, Math.max(1, Math.min(64, num(q, "radius", 16).intValue())), q.has("in") ? new Spec(str(q, "in")) : Store.chests()), 2400);
        });
        route("/stow", q -> {
            List<Spec> what = new ArrayList<>();
            if (q.has("what") && !"all".equals(str(q, "what"))) {
                if (q.get("what").isJsonArray()) for (JsonElement e : q.getAsJsonArray("what")) what.add(new Spec(e.getAsString()));
                else what.add(new Spec(str(q, "what")));
            }
            return skill(q, new Store.Stow(what, q.has("except") ? new Spec(str(q, "except")) : null, q.has("near") ? doubles(q, "near", 3) : null, Math.max(1, Math.min(64, num(q, "radius", 16).intValue())), q.has("in") ? new Spec(str(q, "in")) : Store.chests(), q.has("in")), 2400);
        });
        route("/tend", q -> {
            int[] at = ints(q, "at", 3);
            Tend t = new Tend(at[0], at[1], at[2], moves(q, "take", true), moves(q, "put", false), flag(q, "keep"));
            t.then = moves(q, "then", true);
            return skill(q, t, 1200);
        });
        route("/mend", q -> skill(q, new Mend(q.has("what") ? new Spec(str(q, "what")) : null, new Spec(q.has("with") ? str(q, "with") : "minecraft:flint"),
            q.has("near") ? doubles(q, "near", 3) : null, Math.max(2, Math.min(64, num(q, "radius", 16).intValue())), Math.max(0, num(q, "below", 0).intValue())), 1200));
        route("/smelt", q -> {
            Spec what = q.has("what") ? new Spec(str(q, "what")) : null;
            int n = Math.max(1, num(q, "count", 2304).intValue()), radius = Math.max(2, Math.min(48, num(q, "radius", 16).intValue()));
            Spec fuel = q.has("fuel") ? new Spec(str(q, "fuel")) : null;
            Smelt sm = new Smelt(what, n, fuel, radius, flag(q, "stay"), span(q, 14400));
            if (q.has("near")) sm.near = doubles(q, "near", 3);
            return skill(q, sm, 14400);
        });
        route("/use", q -> {
            boolean sneak = flag(q, "sneak");
            int toward = q.has("toward") ? num(q, "toward", -1).intValue() : -1;
            if (q.has("toward") && (toward < 0 || toward > 5)) throw new IllegalArgumentException("toward: 0 to 5, a side of the block");
            if (toward >= 0 && !q.has("at") && !(q.has("on") && q.get("on").isJsonArray())) throw new IllegalArgumentException("toward: only with 'at', the block clicked");
            if (sneak && !q.has("at") && !q.has("on")) throw new IllegalArgumentException("sneak: only with 'at' or 'on', the block clicked");
            if (!q.has("at") && !q.has("on")) return order(q, new Tasks.UseItem(q.has("release") ? ticks(q, "release", 0) : 0));
            // ('on' a place is 'at' it.)
            if (q.has("on") && q.get("on").isJsonArray() && !q.has("at")) q.add("at", q.remove("on"));
            if (q.has("on")) {
                // The nearest blocks of a kind, each used once (buckets filled at water).
                String with = q.has("with") ? str(q, "with") : null;
                Skills.Apply ap = new Skills.Apply(0, 0, 0, with == null || "hand".equals(with) ? null : new Spec(with), -1, Math.max(1, Math.min(64, num(q, "times", 1).intValue())));
                ap.on = new Spec(str(q, "on"));
                ap.sneak = sneak;
                ap.radius = Math.max(1, Math.min(96, num(q, "radius", 32).intValue()));
                if (q.has("area")) {
                    // A field: every block of the kind in a box (all of them, unless 'times' says how many).
                    int[] b = ints(q, "area", 6);
                    int[] box = { Math.min(b[0], b[3]), Math.min(b[1], b[4]), Math.min(b[2], b[5]), Math.max(b[0], b[3]), Math.max(b[1], b[4]), Math.max(b[2], b[5]) };
                    if (box[3] - box[0] > 64 || box[5] - box[2] > 64) throw new IllegalArgumentException("area: 64 blocks a side at the most");
                    Skills.Apply field = new Skills.Apply(0, 0, 0, with == null || "hand".equals(with) ? null : new Spec(with), -1, q.has("times") ? Math.max(1, num(q, "times", 1).intValue()) : 4096);
                    field.on = ap.on;
                    field.sneak = sneak;
                    field.area = box;
                    return skill(q, field, 12000);
                }
                return skill(q, ap, 2400);
            }
            int[] at = ints(q, "at", 3);
            int side = q.has("side") ? num(q, "side", -1).intValue() : -1;
            // With something named to use, or 'go': gone to first, and the thing brought to hand.
            if (q.has("with") || flag(q, "go") || q.has("times")) {
                String with = q.has("with") ? str(q, "with") : null;
                Skills.Apply one = new Skills.Apply(at[0], at[1], at[2], with == null || "hand".equals(with) ? null : new Spec(with), side, Math.max(1, Math.min(64, num(q, "times", 1).intValue())));
                one.sneak = sneak;
                one.toward = toward;
                return skill(q, one, 1200);
            }
            // A right click on a block from where the agent stands: over at once.
            return now(() -> {
                Agent a = living(q);
                EntityPlayerMP p = a.player;
                MovingObjectPosition hit = toward < 0 ? a.aim(at[0], at[1], at[2], side) : a.aim(at[0], at[1], at[2], side, toward);
                ItemStack held = p.inventory.getCurrentItem();
                int before = p.openContainer.windowId;
                // (Down for the click and up again at once, unless the body crouches as it is.)
                boolean down = sneak && !p.isSneaking();
                List<String> told = new ArrayList<>();
                if (down) Packets.entityAction(a.handler, Packets.SNEAK);
                try {
                    a.conn.click(told, () -> Packets.place(a.handler, at[0], at[1], at[2], hit.sideHit, held, (float) (hit.hitVec.xCoord - at[0]), (float) (hit.hitVec.yCoord - at[1]), (float) (hit.hitVec.zCoord - at[2])));
                } finally {
                    if (down) Packets.entityAction(a.handler, Packets.UNSNEAK);
                }
                Packets.swing(a.handler);
                p = a.handler.playerEntity;
                Map<String, Object> m = Agent.yes();
                m.put("side", hit.sideHit);
                if (toward >= 0) m.put("toward", toward);
                m.put("opened", p.openContainer != p.inventoryContainer && p.openContainer.windowId != before);
                m.put("window", a.window());
                m.put("sleeping", p.isPlayerSleeping());
                if (!told.isEmpty()) m.put("told", told);
                return m;
            });
        });

        // ---- orders over at once
        route("/look", q -> now(() -> {
            Agent a = living(q);
            if (q.has("at")) {
                double[] at = doubles(q, "at", 3);
                a.look(at[0], at[1], at[2]);
            } else {
                a.player.rotationYaw = num(q, "yaw", a.player.rotationYaw).floatValue();
                a.player.rotationPitch = Math.max(-90F, Math.min(90F, num(q, "pitch", a.player.rotationPitch).floatValue()));
                a.player.rotationYawHead = a.player.rotationYaw;
            }
            return Agent.yes();
        }));
        route("/select", q -> now(() -> {
            Agent a = living(q);
            int slot = num(q, "slot", 0).intValue();
            if (slot < 0 || slot > 8) throw new IllegalArgumentException("the hotbar is slots 0 to 8");
            Packets.held(a.handler, slot);
            Map<String, Object> m = Agent.yes();
            m.put("held", Agent.stack(a.player.inventory.getCurrentItem()));
            return m;
        }));
        route("/click", q -> now(() -> {
            Agent a = living(q);
            int slot = num(q, "slot", -999).intValue();
            if (slot != -999 && (slot < 0 || slot >= a.player.openContainer.inventorySlots.size())) throw new IllegalArgumentException("the window has slots 0 to " + (a.player.openContainer.inventorySlots.size() - 1) + " (-999: outside it)");
            if (slot != -999 && Drawers.shows((net.minecraft.inventory.Slot) a.player.openContainer.inventorySlots.get(slot))) throw new IllegalArgumentException(Drawers.SHOWS);
            Packets.click(a.handler, slot, num(q, "button", 0).intValue(), num(q, "mode", 0).intValue(), a.nextAction());
            Map<String, Object> m = Agent.yes();
            m.put("cursor", Agent.stack(a.player.inventory.getItemStack()));
            m.put("window", a.window());
            return m;
        }));
        route("/choose", q -> now(() -> Stencil.choose(living(q), str(q, "what"))));
        route("/close", q -> now(() -> {
            Agent a = living(q);
            if (a.player.openContainer != a.player.inventoryContainer) Packets.closeWindow(a.handler);
            return Agent.yes();
        }));
        route("/attack", q -> now(() -> hitEntity(q, true)));
        route("/interact", q -> now(() -> hitEntity(q, false)));
        route("/drop", q -> now(() -> {
            Agent a = living(q);
            Packets.dig(a.handler, flag(q, "stack") ? Packets.DROP_STACK : Packets.DROP_ONE, 0, 0, 0, 0);
            return Agent.yes();
        }));
        route("/wake", q -> now(() -> {
            Agent a = living(q);
            if (a.player.isPlayerSleeping()) Packets.entityAction(a.handler, Packets.LEAVE_BED);
            return Agent.yes();
        }));
        route("/chat", q -> now(() -> {
            Agent a = agent(q);
            String text = str(q, "text");
            if (text == null || text.trim().isEmpty() || text.length() > 400) throw new IllegalArgumentException("text: 1 to 400 characters (a line of chat holds 100: longer is said as several lines)");
            int before;
            synchronized (a.conn.heard) {
                before = a.conn.heardCount;
            }
            // (A line of chat holds 100 characters: what is longer is said as several, broken between words.)
            String rest = text.trim();
            while (!rest.isEmpty()) {
                int cut = rest.length() <= 100 ? rest.length() : rest.lastIndexOf(' ', 100);
                if (cut <= 0) cut = Math.min(100, rest.length());
                Packets.chat(a.handler, rest.substring(0, cut));
                rest = rest.substring(cut).trim();
                // (A command is one line.)
                if (text.startsWith("/")) break;
            }
            Map<String, Object> m = Agent.yes();
            synchronized (a.conn.heard) {
                List<String> all = new ArrayList<>(a.conn.heard);
                int fresh = Math.min(all.size(), a.conn.heardCount - before);
                m.put("heard", all.subList(all.size() - fresh, all.size()));
            }
            return m;
        }));
        route("/respawn", q -> now(() -> {
            Agent a = agent(q);
            if (a.player.getHealth() > 0F) throw new IllegalStateException("not dead");
            Packets.respawn(a.handler);
            a.player = a.handler.playerEntity;
            return a.state();
        }));
        server.createContext("/mcp", ex -> {
            try {
                if (allowed(ex)) Mcp.serve(ex, this);
            } catch (Throwable e) {
                AgentLog.error("control /mcp", e);
                send(ex, 500, GSON.toJson(Agent.no(String.valueOf(e))));
            }
        });
        server.start();
    }

    /** Run an order by its name, as a POST to its path would. */
    Object call(String name, JsonObject q) throws Exception {
        Route r = routes.get(name);
        if (r == null) throw new IllegalArgumentException("no such order: " + name);
        Time.ordered(name, looks(name, q));
        return r.run(q);
    }

    /** Whether an order that may do something only looks, asked so. */
    private static boolean looks(String name, JsonObject q) {
        return "store".equals(name) && !q.has("look") || "party".equals(name) && !q.has("accept") || "base".equals(name) && !q.has("claim") && !q.has("unclaim")
            || "lab_test".equals(name) && !q.has("expect") && !q.has("steps");
    }

    boolean has(String name) {
        return routes.containsKey(name);
    }

    void stop() {
        server.stop(0);
    }

    // ------------------------------------------------------------------------------------------------ plumbing

    private static Map<String, Object> hitEntity(JsonObject q, boolean attack) {
        Agent a = living(q);
        Entity e = a.aimEntity(num(q, "entity", -1).intValue());
        Packets.swing(a.handler);
        Packets.useEntity(a.handler, e.getEntityId(), attack);
        Map<String, Object> m = Agent.yes();
        m.put("gone", e.isDead);
        if (e instanceof net.minecraft.entity.EntityLivingBase) m.put("health", Agent.r(((net.minecraft.entity.EntityLivingBase) e).getHealth()));
        m.put("window", a.window());
        return m;
    }

    private static Agent agent(JsonObject q) {
        return Agents.INSTANCE.get(str(q, "name"));
    }

    private static Agent living(JsonObject q) {
        Agent a = agent(q);
        if (!a.alive()) throw new IllegalStateException("dead (respawn first)");
        return a;
    }

    /** On the server thread, at the end of a tick, and answered then. */
    private static <T> T now(Callable<T> job) throws Exception {
        // (Asked from the server's thread, by a queue making its next order ready: done where it stands.)
        if (BUILDING.get() != null) return job.call();
        return Agents.call(job, 30);
    }

    /** As `now`, for what looks things up in the recipes: these are read in first, a little each tick. */
    private static <T> T looked(Callable<T> job) throws Exception {
        if (BUILDING.get() == null) Lookup.await();
        return now(job);
    }

    /** Set while an order is made ready for a queue and not run: the task it would start is left here. */
    private static final ThreadLocal<Task[]> BUILDING = new ThreadLocal<>();

    /** An order made ready: the task it would start, or its answer if it is over at once. */
    private Object build(String name, JsonObject args) throws Exception {
        Route r = routes.get(name);
        if (r == null || "queue wait next spawn despawn stop agents".contains(name)) throw new IllegalArgumentException("not an order for a queue: " + name);
        Task[] box = new Task[1];
        BUILDING.set(box);
        try {
            Object out = r.run(args);
            return box[0] != null ? box[0] : out;
        } finally {
            BUILDING.remove();
        }
    }

    /** How long a skill may take, in ticks: an hour at the most. */
    private static int span(JsonObject q, int otherwise) {
        int t = num(q, "ticks", otherwise).intValue();
        if (t < 1 || t > 72000) throw new IllegalArgumentException("ticks must be 1 to 72000");
        return t;
    }

    /** Start a skill and wait till it is over. */
    private static Object skill(JsonObject q, Task task, int otherwise) throws Exception {
        // ("built": the player asked for what somebody built to be broken; what the order names may be, and no more.)
        if (task instanceof Skill && flag(q, "built")) ((Skill) task).built = true;
        if (BUILDING.get() != null) {
            BUILDING.get()[0] = task;
            return null;
        }
        now(() -> living(q).start(task));
        return await(q, task, span(q, otherwise) + 600);
    }

    /** Start a task and wait till it is over: as long as the task may take, and a little. */
    private static Object order(JsonObject q, Task task) throws Exception {
        if (BUILDING.get() != null) {
            BUILDING.get()[0] = task;
            return null;
        }
        now(() -> living(q).start(task));
        return await(q, task, ticks(q, "ticks", task instanceof Navigate ? 2400 : 1200));
    }

    /**
     * Wait for a task to be over. With "wait" (seconds) asked for and the task not over by then, the answer says it
     * is still running and the task goes on: for a planner that would rather look in on a long walk than hang on it.
     */
    private static Object await(JsonObject q, Task task, int ticks) throws Exception {
        Time.begun();
        Number wait = num(q, "wait", null);
        if (wait != null && wait.doubleValue() < 30 + ticks / 4) {
            try {
                return task.done.get((long) (Math.max(0D, wait.doubleValue()) * 1000D), TimeUnit.MILLISECONDS);
            } catch (TimeoutException e) {
                return now(() -> {
                    Agent a = agent(q);
                    if (task.done.isDone()) return task.done.getNow(null);
                    Map<String, Object> m = Agent.yes();
                    m.put("running", task.what);
                    if (task.doing() != null) m.put("doing", task.doing());
                    m.put("ticks", task.age);
                    m.put("pos", new double[] { Agent.r(a.player.posX), Agent.r(a.player.posY), Agent.r(a.player.posZ) });
                    m.put("note", "not over yet: 'wait' to go on waiting for it, 'stop' to end it");
                    return m;
                });
            }
        }
        long held = Time.held();
        try {
            try {
                // (A lagging server's ticks are long: wait five times what the ticks should take, and half a minute.)
                return task.done.get(30 + ticks / 4, TimeUnit.SECONDS);
            } catch (TimeoutException e) {
                // (And as long again as time was held meanwhile.)
                return task.done.get(Time.held() - held, TimeUnit.NANOSECONDS);
            }
        } catch (TimeoutException e) {
            now(() -> {
                Agent a = agent(q);
                if (a.task == task) a.fail("gave up waiting");
                return null;
            });
            return task.done.getNow(Agent.no("gave up waiting"));
        }
    }

    private void route(String path, Route route) {
        routes.put(path.substring(1), route);
        server.createContext(path, ex -> {
            if (!allowed(ex)) return;
            Object out;
            int code = 200;
            try {
                JsonObject q = request(ex);
                Time.ordered(path.substring(1), looks(path.substring(1), q));
                out = route.run(q);
            } catch (IllegalArgumentException | IllegalStateException e) {
                out = Agent.no(e.getMessage());
            } catch (Throwable e) {
                AgentLog.error("control " + path, e);
                out = Agent.no(String.valueOf(e));
                code = 500;
            }
            send(ex, code, GSON.toJson(out));
        });
    }

    static String json(Object o) {
        return GSON.toJson(o);
    }

    /** Answer with JSON; with null, with nothing (a 202 says a notification was taken). */
    static void send(HttpExchange ex, int code, String json) throws IOException {
        if (json == null) {
            ex.sendResponseHeaders(code, -1);
            ex.close();
            return;
        }
        byte[] body = json.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders()
            .set("Content-Type", "application/json; charset=utf-8");
        ex.sendResponseHeaders(code, body.length);
        try (OutputStream os = ex.getResponseBody()) {
            os.write(body);
        }
    }

    /**
     * Who may ask. A page in a browser must not reach the agents by way of the user's own machine, so a request that
     * names an origin other than this machine is turned away; and with a token set in the config, every request
     * carries it.
     */
    private boolean allowed(HttpExchange ex) throws IOException {
        String origin = ex.getRequestHeaders()
            .getFirst("Origin");
        if (origin != null && !origin.matches("https?://(localhost|127\\.0\\.0\\.1|\\[::1\\])(:[0-9]+)?")) {
            send(ex, 403, GSON.toJson(Agent.no("requests from " + origin + " are not taken")));
            return false;
        }
        if (token.isEmpty()) return true;
        String auth = ex.getRequestHeaders()
            .getFirst("Authorization");
        byte[] want = ("Bearer " + token).getBytes(StandardCharsets.UTF_8);
        if (auth != null && MessageDigest.isEqual(want, auth.trim()
            .getBytes(StandardCharsets.UTF_8))) return true;
        send(ex, 401, GSON.toJson(Agent.no("the token set in the server's config/gtnhagents.cfg goes in the header: Authorization: Bearer <token>")));
        return false;
    }

    /** A request's body as text (a megabyte at most). */
    static String body(HttpExchange ex) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        try (InputStream in = ex.getRequestBody()) {
            byte[] chunk = new byte[4096];
            int n;
            while ((n = in.read(chunk)) > 0) {
                buf.write(chunk, 0, n);
                if (buf.size() > 1 << 20) throw new IllegalArgumentException("the request is too large");
            }
        }
        return new String(buf.toByteArray(), StandardCharsets.UTF_8).trim();
    }

    /** What was asked: a POST's JSON body, a GET's query (values as strings). */
    private static JsonObject request(HttpExchange ex) throws IOException {
        JsonObject q = new JsonObject();
        String query = ex.getRequestURI()
            .getRawQuery();
        if (query != null) for (String pair : query.split("&")) {
            int eq = pair.indexOf('=');
            if (eq <= 0) continue;
            String k = URLDecoder.decode(pair.substring(0, eq), "UTF-8"), v = URLDecoder.decode(pair.substring(eq + 1), "UTF-8");
            // at=1,2,3 for a GET's coordinates
            if (v.matches("-?[0-9.]+(,-?[0-9.]+)+")) {
                com.google.gson.JsonArray arr = new com.google.gson.JsonArray();
                for (String n : v.split(",")) arr.add(new com.google.gson.JsonPrimitive(Double.parseDouble(n)));
                q.add(k, arr);
            } else q.addProperty(k, v);
        }
        String body = body(ex);
        if (!body.isEmpty()) {
            JsonElement el;
            try {
                el = new JsonParser().parse(body);
            } catch (RuntimeException e) {
                throw new IllegalArgumentException("the body is not JSON: " + e.getMessage());
            }
            if (!el.isJsonObject()) throw new IllegalArgumentException("the body must be a JSON object");
            for (Map.Entry<String, JsonElement> e : el.getAsJsonObject()
                .entrySet()) q.add(e.getKey(), e.getValue());
        }
        return q;
    }

    /**
     * The things to take or put, as an order lists them: each a slot's number, a kind in words, or
     * {"what", "count", "slot"} with any of the three.
     */
    private static List<Tend.Move> moves(JsonObject q, String key, boolean taking) {
        List<Tend.Move> out = new ArrayList<>();
        if (!q.has(key)) return out;
        JsonElement el = q.get(key);
        com.google.gson.JsonArray arr;
        if (el.isJsonArray()) arr = el.getAsJsonArray();
        else {
            arr = new com.google.gson.JsonArray();
            arr.add(el);
        }
        for (JsonElement e : arr) {
            if (e.isJsonObject()) {
                JsonObject o = e.getAsJsonObject();
                Spec what = o.has("what") ? new Spec(o.get("what").getAsString()) : null;
                int slot = o.has("slot") ? o.get("slot").getAsInt() : -1;
                if (what == null && (!taking || slot < 0)) throw new IllegalArgumentException("'" + key + "': each needs a 'what'" + (taking ? " or a 'slot'" : ""));
                out.add(new Tend.Move(what, o.has("count") ? Math.max(1, o.get("count").getAsInt()) : Tend.ALL, slot));
            } else if (e.getAsJsonPrimitive().isNumber()) {
                if (!taking) throw new IllegalArgumentException("'put': each needs a 'what'");
                out.add(new Tend.Move(null, Tend.ALL, e.getAsInt()));
            } else {
                String w = e.getAsString();
                out.add(new Tend.Move("all".equals(w) && taking ? null : new Spec(w), Tend.ALL, -1));
            }
        }
        return out;
    }

    private static String str(JsonObject q, String key) {
        return q.has(key) && q.get(key)
            .isJsonPrimitive()
                ? q.get(key)
                    .getAsString()
                : null;
    }

    private static Number num(JsonObject q, String key, Number otherwise) {
        if (!q.has(key) || q.get(key)
            .isJsonNull()) return otherwise;
        try {
            return q.get(key)
                .getAsDouble();
        } catch (RuntimeException e) {
            throw new IllegalArgumentException(key + " must be a number");
        }
    }

    private static Integer whole(JsonObject q, String key) {
        Number n = num(q, key, null);
        return n == null ? null : n.intValue();
    }

    private static boolean flag(JsonObject q, String key) {
        if (!q.has(key) || !q.get(key)
            .isJsonPrimitive()) return false;
        String v = q.get(key)
            .getAsString();
        return v.equals("true") || v.equals("1");
    }

    private static int ticks(JsonObject q, String key, int otherwise) {
        int t = num(q, key, otherwise).intValue();
        if (t < 0 || t > 12000) throw new IllegalArgumentException(key + " must be 0 to 12000 ticks");
        return t;
    }

    private static double[] doubles(JsonObject q, String key, int n) {
        if (!q.has(key) || !q.get(key)
            .isJsonArray()
            || q.getAsJsonArray(key)
                .size() != n) throw new IllegalArgumentException(key + " must be " + n + " numbers");
        double[] out = new double[n];
        try {
            for (int i = 0; i < n; i++) out[i] = q.getAsJsonArray(key)
                .get(i)
                .getAsDouble();
        } catch (RuntimeException e) {
            throw new IllegalArgumentException(key + " must be " + n + " numbers");
        }
        return out;
    }

    private static int[] ints(JsonObject q, String key, int n) {
        double[] d = doubles(q, key, n);
        int[] out = new int[n];
        for (int i = 0; i < n; i++) out[i] = (int) Math.floor(d[i]);
        return out;
    }

}
