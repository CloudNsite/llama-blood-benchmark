"""Repeat checks for reading replies. usage: python3 looping.py REPLIES.txt [reader.json]
Writes the verdict to stdout as JSON: every reply that meets rule A, B or C, plus the reader's own rejections
from reader.json {"12": "reason"} if that file is given."""
import hashlib, json, re, sys

EXACT, WINDOW, NEAR, PARA, RESTATED = 26, 40, 0.70, 40, 0.70


def words(x):
    return re.findall(r"[a-z0-9']+", x.lower())


def exact(x):
    """Longest run of words that occurs twice without overlap."""
    w = words(x); n = len(w); best = 0; prev = [0] * (n + 1)
    for i in range(1, n + 1):
        cur = [0] * (n + 1)
        for j in range(i + 1, n + 1):
            if w[i - 1] == w[j - 1]:
                cur[j] = min(prev[j - 1] + 1, j - i)
                best = max(best, cur[j])
        prev = cur
    return best


def near(x, W=WINDOW):
    """Maximum LCS length divided by W, over disjoint windows of W words."""
    w = words(x)
    if len(w) < 2 * W:
        return 0.0

    # Give each occurrence number of each word its own bit. For two windows
    # the intersection size counts shared words with multiplicity, ignoring
    # order. This is an upper bound on the number in order.
    bits = {}
    bags = []
    for start in range(len(w) - W + 1):
        bag, counts = 0, {}
        for word in w[start:start + W]:
            counts[word] = counts.get(word, 0) + 1
            bag |= bits.setdefault((word, counts[word]), 1 << len(bits))
        bags.append(bag)

    popcount = getattr(int, "bit_count", lambda i: bin(i).count("1"))  # Python 3.9 too
    best = 0
    for i in range(len(w) - 2 * W + 1):
        masks = {}
        for pos, word in enumerate(w[i:i + W]):
            masks[word] = masks.get(word, 0) | (1 << pos)
        for j in range(i + W, len(bags)):
            if popcount(bags[i] & bags[j]) <= best:
                continue
            # Bit-parallel LCS. A set bit marks each position where the
            # length of the common subsequence increases in the DP row.
            row = 0
            for word in w[j:j + W]:
                union = row | masks.get(word, 0)
                row = union & ~(union - ((row << 1) | 1))
            best = max(best, popcount(row))
            if best == W:
                return 1.0
    return best / W


def lcs(a, b):
    row = [0] * (len(b) + 1)
    for x in a:
        new = [0]
        for j, y in enumerate(b):
            new.append(row[j] + 1 if x == y else max(row[j + 1], new[j]))
        row = new
    return row[-1]


def sentences(p):
    """Sentences of three or more words."""
    s = [words(z) for z in re.split(r"(?<=[.!?])[\"\u201d']?\s+", p)]
    return [z for z in s if len(z) >= 3]


def restated(x):
    """For each complete paragraph of 40 or more words after the first: how much of each sentence is found, in order,
    in its closest sentence from an earlier paragraph, averaged over the paragraph. Returns the largest average.
    The last paragraph is skipped because the limit may have cut it."""
    ps = [p for p in x.split("\n\n") if p.strip()]
    best, seen = 0.0, []
    for k, p in enumerate(ps[:-1]):
        s = sentences(p)
        if seen and s and len(words(p)) >= PARA:
            best = max(best, sum(max(lcs(a, b) / len(a) for b in seen) for a in s) / len(s))
        seen += s
    return best


def scores(x):
    """A and B ignore a terminal word with no visible delimiter after it.
    The next token may extend that word. C uses the original paragraphs."""
    closed = re.sub(r"[a-z0-9']+\Z", "", x.rstrip().lower())
    return exact(closed), near(closed), restated(x)


def load(t):
    p = re.split(r"(?m)^\[(\d+)\] (?:cut at|ended by itself)[^\n]*\n", t)
    return {int(p[i]): p[i + 1].split("\n##### QUESTION:")[0].strip() for i in range(1, len(p), 2)}


if __name__ == "__main__":
    t = open(sys.argv[1], encoding="utf-8").read()
    void = {}
    for n, x in load(t).items():
        e, r, c = scores(x)
        if e >= EXACT:
            void[str(n)] = "loops: repeats a passage of %d words word for word" % e
        elif r >= NEAR - 1e-9:
            void[str(n)] = "loops: repeats a 40-word passage with %.1f%% of the words the same" % (100 * r)
        elif c >= RESTATED - 1e-9:
            void[str(n)] = "loops: a paragraph restates earlier sentences, %.1f%% of the words on average" % (100 * c)
    if len(sys.argv) > 2:
        for n, why in json.load(open(sys.argv[2])).items():
            void.setdefault(n, why)
    print(json.dumps({"replies": hashlib.sha256(t.encode()).hexdigest(), "void": dict(sorted(void.items(), key=lambda z: int(z[0])))}, indent=1))
