# Is Blood really faster for local AI? Plan v5

## Phase 1 question
On one M4 Pro Mac, does llama.blood serve more tokens per second than llama.cpp, for 1 user and for 8 and 16 agents sharing a long prompt?
This compares two engines on one machine and one model family. It cannot show that the Blood language causes any difference, and the write-up says so.

## Setup
- M4 Pro, 48 GB, macOS 27.2, AC power, Low Power Mode off, sleep prevented during runs. Starts only after another job's queue ends. Game closed, no other test running. A web browser stays open because the owner asked for that; it is disclosed, left idle, and the alternating order exposes drift.
- llama.blood commit b725c79 built from source with its pinned Blood 0.0.22. llama.cpp b13707 official macOS arm64 build. One new folder; installer read before it is run; nothing existing overwritten; servers on 127.0.0.1 only.
- Same GGUF files for both, checksums recorded: Llama 3.2 3B Q4_K_M and Llama 3.1 8B Q4_K_M.
- Flags, N = slots. llama.blood: --agents N --ctx 4096 --tail 512 --no-think. llama-server: -ngl 99 -np N -c 4096*N --jinja, plus the pilot winner.
- Both servers get a clean, logged environment with no inherited LLAMA_* variables. Startup logs must confirm slots, context, GPU use and KV cache precision. Match KV cache precision (-ctk/-ctv on llama-server). If it cannot be matched, disclose the gap and make no "faster" claim.

## Conditions
Greedy, 128 new tokens, the full shared system prompt of about 3,072 tokens, a different question per agent and round.
- A: 1 user, 1 slot. B: 8 agents together, 8 slots. C: 16 agents together, 16 slots. All on both models.
- D: 8 agents starting 250 ms apart from idle, 8 slots, 8B only. It targets a limit llama.blood documents, and 250 ms is our choice; both facts are stated. D is never averaged with A to C.

## llama.cpp pilot
Read the startup log first to see which of flash attention, continuous batching and unified KV are already on, and drop duplicates. Candidates: default; -fa on -cb; -fa on -cb -kvu; -fa on -cb with LLAMA_KV_ROWS_DISABLE=1; that last one with -kvu. Confirm the variable has an effect in b13707. Separate questions. Each candidate gets a fresh server, one warmup and 3 counted rounds, in random order; highest median round rate wins, ties go to the default. The fastest per model for A, B and C is frozen before measured runs; D reuses B's. Only llama.cpp is tuned, which favours it; this is disclosed.

## Measured runs
- 6 blocks per model and condition. Each block runs both engines once on a fresh server. Three blocks start with each engine, in an order randomized once with a saved seed. 15 s rest between servers.
- Per server: one uncounted warmup round with all agents starting together and 128 tokens (also for D), then 3 counted rounds. The smoke run must show, from cached-token counts or server logs, that every slot reuses the shared prompt on both engines. Setup misses are fixed before measured runs; if an engine cannot cache all slots, that is disclosed. These logs are saved for every measured round.

## Scoring
- A to C: round rate = total reply tokens / (first request sent to last text received). Block rate = median of 3 rounds. Block ratio = llama.blood / llama.cpp, above 1 favours llama.blood.
- D: round value = median time to first text over the 8 requests. Block value = median of 3 rounds. Block ratio = llama.cpp / llama.blood, above 1 favours llama.blood. Only this decides D's claim, worded "faster to first text". Worst time to first text is descriptive. No token rate for D.
- Report the median ratio and all 6 ratios. "Faster" is claimed only if all 6 fall strictly on the same side of 1. Otherwise "no clear difference". This is a descriptive consistency rule, not a significance test; no false-win probability is quoted.
- "Time to first text" means text arriving at the client, not exact token timing.

## Validity rules
1. A round is valid only if every request has HTTP 200, 128 completion tokens, finish reason "length", usage, a final [DONE], no error event and nonempty text, and all prompt token counts match across agents' expected values and between engines for the same question.
2. Invalid rounds are kept and published. Any invalid round means no "faster" claim for that condition. They are not rerun for that reason.
3. Every saved reply is re-tokenized with one tokenizer (llama.cpp /tokenize, no special tokens). A reply more than 2 tokens from the reported count is resolved before any speed is reported.
4. Output check under load: B, C and D replies must be coherent and about their own agent's topic, and are compared with the same engine's solo reply to the same question, collected untimed. Small wording drift is fine. Garbage, looping from the start or another agent's topic voids that engine's result for that model and condition: the failure is published and no comparative claim is made there.
5. Prompt check: compare rendered prompt token IDs between engines once per model if both expose them. If not, compare template text and date from the sources and say what was checked.
6. A block is rerun once only for a logged outside cause logged before that block's rates are computed (Game opened, power lost, the owner reporting use). Both engines are rerun and the original block is published. Memory pressure caused by the benchmark is a result, not a reason to rerun.

## Runner
Built from the author's client, with these changes: raw timestamped bytes and errors saved to disk before parsing; barrier timeout and round abort on any failure; full check of finish reason, [DONE], error events and leftover bytes; per-request records; absolute start times with actual send times saved; named server logs; no shortened prompt, no 2,560 context. Removed: decode_tok_s, cold start, disk cache.
Offline tests with fake streams must pass first: complete reply, cut off before usage, cut off after usage, early stop, error event, HTTP 500, wrong token count, missing [DONE], split UTF-8 character, final line without newline, one failed connection.
The runner and its tests get their own three-model review before anything measured. Then a smoke run per engine and condition. It also sends every measured question to both engines on both models; any question that ends before 128 tokens on either is replaced for both, then the set is frozen. Smoke timings are not used. It is a run whose raw replies are read before the measured runs start. llama.blood's selfcheck must pass.

[Trimmed for release: a proposed second phase on a different question.]

## Reporting
Every condition is reported, including where either engine loses. Peak memory is left out. No post without all three reviewers and the owner agreeing.
