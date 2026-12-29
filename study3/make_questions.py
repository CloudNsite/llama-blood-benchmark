"""Writes candidates.json for study 3. Run from blood-20261226. Uses the wording of followup/make_questions.py with new seeds.
Candidates are in a fixed order. After screening, the first ones that pass are used, so later ones are the replacements."""
import ast, functools, json, random, re, struct, sys
from jinja2.ext import loopcontrols
from jinja2.sandbox import ImmutableSandboxedEnvironment
def load(src, names, ns):
    exec(compile(ast.Module([n for n in ast.parse(open(src).read()).body if getattr(n, "name", None) in names or isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in names], []), src, "exec"), ns)
    return ns
T = load("tools/gguf_tokenizer.py", ("fields", "encoder"), dict(struct=struct, re=re, functools=functools))
OLD = load("followup/make_questions.py", ("SHORT", "LONG", "WHO", "WHERE"), {})
gg = {m: T["fields"]("dl/%s.gguf" % m) for m in ("3b", "8b")}
enc = {m: T["encoder"](g) for m, g in gg.items()}
WHO = OLD["WHO"] + ["a nervous baker", "two brothers", "a patient farmer", "a lost traveler", "four neighbors", "a proud tailor", "a stubborn clerk", "a kind widow"]
WHERE = OLD["WHERE"] + ["a windy cliff", "a crowded inn", "a quiet valley", "a burned forest", "a frozen lake", "a mining town", "a border post", "a river camp"]
WORDS = """Autumn Bakers Candles Divers Engines Farmers Glaciers Hikers Islands Jugglers Kites Lanterns Mountains Nurses Orchards Painters Quarries Rivers Sailors Tailors Umbrellas Valleys Weavers Yachts Zebras Acrobats Beekeepers Carpenters Dancers Elephants Fishermen Gardeners
Apples Bridges Castles Dolphins Eagles Forests Giants Harbors Jackets Kettles Lizards Meadows Needles Oysters Rabbits Signals Tunnels Vessels Whistles Anchors Baskets Canyons Drummers Hammers Insects Jewels Knights Ladders Magnets Oranges Parrots Rockets Violets Wagons Badgers Deserts Falcons Grapes Helmets Kittens Lemons Mirrors Olives Pencils Ribbons
Flowers Horses Birds Trees Stones Letters Books Clocks Windows Doors Boats Trains Shadows Storms Clouds Winds Fires Songs Stars Dogs Cats Wolves Bears Foxes Teachers Doctors Soldiers Farm Hunters Pilots Singers Writers Students Children Strangers Neighbors Travelers Merchants Drivers Workers Builders Miners Guards Judges Maps Keys Bells Drums Coins Boxes Bottles Blankets Shoes Hats Gloves Mud Snow Rain Dust Smoke Salt Bread Butter Honey Tea Coffee Potatoes Tomatoes Onions Carrots Beans Mice Owls Geese Ducks Chickens Goats Sheep Cows Pigs Turtles Frogs Snakes Spiders Ants Bees Fish Whales Sharks Crabs Ghosts Kings Queens Princes Pirates Wizards Dragons Monkeys Lions Tigers Leaves Roots Seeds Fields Hills Caves Roads Paths Towers Walls Gates Fences Roofs Chairs Tables Lamps Mirrors Paintings Photographs Radios Phones Cameras Tractors Trucks Bicycles Balloons Puppets Marbles Ropes Nets Buckets Barrels Axes Saws Nails""".split()
WORDS.remove("Farm")
first, uniq = set(), []
for w in WORDS:  # one word per first token
    k = enc["3b"](w)[0]
    if k not in first:
        first.add(k); uniq.append(w)
print("words with different first tokens:", len(uniq))
def bank(tag, target, n):
    r = random.Random(f"study3|{tag}")
    pairs = r.sample([(a, b) for a in WHO for b in WHERE], n)  # each person and place pair once per bank
    words, out = r.sample(uniq, n), []
    for w, (a, b) in zip(words, pairs):
        head, tail = f"{w} appear in the first line of this story about {a} in {b}.", " Write a very long story with at least ten short paragraphs. Use plain words, describe the place first, then the people, then what goes wrong. Do not add a title."
        pool = OLD["SHORT"] if target < 100 else [" " + s for s in OLD["LONG"]]
        order, used = r.sample(range(len(pool)), len(pool)), []
        text = lambda: head + "".join(pool[k] for k in sorted(used)) + tail
        while len(enc["3b"](text())) < target - (0 if target < 100 else 8):
            used.append(order.pop())
        out.append(text())
    return out
B = {"q70": bank("q70", 70, 120), "q240": bank("q240", 240, 40), "pilot70": bank("pilot70", 70, 96), "pilot240": bank("pilot240", 240, 32)}
every, system = sum(B.values(), []), open("record/shared_3072.txt", encoding="utf-8").read()
assert len(set(every)) == len(every) and not set(every) & {q for f in ("followup/questions.json",) for v in json.load(open(f)).values() for q in v["warm"] + sum(v["run"], [])}
tokens = {}
for m in gg:  # rendered with each model's own template
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=[loopcontrols]).from_string(gg[m]["tokenizer.chat_template"])
    ids = {q: enc[m](env.render(messages=[dict(role="system", content=system), dict(role="user", content=q)], date_string="26 Jul 2024", bos_token="<|begin_of_text|>", eos_token="<|eot_id|>", enable_thinking=False, add_generation_prompt=True), True) for q in every}
    for name, qs in B.items():
        z = list(zip(*(ids[q] for q in qs)))
        shared = next(i for i, x in enumerate(z) if len(set(x)) > 1)
        private = [len(ids[q]) - shared for q in qs]
        assert len({ids[q][shared] for q in qs}) == len(qs), "two questions share their first private token"
        assert shared == 3101 and 1 <= min(private) and max(private) <= 256
        print(m, name, len(qs), "shared", shared, "private", min(private), "to", max(private))
    for q in every:
        assert tokens.setdefault(q, len(ids[q])) == len(ids[q])
def limits():
    """8 agents x 6 turns. Each agent has every limit twice, every turn is 3/3/2, and after turns 2 to 5 at most 4 agents have the same total."""
    r = random.Random("study3|limits")
    while True:
        rows = []
        for _ in range(8):
            for _ in range(200):
                x = r.sample([32, 32, 128, 128, 512, 512], 6)
                if all([y[k] for y in rows].count(x[k]) < 3 for k in range(6)):
                    rows.append(x); break
            else: break
        if len(rows) == 8 and all(max(c.count(v) for v in c) <= 4 for k in range(2, 6) for c in [[sum(y[:k]) for y in rows]]):
            return rows
json.dump({**B, "limits": limits(), "tokens": tokens}, open("study3/candidates.json", "w"), indent=1)
print(B["q70"][0]); print(B["q240"][0])
