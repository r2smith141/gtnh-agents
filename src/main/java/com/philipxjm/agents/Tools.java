package com.philipxjm.agents;

import java.util.LinkedHashMap;
import java.util.Map;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

/** The orders as a planner is told of them: a name, what it does in words, and what it takes. */
final class Tools {

    private Tools() {}

    static final String INSTRUCTIONS = "Agents are player-like bodies in a Minecraft 1.7.10 GregTech New Horizons world, on the server, with no account. "
        + "Each is bound by what binds a player in survival: a reach of about 4.5 blocks and a line of sight, the time a block takes to break with "
        + "what is in hand, hunger, falls, monsters, and an inventory of 36 slots. You plan; the tools do. "
        + "Positions are [x, y, z] with y up; an agent's pos is its feet, and the block it stands on is one below. 20 ticks are a second. "
        + "Begin with 'agents' (who is in the world) or 'spawn', read 'state' often (health, food, inventory, the open window), travel with 'goto' "
        + "(to a point, or with 'block' to where that block can be touched), then 'dig', 'use', 'click'. "
        + "An agent does one thing at a time. An order that takes time (goto, walk, dig, hold, use of an item) answers when it is over, or after "
        + "'wait' seconds (45 unless given) with \"running\": then 'wait' to go on waiting for it, or 'stop' to end it. "
        + "An answer with ok false says why in words; what it says is true of the world (out of reach, no line of sight, no way), so change the plan rather than repeat the order. "
        + "What players have built is theirs ('base' shows it: a house, its chests and machines, a field): the agents walk in by the doors and use what stands there, "
        + "but no order digs through it, gathers out of it or leaves a pillar in it, unless it says \"built\": true because the player asked for exactly that.";

    static final class Tool {

        final String name, description;
        final JsonObject schema = new JsonObject();

        Tool(String name, String description, String... params) {
            this.name = name;
            this.description = description;
            JsonObject props = new JsonObject();
            JsonArray required = new JsonArray();
            for (String p : params) {
                String[] part = p.split(":", 3);
                String type = part[1];
                if (type.endsWith("!")) {
                    type = type.substring(0, type.length() - 1);
                    required.add(new com.google.gson.JsonPrimitive(part[0]));
                }
                JsonObject prop = new JsonObject();
                switch (type) {
                    case "xyz":
                        array(prop, "integer", 3, 3);
                        break;
                    case "point":
                        array(prop, "number", 2, 3);
                        break;
                    case "pos":
                        array(prop, "number", 3, 3);
                        break;
                    case "xz":
                        array(prop, "number", 2, 2);
                        break;
                    default:
                        prop.addProperty("type", type);
                }
                prop.addProperty("description", part[2]);
                props.add(part[0], prop);
            }
            schema.addProperty("type", "object");
            schema.add("properties", props);
            if (required.size() > 0) schema.add("required", required);
        }

        private static void array(JsonObject prop, String of, int min, int max) {
            JsonObject items = new JsonObject();
            items.addProperty("type", of);
            prop.addProperty("type", "array");
            prop.add("items", items);
            prop.addProperty("minItems", min);
            prop.addProperty("maxItems", max);
        }

        JsonObject json() {
            JsonObject t = new JsonObject();
            t.addProperty("name", name);
            t.addProperty("description", description);
            t.add("inputSchema", schema);
            return t;
        }
    }

    static final Map<String, Tool> ALL = new LinkedHashMap<>();

    private static final String NAME = "name:string!:the agent's name", WAIT = "wait:number:seconds to wait for it to be over before answering that it is still running (45 unless given; no more than 50 "
        + "unless you were told this connection waits longer)";

    private static final String BUILT = "built:boolean:only when the player asked for just this: it may break what is part of somebody's building (a base, a field, a claim), "
        + "which is otherwise left standing";

    static void tool(String name, String description, String... params) {
        ALL.put(name, new Tool(name, description, params));
    }

