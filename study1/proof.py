"""Untimed setup checks. Run from ~/blood-test. Uses the separate logging build in proof/src, never the measured binary.
1. Every Blood request, in every condition, starts from the shared prompt. 2. llama.cpp's rendered prompt equals Blood's template."""
import http.client, json, os, re, time
import bench as B, client as C

Q = json.load(open("questions.json"))
SYSTEM = open("shared.txt", encoding="utf-8").read()
OUT = "proof/out-%d" % time.time()
os.makedirs(OUT)


def post(port, path, body):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    c.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
    r = c.getresponse()
    d = r.read()
    assert r.status == 200, (path, r.status, d[:300])
    return json.loads(d)


def blood_text(ask):
    """Blood's Llama 3 prompt, written out by hand from src/chat.blood."""
    h = lambda role: "<|start_header_id|>%s<|end_header_id|>\n\n" % role
    return ("<|begin_of_text|>" + h("system") + "Cutting Knowledge Date: December 2023\nToday Date: 26 Jul 2024\n\n" + SYSTEM.strip()
            + "<|eot_id|>" + h("user") + ask.strip() + "<|eot_id|>" + h("assistant"))


counts, bad = {}, []
for m, c in B.COND:
    cmd, env = B.command("blood", m, B.SLOTS[c])
    cmd[0] = "proof/src/llama-blood-server"
    log = "%s/%s-%s.log" % (OUT, m, c)
    srv = C.Server(cmd, log, env)
    n = B.SLOTS[c]
    try:
        for asks, gap in ((Q["warm"][:n], 0.0), (Q["smoke"][:n], 0.25 if c == "D" else 0.0)):
            for a, r in zip(asks, C.raw_round(srv.port, SYSTEM, asks, gap=gap)):
                p = C.parse(r)
                if p["problems"]:
                    bad.append((m, c, a, p["problems"]))
                counts[(m, a)] = p["prompt_tokens"]
            srv.check()
    finally:
        try:
            srv.close()
        finally:
            srv.check()
    t = open(log, errors="replace").read()
    reads = re.findall(r"proof: shared prompt read, tokens (\d+) to (\d+) of (\d+)", t)
    reqs = re.findall(r"proof: request (\S+) row (\S+) uses (\d+) shared tokens, prompt (\d+)", t)
    shared = {int(x[2]) for x in reads}
    used = sorted({int(x[2]) for x in reqs})
    chained = bool(reads) and reads[0][0] == "0" and all(a[1] == b[0] for a, b in zip(reads, reads[1:])) and reads[-1][1] == reads[-1][2]
    ok = chained and len(shared) == 1 and used == sorted(shared) and len(reqs) == 2 * n and len({x[0] for x in reqs}) == 2 * n
    print(m, c, "requests", len(reqs), "of", 2 * n, "shared length", shared, "tokens reused", used, "prompt lengths", sorted({int(x[3]) for x in reqs}), "read once" if chained else "READ MORE THAN ONCE OR IN PARTS", "PASS" if ok else "FAIL", flush=True)
    if not ok:
        bad.append((m, c, "reuse"))

for m in ("3b", "8b"):
    cmd, env = B.command("llama", m, 1)
    srv = C.Server(cmd, "%s/%s-prompt.log" % (OUT, m), env)
    same = total = 0
    try:
        for a in sorted({x for k, x in counts if k == m} | {q for r in Q["run"] for q in r}):
            got = post(srv.port, "/apply-template", {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": a}],
                       "chat_template_kwargs": {"date_string": C.DATE, "enable_thinking": False}})["prompt"]
            want = blood_text(a)
            ids = [post(srv.port, "/tokenize", {"content": x, "add_special": False, "parse_special": True})["tokens"]
                   for x in (want, got if got.startswith("<|begin_of_text|>") else "<|begin_of_text|>" + got)]
            n = counts.get((m, a))
            total += 1
            if ids[0] == ids[1] and n in (None, len(ids[0])):
                same += 1
            else:
                bad.append((m, a, "prompt", len(ids[0]), len(ids[1]), n))
        srv.check()
    finally:
        try:
            srv.close()
        finally:
            srv.check()
    print(m, "prompts with identical token IDs", same, "of", total, "; checked against Blood's reported count for", sum(k == m for k, _ in counts), flush=True)
print("RESULT", "PASS" if not bad else "FAIL", bad[:5])
