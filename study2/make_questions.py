"""Writes questions.json: 32 questions (1 warmup + 3 counted rounds, 8 agents) at each of 3 lengths.
Every question in a set starts with a different word. Run from blood-20261226. Lengths are counted with the 3B file's own tokenizer data."""
import ast, functools, json, random, re, struct
SRC = "tools/gguf_tokenizer.py"  # only these two functions are loaded
tree = ast.parse(open(SRC).read())
ns = dict(struct=struct, re=re, functools=functools)
exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("fields", "encoder")], []), SRC, "exec"), ns)
encode = ns["encoder"](ns["fields"]("dl/3b.gguf"))
FIRST = "Autumn Bakers Candles Divers Engines Farmers Glaciers Hikers Islands Jugglers Kites Lanterns Mountains Nurses Orchards Painters Quarries Rivers Sailors Tailors Umbrellas Valleys Weavers Yachts Zebras Acrobats Beekeepers Carpenters Dancers Elephants Fishermen Gardeners".split()
WHO = ["a tired mechanic", "two sisters", "an old teacher", "a young pilot", "three cousins", "a quiet guard", "a retired cook", "a new doctor"]
WHERE = ["a flooded town", "a hill village", "a night market", "a closed harbor", "a dry plain", "a snowy pass", "a busy station", "a small island"]
SHORT = [" It is cold.", " It is late.", " Nobody speaks.", " The road is wet.", " A dog barks.", " The wind is strong.", " One lamp is lit.", " The shops are shut."]
# Background details that can all be true of one place. Each question uses a different subset, in this order, with no repeats.
LONG = """The place has one main road and two narrow lanes.|Most of the houses are built from grey stone.|The oldest building has a blue door that sticks in wet weather.|A bell rings twice each morning.|The baker opens first and closes last.|Water comes from a pump behind the school.|The bridge was mended last spring, but it still creaks.|People leave their boots outside when they visit.|A painted sign near the road has lost three letters.|The post arrives on Mondays if the weather is good.|There is a bench where the older people sit after lunch.|Children use an empty shed as a meeting place.|The clock in the square runs nine minutes slow.|Everyone knows who owns the only truck.|The doctor lives above the shop and sleeps badly.|A stray cat follows anyone who carries fish.|The river can be heard at night but not during the day.|Lamps are lit early because the hills block the sun.|A locked box sits under the counter in the shop.|Nobody agrees on who should have the key.|The last stranger who came here stayed for eleven years.|Bread is sometimes paid for with eggs or firewood.|The radio works only near the kitchen window.|A map on the wall shows a path that no longer exists.|The teacher keeps a list of every storm.|Two families have not spoken since the winter.|The roof of the hall leaks above the third row of chairs.|Someone has been leaving flowers by the gate.|The new fence was put up in a single afternoon.|A letter with no name on it has been waiting for a week.|The well was covered after a goat fell in.|Supper is eaten late when the boats are out.|The tallest tree was struck by lightning and is still alive.|A box of old photographs was found beneath the stairs.|The night guard hums the same tune on every round.|There is talk of a meeting, but no date has been set.""".split("|")
def make(i, target):
    r = random.Random(20261229 * 1000 + i)
    head = f"{FIRST[i]} appear in the first line of this story about {r.choice(WHO)} in {r.choice(WHERE)}."
    tail = " Write a very long story with at least ten short paragraphs. Use plain words, describe the place first, then the people, then what goes wrong. Do not add a title."
    pool = SHORT if target < 100 else [" " + s for s in LONG]
    order, used = r.sample(range(len(pool)), len(pool)), []
    text = lambda: head + "".join(pool[k] for k in sorted(used)) + tail
    while len(encode(text())) < target - (0 if target < 100 else 8):
        used.append(order.pop())
    return text()
out, expected, BAND = {}, {"shared.txt": {}, "short.txt": {}}, {70: (70, 76), 240: (232, 246), 400: (392, 407)}
for t in (70, 240, 400):
    qs = [make(i, t) for i in range(32)]
    n = [len(encode(q)) for q in qs]
    assert len({q.split()[0] for q in qs}) == 32 and len(set(qs)) == 32
    assert BAND[t][0] <= min(n) and max(n) <= BAND[t][1], (t, min(n), max(n))
    for x, k in zip(qs, n):  # chat template and shared text add a fixed number of tokens
        expected["shared.txt"][x], expected["short.txt"][x] = 3106 + k, 139 + k
    print("target", t, "tokens", min(n), "to", max(n))
    out[str(t)] = {"warm": qs[:8], "run": [qs[8:16], qs[16:24], qs[24:32]]}
json.dump(out, open("followup/questions.json", "w"), indent=1)
json.dump(expected, open("followup/expected.json", "w"), indent=1)
print(out["70"]["run"][0][0]); print(out["240"]["run"][0][0])