    static {
        tool("agents", "The agents in the world, each with its state.");
        tool("spawn", "Bring an agent into the world: where it left off if it has been before, else at the world's spawn. Answers with its state.",
            "name:string!:a player's name for it, 3 to 16 letters, digits or _ (not a real player's)", "dimension:integer:the dimension to join in (0 the overworld), for a first join",
            "at:pos:[x, y, z] to join at, for a first join");
        tool("despawn", "Take an agent out of the world (its inventory and place are kept for the next spawn).", NAME);
        tool("state", "An agent's place (pos: its feet), dimension, health and food (20 is full), what is in hand, its inventory, the window open before it (a chest, a "
            + "machine: its slots), the time of day, what it has heard in chat, and what last hurt it if anything did in the last minute ('hurt': the cause by "
            + "the game's name for it, as lava, inFire, fall, inWall, starve, or a mod's own).", NAME);
        tool("block", "The block at a place, as it was last seen (\"seen\": false where nobody has looked): its id, meta, hardness, whether it is air, and the class of a tile entity there.", NAME, "at:xyz!:[x, y, z]",
            "machine:boolean:also what a machine there shows of itself: the plain numbers it keeps (progress, heat, whether it is at work), the liquids in its "
                + "tanks, and of a GregTech machine whether it is whole (mMachine) and running (only of one in the agent's sight as it stands)");
        tool("ground", "The lie of the land about a place, as one sees it looking over it: a map of the height of the ground in each column (trees and plants "
            + "looked past), with water (~), lava (!), quicksand (%), chests and machines (^) and the ground of what somebody has built (#) marked. For choosing where to build, and "
            + "where is level and nobody's. Only ground that has been seen (? elsewhere). Under a roof (the Nether) it is the floor of the cavern at a height: the agent's own, or 'y'.", NAME,
            "at:array:[x, z] of the middle, if not where the agent stands", "radius:integer:so many blocks each way (16 unless given, 40 at most)",
            "y:integer:under a roof: the height whose floor is meant (where the agent stands unless given)");
        tool("entities", "The entities round an agent (dropped items, animals, monsters, players): each with an id for 'attack' and 'interact', and its place; \"seen\": false for "
            + "what is only heard, a little way off, with something between (glass and high grass count, so it may still see the agent), and then without its health; \"monster\": true for what the game counts as one.", NAME,
            "range:number:blocks, 64 at most (16 unless given)");
        tool("inbox", "What players have asked of the agents in the game's chat: a line beginning with an agent's name (\"Ada, get some iron\") or with \"agents\" "
            + "(to: \"*\", for whichever agents suit). Each ask says who asked, of whom, the words, where the asker stood, and what block they were looking at "
            + "as they said it (\"looking\": what \"this chest\", \"that tree\", \"here\" mean). Waits up to 'wait' seconds for one. Answer the asker through the "
            + "agent's own 'chat'.", "after:integer:the \"seq\" of the last answer here (unless given: only what is asked from now on)",
            "wait:number:seconds to wait for an ask (30 unless given)");
        tool("pin", "Mark a place on the players' map for somebody to come and look at, with who marked it and why; the players are told in chat. The same "
            + "label pinned again within 8 blocks moves the pin it was. It tells nothing of what stands there.", NAME, "label:string!:a few words for the map (40 characters at most)",
            "at:xyz:[x, y, z], if not where the agent stands", "dimension:integer:if not the agent's own", "note:string:what there is to see, or what is wanted (300 characters at most)",
            "color:string:red, orange (unless given), yellow, green, blue, purple or white");
        tool("unpin", "Take a pin off the players' map.", "id:string!:the pin's id, from 'pin' or 'pins'");
        tool("pins", "The places pinned on the players' map (a player may take one off when done with it).");
        tool("job", "Put a job on the swarm's board, which the players see in the game too, or with 'id' change one that is there (what is not given stays as it "
            + "was). The board only records: it starts nothing and holds nobody to it.", "id:string:the job to change (a new one unless given)", "goal:string:what it is to bring about (a new job must have it)",
            "done:string:what counts as done", "items:string:the items kept for it, in words", "area:array:[x0, y0, z0, x1, y1, z1]: the box kept for it", "at:xyz:[x, y, z]: where it is",
            "dimension:integer:the dimension of 'at' and 'area' (0 the overworld)", "who:string:whose it is (an open job given to somebody is 'taken')", "status:string:open, taken, blocked, done or dropped",
            "note:string:how it stands, or what blocks it",
            "routine:string:the script that does it (scripts/routines)", "args:object:what that script takes",
            "team:string:who put it up, and hears of it when it is stuck", "data:object:whatever its maker keeps with it (2000 characters at most): stored and told back as it is",
            "expect:string:with 'id': change it only if its status is this now, so that two who go for one open job cannot both get it");
        tool("jobs", "The jobs on the swarm's board (those over: the last 50).", "status:string:only those: open, taken, blocked, done or dropped");
        tool("players", "Who is in the world: the players and the agents, each with its place, and for a player the block they are looking at now (\"looking\": "
            + "what they mean by \"this\" and \"there\"); and the roster (the agents that belong to this world, in it or not).");
        tool("base", "What somebody has built about a place: each building in use (found by its doors, chests, machines and made blocks; nobody need declare it) with "
            + "its box, whether the agent is inside it, its chests (and what the agents remember each to hold), furnaces, crafting tables and machines by "
            + "name, beds, doors, and its fields (tilled earth, what grows, how much is ripe). Use it on arriving where a player lives, and before choosing "
            + "where to dig, build or farm: all inside a box is the player's. With 'claim' a box is added by word to what is kept (a garden, a wall of plain "
            + "earth); 'unclaim' gives one up. \"homes\" are the agents' own: a dozen blocks or more that they put down with a chest, a table or a furnace among them, "
            + "with the ground under them. No order breaks those without \"built\": true, which there needs no player's word: give it to alter the home, not to gather.", NAME, "near:pos:[x, y, z] to look about, if not where the agent stands", "player:string:or: about where this player stands",
            "radius:integer:how far to look, 96 at most (48 unless given)", "claim:array:[x0, y0, z0, x1, y1, z1]: keep this box as somebody's, at a player's word",
            "as:string:the claim's name (\"Phil's orchard\")", "by:string:the player who asked for the claim", "unclaim:string:the name of a claim to give up");
        tool("follow", "Keep by a player: the agent comes after them wherever they walk and stands by when they stand, till it is stopped ('stop') or the time is "
            + "up. For \"follow me\", \"come with me\". Long: it answers \"running\" after 'wait'; give the next order after a 'stop'.", NAME,
            "player:string!:whom to follow", "range:number:how near to keep, in blocks (3 unless given)",
            "ticks:integer:for how long (12000 unless given, 72000 at most)", WAIT);
        tool("items", "Find things by what they are called: every kind a recipe or the ore dictionary knows whose name (or id) has all the words given. Answers with "
            + "each one's kind (\"mod:name@meta\", as every other tool takes it) and label. Use it before guessing an id.", "like:string:words of the name (\"bronze plate\")",
            "what:string:instead: every kind these words stand for, as for 'find' (\"ore:logWood\")", "limit:integer:how many to list (20 unless given)");
        tool("quests", "The pack's quest book (the game's own guide to what to do next), for a player: with nothing more, each quest line's count and the "
            + "quests open now with what each wants; with 'like', the quests whose name or text has the words; with 'id', one quest in full (its text explains "
            + "the how and why of the pack). Read only.", NAME, "player:string:whose book (a player in the world); the agent's own unless given",
            "like:string:words to look for in the quests' names and texts", "id:string:a quest's id (as listed) for its full text",
            "limit:integer:how many quests to list (10 unless given)");
        tool("tick", "Tick the box of an open quest in the quest book (a quest that wants only \"(checkbox)\": something to read or to know). Counts for the whole party.", NAME,
            "id:string!:the quest's id (as 'quests' lists it)");
        tool("handin", "Hand in to an open quest what it takes (\"(handed in)\" in what it wants): taken out of what the agent carries, and gone. Part of it may be handed in now and "
            + "the rest later, by any member of the party. Also has the book look again at what is carried, for a quest that wants things only shown.", NAME, "id:string!:the quest's id (as 'quests' lists it)");
        tool("claim", "Claim the reward of a done quest. Only the one agent the config names may; every other is refused. With no id: the quests whose rewards wait for it, and what each gives.", NAME,
            "id:string:the quest's id", "choice:integer:where the reward is \"one of\" several: the number of the one wanted");
        tool("party", "The agent's party in the quest book, whose members share the quests they get done: who is in it, and which parties have invited the agent. "
            + "With 'accept' an invitation is accepted. That wipes the quests the agent did alone; the party's quests count as done for it, their rewards as claimed. "
            + "Seldom needed: where the config names a player, the agents are taken into that player's party by themselves.", NAME,
            "accept:integer:the id of a party that has invited the agent");
        tool("give", "Hand carried things to a player (or to another agent): the agent goes to them and throws the things at their feet.", NAME,
            "to:string!:the player's name", "what:string:the kind (as for 'find')", "count:integer:so many (all carried unless given)",
            "take:array:or several at once: [{\"what\": kind, \"count\": n}, ...]", "ticks:integer:give up after this many ticks (2400 unless given)", WAIT);
        tool("explore", "Look for blocks of a kind farther off than 'find' sees (which knows only what has been seen): the agent walks outward "
            + "from where it stands in a widening square, 128 blocks at a time, looking over the ground at each place, and stops where it first finds some. "
            + "Answers like 'find' (the nearest of them), with where the agent now stands. For a tree, a biome's plant, a lake, a vein near the surface. Long: "
            + "look in on it with 'wait'.", NAME, "what:string!:the kind of block, as for 'find'", "far:integer:how far from the start to go, in blocks (512 unless given)",
            "heading:string:keep to one way instead of going round: north, south, east, west, northeast…",
            "exposed:boolean:only what has a side open to air or water", "y:array:[lowest, highest] height to look between",
            "ticks:integer:give up after this many ticks (12000 unless given, 72000 at most)", WAIT);
        tool("goto", "Travel: a way is found and walked, round walls, up by jumps and ladders, down by drops that do not hurt, through water and wooden doors, never "
            + "through lava or fire, and never into a portal (that is 'through'). To a point ('to') a way is broken where none goes: out of a hole into the open first, and through what stands before a place that is "
            + "near (\"walk\": true for never breaking anything; and never through what somebody has built: a house is entered by its door, which is shut "
            + "again behind). Give 'to' (a point: [x, y, z], or [x, z] for any height) or 'block' (to come to where that "
            + "block can be touched: before 'dig' or 'use' on it). When there is no way the answer says the nearest place a body gets to.", NAME,
            "to:point:[x, y, z] of where the feet should be, or [x, z]", "block:xyz:[x, y, z] of a block to come within reach and sight of",
            "player:string:instead: a player's (or agent's) name, to come to where they stand",
            "range:number:how near to 'to' is near enough, in blocks (0.75 unless given)", "maxFall:number:the highest drop taken, in blocks (3 unless given: more hurts)",
            "sprint:boolean:run (faster, hungrier; with 'walk')", "walk:boolean:on foot only: nothing broken or built on the way",
            "ticks:integer:give up after this many ticks (2400 unless given)", WAIT);
        tool("walk", "Walk in a straight line to a point with no way found, jumping at what is in the way: for a step or two where 'goto' is too much. It stops before lava, quicksand and the like it has seen. Use 'goto' to travel.",
            NAME, "to:xz!:[x, z]", "range:number:how near is near enough (0.3 unless given)", "sprint:boolean:run", "ticks:integer:give up after this many ticks (600 unless given)", WAIT);
        tool("hold", "Hold movement keys for some ticks, then let go (all let go: a wait). The agent moves the way it faces: 'look' first.", NAME,
            "forward:number:1 forward, -1 back", "strafe:number:1 left, -1 right", "jump:boolean:", "sneak:boolean:", "sprint:boolean:", "ticks:integer:for how long (20 unless given)", WAIT);
        tool("dig", "Break a block within reach and sight, at the speed of what is in hand (select the right tool first; some blocks need one to break at all or to "
            + "drop anything). The drop falls where the block was: walk over it to pick it up.", NAME, "at:xyz!:[x, y, z]",
            "ticks:integer:refuse a dig that would take longer than this (1200 unless given)", BUILT, WAIT);
        tool("find", "Where the blocks of a kind are round an agent, the nearest first, of what the agents have seen (nothing buried, nothing behind a wall "
            + "nobody has looked behind: to find more, go and look; what one has seen all know). A kind is written \"minecraft:log\" (any sort of it), \"minecraft:log@1\" (one sort), \"ore:logWood\" (the ore dictionary's name; * for any run "
            + "of letters, as ore:ore*), \"~copper ore\" (what is called so, in part), or several with | between. A hit marked \"built\" is part of what "
            + "somebody built: theirs, not there for the taking.", NAME, "what:string!:the kind",
            "radius:integer:blocks, 96 at most (32 unless given)", "limit:integer:how many to list (16 unless given)", "exposed:boolean:only what has a side open to air or water",
            "apart:integer:places instead of blocks: none listed that is nearer than so many blocks to one listed before it, nor any that is built",
            "y:array:[lowest, highest] height to look between");
        tool("equip", "Bring a carried item to hand (from anywhere in the inventory), by its kind as for 'find'.", NAME, "what:string!:the kind");
        tool("break", "Break one block and pick up what it drops: the agent goes to it (on foot, and where there is no way by breaking through what is in the way, or "
            + "building up under itself with dirt or cobblestone), takes the weakest tool carried that does it (the good pick is spared, unless the other is nearly worn out or far slower), breaks it. Refused if nothing carried would get its drops, unless "
            + "'anyhow'. A block that is part of what somebody built is refused, unless 'built'.", NAME, "at:xyz!:[x, y, z]", "anyhow:boolean:break it though it will drop nothing",
            "ticks:integer:give up after this many ticks (2400 unless given)", BUILT, WAIT);
        tool("collect", "Pick up the items lying round the agent, those it has seen: each is walked to.", NAME, "range:number:blocks (8 unless given)", "what:string:only this kind",
            "ticks:integer:give up after this many ticks (1200 unless given)", WAIT);
        tool("place", "Put a carried block into a cell: the agent goes to where it can, and clicks a face of a neighbour of the cell (crouching, so nothing is opened). "
            + "Where no face of it is in sight from the ground (the top course of a wall) it builds itself a scaffold of the dirt or cobblestone it carries, and "
            + "takes that down again when the block is put.",
            NAME, "at:xyz!:[x, y, z] of the cell the block is to be in", "what:string!:the kind of block, as for 'find'",
            "side:integer:the neighbour's face to click (as for 'use'); the first in sight unless given",
            "from:xyz:[x, y, z] of a cell to stand in for it: what turns to face the one who puts it down (a GregTech machine, a furnace) then faces that way",
            "stay:boolean:only from where the agent stands: no step, nothing dug, no scaffold; afloat in still water it treads water for it. With 'from': refused unless it stands in that cell", WAIT);
        tool("cast", "Cast one block of obsidian in a cell (obsidian cannot be mined early in this pack; it is made where it is wanted): the agent stands in the "
            + "cell beside it at its height, pours a bucket of lava into the cell (against the block under it or beside it), pours a bucket of water at its own "
            + "feet, which turns the lava to obsidian at once, and takes the water up again. Carried: a bucket of lava (it comes back empty; a clay one is used "
            + "up) and one bucket of water (it comes back full). Not in the Nether, where water boils off. The cell must be empty, with a block under it or beside "
            + "it, and a cell beside it at its height must have a block under it to stand on ('place' one first where there is none).",
            NAME, "at:xyz!:[x, y, z] of the cell the obsidian is to be in", "from:xyz:[x, y, z] of the cell to stand in, beside it at its height (the nearest that can be stood in unless given)", WAIT);
        tool("portal", "Build a Nether portal and light it: a frame four wide and five high, its corners left out, of ten blocks of obsidian each cast in its "
            + "place (see 'cast'), on level ground. 'at' is the frame's corner cell on the ground (the first cell over the ground; the frame runs three more cells "
            + "from it along 'axis' and four up), and the ground must be level and clear for six blocks along (one beyond each end) and six up, with standing room "
            + "along one side of it. Carried: 10 buckets of lava (fewer if part of the frame stands: what is obsidian already is kept, so an order cut short can be "
            + "given again), 1 bucket of water, 8 blocks of dirt or cobblestone (two stay under the frame's sides, the rest come back) and, to light it, flint "
            + "and steel. Answers with the frame's box and 'portal', a cell inside it. Takes a couple of minutes.",
            NAME, "at:xyz!:[x, y, z] of the frame's corner cell on the ground", "axis:string:\"x\" (the frame runs east from 'at'; unless given) or \"z\" (south)",
            "light:boolean:false to build the frame and not light it", WAIT);
        tool("through", "Go through a Nether portal to the other world: the agent goes to it, walks in, stands in it till the world changes (four seconds), and "
            + "steps out of it on the far side. Answers with the dimension it is now in (-1 the Nether, 0 the overworld), where it stands, and the portal it "
            + "came out of ('portal': give that as 'at' to come back the same way). No other order walks into a portal: 'goto' and the rest keep out of them. "
            + "In the Nether a block is an eighth of the overworld's: the game joins a portal to the nearest one on the other side, and makes one there if none is near.",
            NAME, "at:xyz:[x, y, z] of a block of the portal (the nearest within 'radius' unless given)", "radius:integer:how far to look for a portal (32 unless given, 96 at most)",
            "to:xyz:[x, y, z] of the cell on the far side to step out to, and to no other (the nearest clear of the portal unless given), 3 blocks from it at the most; where lava is beside that cell, no ground is under it or no way goes there, it stays in the portal and says so",
            "stay:boolean:stand still in the portal on the far side; it does nothing to one who has not left it",
            "ticks:integer:give up after this many ticks (2400 unless given)", WAIT);
        tool("gather", "Get a number of something out of the world: again and again the nearest block of the kind is found, gone to (through what is in the way, if "
            + "need be), broken with the weakest tool carried that does it (the good pick is spared, unless the other is nearly worn out or far slower), and its drops picked up, till there is enough or no more to be had. Counted in blocks broken, or with "
            + "'want' in how many more of an item are carried than at the start (the dust an ore drops, the flint of gravel). Answers with what was gained; ok false "
            + "says what ended it short. Blocks that are part of what somebody built (the logs of a house, the crops of a field, a yard's trees) are passed "
            + "over and counted in \"leftBuilt\", unless 'built'. Long: look in on it with 'wait' and 'state' (\"doing\").", NAME, "what:string!:the kind of block, as for 'find'",
            "count:integer!:how many", "want:string:the kind of item to count", "radius:integer:how far to look, 96 at most (32 unless given)",
            "exposed:boolean:only blocks with a side open to air or water (nothing dug for blind)", "y:array:[lowest, highest] height to look between",
            "hanging:boolean:only logs left hanging in the air, the tops of trees cut from below (a few dirt carried help to get up to them)",
            "near:pos:[x, y, z] of a place to gather about instead of where the agent stands: it goes there first (a vein known of, far off)",
            "spare:integer:the uses a wearing tool is left with: the getting ends there, with the tool whole enough to break a way home (10 unless given; 0 to wear it out)",
            "ticks:integer:give up after this many ticks (12000 unless given, 72000 at most)", BUILT + " (a harvest of the player's own field, at their word)", WAIT);
        tool("eat", "Eat of what is carried till fed: the most filling thing first, while there is hunger. ok false if nothing to eat is carried. (An agent's hunger is "
            + "\"food\" in 'state', 20 full; this pack starves the slow way: weak and slow at 3, dead at 0.)", NAME, "what:string:only this kind of food",
            "upTo:integer:stop at this much food (20 unless given)", WAIT);
        tool("mend", "Mend the Tinkers tools carried at a Tool Station standing near: each worn one laid in it with one piece of what its head is made of, the mended "
            + "tool taken out, again while it is worn and the piece does it good. Answers with the uses left in each tool mended. (A Tinkers tool is not thrown "
            + "away when it breaks: mended, it keeps what it has learned.)", NAME, "what:string:only these tools (every worn tool carried unless given)",
            "with:string:the piece to mend with (minecraft:flint unless given: what the head is made of)", "near:pos:[x, y, z] to look for the station about",
            "radius:integer:how far to look for the station (16 unless given)", "below:integer:only tools with fewer uses than this left in them", WAIT);
        tool("fetch", "Fetch things out of the chests standing about (a store): the agent goes to the chests remembered to hold the kind (what any agent saw when it "
            + "had one open), then to those no one has opened yet, and takes by hand till it has the number. Drawers count as chests. Answers with what was got; an error says what the "
            + "chests are short of.", NAME, "what:string:the kind (as for 'find')", "count:integer:so many (all there is unless given)",
            "take:array:or several at once: [{\"what\": kind, \"count\": n}, ...]", "near:pos:[x, y, z] of the store, if not where the agent stands",
            "radius:integer:chests within so many blocks of the place (16 unless given)", "in:string:what counts as a chest (chests of every sort unless given)", WAIT);
        tool("stow", "Put what is carried away into the chests standing about: like to like where a chest is remembered to hold the kind, then where there is room; all full, and a chest carried, that is put down beside them and filled. "
            + "With no 'what' (or \"all\") everything that stacks goes, and tools, buckets and books are kept. A drawer known to be for a kind gets it before any chest; "
            + "an empty drawer is begun, and is for that kind from then on, only when 'in' names the drawers and 'what' the kind.", NAME,
            "what:string:the kind to put away (as for 'find'), or an array of kinds", "except:string:a kind to keep back",
            "near:pos:[x, y, z] of the store, if not where the agent stands", "radius:integer:chests within so many blocks of the place (16 unless given)",
            "in:string:what counts as a chest (chests of every sort unless given)", WAIT);
        tool("store", "What the agents remember of the chests about a place: what each held when one of them last had it open, the sum of it, the free slots, and "
            + "how many chests no one has opened yet. Nothing is looked into for this, unless 'look' is given: then the agent first goes round the chests not "
            + "opened yet and looks into each (what is remembered is kept with the world). Drawers count as chests: 'drawers' tells of each its kind, how many, "
            + "and the room left, which is not among the free slots.", NAME, "near:pos:[x, y, z] of the store, if not where the agent stands",
            "radius:integer:chests within so many blocks (16 unless given)", "look:string:\"new\" to look into the chests no one has opened yet, \"all\" to look into every one again", WAIT);
        tool("queue", "Orders one after another as one task, with no planner between: {\"orders\": [{\"order\": \"goto\", \"to\": [..]}, {\"order\": "
            + "\"gather\", ..}, {\"order\": \"tend\", ..}]}, each what the order of that name takes. It ends at the first that fails, unless that one says "
            + "\"anyway\": true; 'repeat' runs the list again and again. Answers with what each order answered (the last 40).", NAME,
            "orders:array!:the orders, each {\"order\": name, ...}", "repeat:integer:run the list so many times (1 unless given)",
            "ticks:integer:give up after this many ticks (72000 unless given)", WAIT);
        tool("next", "Wait for any agent's task to end: answers with the tasks that ended after the one numbered 'after' (each with its agent's name and answer), "
            + "who is idle and what the busy are at. For a planner with several agents at long tasks: give each its order with a short 'wait', then ask here.",
            "after:integer:the \"seq\" of the last answer here (unless given: only what ends from now on)", "wait:number:seconds to wait for one (60 unless given)");
        tool("time", "How fast the game's time runs, and how many ticks have gone by (\"tick\"). A long wait (a smelt, a machine, crops) can be run through "
            + "faster: 'rate' with 'ticks'. It takes the game as many ticks as ever, only less of yours, and it ends of itself when the ticks are over, any "
            + "agent's task ends, one is hurt, a player asks something or a person joins. All agents share one time: while others' planners think, the ticks run by for them too. "
            + "'hold' stops time while you think: what only looks is answered, and the first order that does something lets time go on. "
            + "With nothing given it only tells. Refused unless the server's config has time.enabled, and while a person is in the world.",
            "rate:integer:so many times the usual 20 ticks a second (1: back to the usual); the server runs what it can of it",
            "ticks:integer:with 'rate': for so many ticks at the most (200 for an item in a furnace)",
            "idle:boolean:with 'rate': also while some agent has nothing to do",
            "auto:integer:from now on, so many times the usual pace whenever every agent is at a task (1: off)",
            "hold:number:hold time for so many seconds, " + Time.LONGEST_HOLD + " at the most (0: let it go on)");
        tool("recipes", "What the server's recipe book says makes a thing: the crafting recipes (each cell of the grid and what it takes; \"table\" when it needs a "
            + "crafting table's 3x3), what a furnace makes it of, and what GregTech's machines make it of (\"machines\": the machine, what goes in, ticks, and "
            + "eut, its power: the least first). With 'of' instead of 'what': what a thing is good for (the recipes that take it). The pack's own recipes, as "
            + "they stand: look here before assuming a vanilla one.", "what:string:the kind of item made, as for 'find' (\"~sticky resin\" for what is called so)",
            "of:string:instead: the kind of item used", "machine:string:only this machine's recipes (part of its name: macerator, compressor, alloysmelter)",
            "limit:integer:how many of each to list (8 unless given)");
        tool("craft", "Make a number of a thing by the crafting grid from what the agent carries: the way is worked out from the server's recipes, through the things "
            + "between (logs to planks to sticks to the pickaxe), and laid out by hand in the agent's own grid or at a crafting table (one near, one carried and put "
            + "down, or one made first; one put down is taken up again). Tools a recipe uses (a hammer, a mortar) must be carried. ok false says what is missing.",
            NAME, "what:string!:the kind of item, as for 'find'", "count:integer:how many (1 unless given)",
            "using:string:something the recipe must take, to choose between two ways (planks by the saw)", WAIT);
        tool("tend", "One visit to a block with a window (a chest, a furnace, a machine, a table of parts): the agent goes to it, opens it, takes things out, puts "
            + "carried things in, and says what it then holds (\"holds\": its own slots by number). 'take' and 'put' are lists; each entry a kind in words (as for "
            + "'find'; put: all carried of it, wherever the window sends it; take: all of it there), a slot's number (take: all in that slot), \"all\" (take: "
            + "everything), or {\"what\", \"count\", \"slot\"} to say how many and into or out of which slot. With neither, just a look inside. A furnace's "
            + "slots: 0 what is smelted, 1 fuel, 2 what is made.", NAME, "at:xyz!:[x, y, z] of the block", "take:array:what to take out",
            "put:array:what to put in", "then:array:what to take out after the putting in (as 'take'): what a table of parts makes of what was put",
            "keep:boolean:leave the window open after (for 'click')", WAIT);
        tool("smelt", "Smelt what is carried in the furnaces standing near: shared out between those free for it, each given the fuel its share takes (10 s an "
            + "item), and what any furnace has done taken out on the way. With 'stay' the agent waits by them and brings the lot out; without, they are left "
            + "burning (\"burning\"), and a later 'smelt' with no 'what' fetches what all the furnaces near have made.", NAME,
            "what:string:the kind of item to smelt, as for 'find' (none: only fetch what is done)", "count:integer:how many (all carried unless given)",
            "fuel:string:the kind of item to burn (unless given minecraft:coal, which is charcoal too, or with none carried logs; \"ore:logWood\", \"any:fuel\")", "stay:boolean:wait for it and bring it out",
            "near:pos:[x, y, z] of the furnaces, if they are not where the agent stands (with none within 'radius', the nearest within 64 blocks is gone to)",
            "radius:integer:how far to look for furnaces (16 unless given)", "ticks:integer:give up waiting after this many ticks (14400 unless given)", WAIT);
        tool("use", "A right click. With 'at': on a block within reach and sight (place the block in hand against it, open a chest or a machine, press a button, lie in a "
            + "bed); the answer says whether a window opened and what is in it, and in \"told\" what the game said to the click in chat (a machine's setting changed by a tool; "
            + "a tool that should have changed one and is told nothing was mostly used on the wrong side). Without 'at': use the item in hand (eat, drink), till the use ends.", NAME,
            "at:xyz:[x, y, z] of the block clicked", "side:integer:the face clicked: 0 bottom, 1 top, 2 north (-z), 3 south (+z), 4 west (-x), 5 east (+x); a block placed goes "
                + "on that side (unless given, the first face in sight)",
            "with:string:with 'at': the kind of carried thing to use on the block (as for 'find'; \"hand\" for a hand that holds nothing); the agent first goes "
                + "to where it can touch the block. On water or lava the thing itself is used, looking at the block (a bucket filled); a full bucket is "
                + "emptied against the face clicked (lava or water put into the cell on that side of the block)",
            "toward:integer:with 'at' and a GregTech wrench, wire cutter or the like: the side of the block (0-5) the tool is to act on: a pipe or cable is joined or "
                + "parted there, a machine's output turned there. The place clicked is chosen so (the middle of a face is that face, its edges the sides they are at, its "
                + "corners the side behind), from where the agent can see it",
            "sneak:boolean:with 'at' or 'on': click it crouching (a chest or a machine is not opened but built against; a GregTech screwdriver, wrench or "
                + "soldering iron does its other work)",
            "go:boolean:with 'at': go to the block first, and use what is in hand", "times:integer:with 'with' or 'go': click so many times",
            "on:string:instead of 'at': a kind of block (as for 'find'); the nearest of them are gone to and each used once, 'times' of them (buckets filled: "
                + "{\"on\": \"minecraft:water\", \"with\": \"minecraft:bucket\", \"times\": 4}; of a liquid only sources open above are taken, never the "
                + "water of somebody's field or basin unless 'built', and what could not be used is told in \"failed\")",
            "radius:integer:with 'on': how far to look (32 unless given)",
            "area:array:with 'on': [x0, y0, z0, x1, y1, z1], a box: every block of the kind in it is used once, the top of each clicked (a field tilled: "
                + "{\"on\": \"minecraft:dirt|minecraft:grass\", \"area\": [..], \"with\": a hoe}; sown: {\"on\": \"minecraft:farmland\", \"area\": [..], \"with\": seed})",
            "release:integer:without 'at': let go after this many ticks (a bow)", BUILT, WAIT);
        tool("look", "Turn the head: at a point, or to a yaw (0 south +z, 90 west -x, 180 north, -90 east) and pitch (90 down, -90 up).", NAME, "at:pos:[x, y, z]",
            "yaw:number:", "pitch:number:");
        tool("select", "Choose the hotbar slot in hand (0 to 8; inventory slots 0 to 8 are the hotbar).", NAME, "slot:integer!:0 to 8");
        tool("click", "Click a slot of the open window (or of the agent's own inventory window when none is open), as a player's mouse does: the stack goes onto the "
            + "cursor, or the cursor's into the slot. 'state' and 'use' list the window's slots. Mode 0: a click (button 0 left: all, 1 right: half or one); mode 1: a "
            + "shift-click (moves the stack across); mode 2: swap with hotbar slot 'button'; mode 4: drop from the slot (button 0 one, 1 all). Slot -999 is outside the "
            + "window (drops the cursor).", NAME, "slot:integer!:", "button:integer:0 unless given", "mode:integer:0 unless given");
        tool("choose", "Press a button of an open Stencil Table (Tinkers' Construct): the pattern a blank one laid in slot 0 is cut to, which then lies in slot 1 to be "
            + "taken ('tend' the table with \"put\" and \"keep\", choose, 'click' slot 1 with mode 1). Without 'what' it lists what the table offers.", NAME,
            "what:string:the pattern, as for 'find' (\"TConstruct:woodPattern@2\")");
        tool("close", "Close the open window.", NAME);
        tool("attack", "Hit an entity within reach and sight (a left click) with what is in hand. Hits land about twice a second at most.", NAME,
            "entity:integer!:its id, from 'entities'");
        tool("interact", "Right click an entity within reach and sight (trade, shear, feed, mount).", NAME, "entity:integer!:its id, from 'entities'");
        tool("drop", "Drop from the stack in hand: one item, or the stack.", NAME, "stack:boolean:the whole stack");
        tool("wake", "Leave a bed.", NAME);
        tool("chat", "Say something in chat, or run a command the agent is allowed (/…); answers with what it heard back.", NAME, "text:string!:what to say (a line of chat holds 100 characters; up to 400 are said as several lines)");
        tool("respawn", "Come back after dying (at the bed, or the world's spawn).", NAME);
        tool("stop", "End what the agent is at, unfinished.", NAME);
        tool("wait", "Go on waiting for what the agent is at: answers with that order's answer when it is over (or, with nothing begun, that the agent is idle).", NAME, WAIT);
        LabOrders.tools();
    }
}
