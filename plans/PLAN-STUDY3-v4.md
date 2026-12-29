# Blood study 3, draft plan version 4 (design only; no timed run has been made)

Replaces version 3 and version 2, each accepted by two reviewers and rejected by one, and version 1, which all three rejected. This version asks for agreement on the design. The runner, questions and tests are built after that and reviewed again before the pilot or anything else runs on the Mac.

Question: how do reply length, later arrivals, a prompt the server has not read yet, continuous use and 16 agents change which engine is faster, and how much process memory does each setup use?

## Already seen, so not blind
Saved streams from the follow-up, and single-shot reviewer probes in audit-20261227/live12-strongest/blood/work-gemini, audit-20261227/live13-study3/blood/work-gemini, audit-20261227/live13-study3/blood/work-claude-opus-5-6, audit-20261227/live14-study3/blood/work-gemini, audit-20261227/live14-study3/blood/work-claude-opus-5-6, audit-20261227/live15-study3/blood/work-gemini and audit-20261227/live15-study3/blood/work-gpt-6. None of those numbers are reused as results. The predictions were written knowing them.

## Setup
Same Mac, binaries, model files, template, fixed date, greedy replies, machine checks and safety limits as PLAN-FOLLOWUP-v6.md, except where this plan says otherwise. New folder ~/blood-study3. Earlier folders are not touched.

## Three arms (N = number of agents)
1. llama.blood: `--ctx 4096 --tail 1024 --agents N --no-think`. Earlier studies used `--tail 512`, too small for a 240-token question plus a 512-token reply.
2. llama.cpp, separate slots: `-ngl 99 -np N -c 4096*N --jinja -ctk f16 -ctv f16 -cram 0`.
3. llama.cpp, shared slots: `-ngl 99 -np N -c (4096 + 1024*N) --jinja -ctk f16 -ctv f16 -fa on -cb -kvu -cram 0`. That is 12288 for 8 agents and 20480 for 16, the same capacity as llama.blood.
Neither llama.cpp arm is called "default". In this build shared slots are on when the slot count is automatic, and setting `-np` turns them off. The write-up will say so.

## Conditions (12)
Long shared prompt. 8 agents starting together unless stated.
- 8B reply length: 70-token questions with 32, 128 and 512-token replies; 240-token questions with 128 and 512.
- 3B reply length: 70-token questions with 32 and 512; 240-token questions with 512.
- Two-agent start with later arrivals, 8B, 70-token questions, 128-token replies: send times 0, 0, g, 2g, 3g, 4g, 5g, 6g, with g = 50 ms or 250 ms. The later agents may arrive while the first two are still reading, so this is not called "joining a busy server".
- 16 agents, 8B, 70-token questions, 128-token replies.
- Continuous use, 8B, 70-token questions: see below.

Not repeated: one agent, 3B with 16 agents, 3B with 128-token replies, 400-token questions, one-agent staggered starts and the short prompt. The write-up keeps those earlier results and says the first study ran with a higher background load, an unrecorded power mode and llama.cpp's RAM cache on.

## Rounds
Each session is one fresh server. In the 11 fixed conditions it runs one first round on an unread prompt and then 3 later rounds. All four use that condition's own reply limit and send times.

## Continuous use
Each session has two passes of 48 different questions, 6 per agent, with no conversation history. Pass 1 starts on an unread prompt. Pass 2 starts after pass 1 has fully finished, on the same server, with 48 new questions.
All 8 agents start each pass together. After that, each agent sends its next question as soon as its own reply stream ends. Each agent gets reply limits of 32, 128 and 512 twice per pass. The orders are staggered so that at every turn the 8 agents have a 3/3/2 mix. The orders are also chosen so that after each of turns 2 to 5 no more than 4 agents have the same total reply limit so far, which keeps the agents from all finishing together mid-pass. The orders are frozen and the same for every arm. The two sets of 48 questions swap places: one set is pass 1 in blocks 0, 2 and 4, the other in blocks 1, 3 and 5. The delay between a reply ending and the next send is recorded. A pass with any delay over 50 ms is kept, flagged and treated like a pass with a missed 4 ms limit. It does not stop the batch.

## Questions
Per model: 32 questions of about 240 tokens, and 70-token questions, 96 on 8B and 32 on 3B. 3B uses the same 32 questions of about 240 tokens as 8B. The 3B 70-token set and the 8-agent and 16-agent conditions use subsets of the 96. All arms get identical questions, and the reply-length and arrival conditions being compared use the same ones. Which set serves as the first round rotates across blocks.
Checked on the rendered tokens for both models before freezing: questions that start together differ at the first private token, so the opening pair shares exactly the prefix common to the whole group, and every private part is 1 to 256 tokens.

## Sending
One thread sends requests that start together, back to back, on connections that are already open. No machine reading is started just before or during a group send. In every round and pass the gap between the first two sends is recorded and must be under 4 ms, because llama.blood waits 5 ms for company. Later arrivals must be within 20 ms (g = 50) or 50 ms (g = 250) of plan. The whole group in a start together must leave within 50 ms.
If only the 4 ms limit is missed, the round is kept, flagged and shown, and the batch continues. A miss counts only where it happened: a first round affects first-round comparisons, any of the 3 later rounds affects later-round comparisons, and a continuous pass affects that pass, in each case only for comparisons that include that arm. Any comparison with a flagged block in either arm gets no "faster" label. Its ratios are still shown, with the number of flagged blocks. Any other schedule miss stops the batch as before.
Client send times do not prove how the server grouped requests.

## Before timing, in this order
1. Offline tests against a fake server.
2. Screening: every candidate question is answered alone once per arm on each model that uses it, with a 640-token limit and one slot (N = 1: llama.blood `--agents 1`, arm 2 `-np 1 -c 4096`, arm 3 `-np 1 -c 5120`). A question is kept only if every reply reaches 640 tokens, the token count defined under "Token counts" is 640, and a blind reading finds it is not garbled, looping or answering another question. Acceptance is recorded in solo-ok.json. Replacements come from a list ordered in advance, must pass the same question checks and screening, apply to every arm and are logged. A crash or missing evidence still stops the stage.
3. Pilot, with separate throwaway questions: one session per arm for later arrivals at 50 ms and at 250 ms, continuous use, 16 agents, and 240-token questions with 512-token replies on 8B and on 3B. It checks that the settings are in force, that prompts are reused, that no request is refused or paused, send gaps, continuous delays and the memory reading. Pilot speeds are not results.
4. Questions, runner and limits are frozen, hashed and given a final vote by all three reviewers. The accepted solo replies are the reference for blind reading.

## Runs
6 blocks, 216 sessions: blocks 0 to 2 on day 1 and 3 to 5 on day 2. The days are different calendar days with at least 12 hours from the end of day 1 to the start of day 2. Within each day, each arm goes first, second and third once per condition, and across the 6 blocks each of the six possible orders is used once. Condition order is shuffled per block from a saved seed.
Each day is its own single-use stage with its own completion record and its own swap baseline. Day 1 is sealed, and its files and the frozen inputs are verified before day 2. No speeds are computed between days. An interruption inside a day stops the study until a new review. If day 2 cannot be completed, day 1 is reported as three blocks with no "faster" labels.
Estimated timed runs: 6.2 to 7 hours in total, about 3.5 hours a day. Screening is estimated at 2.5 to 3 hours, plus the pilot and recount. The pilot will replace these estimates.

## Scoring
- Later rounds: actual reply tokens divided by elapsed time from the first send to the last text, then the median of the 3 rounds in each block.
- Continuous: actual reply tokens divided by elapsed time, separately for pass 1 and pass 2, each from its own first send to its own last text. The two passes are never pooled for a label.
- First rounds: time from the first send until all replies finish, scored separately from later rounds. The ratio is llama.cpp time divided by llama.blood time, so above 1 favours llama.blood, as in the speed ratios.
llama.blood is compared with each llama.cpp arm. That gives 26 speed comparisons (11 fixed conditions and 2 continuous passes, against 2 arms) and 22 first-round comparisons, 48 in total. "Faster" only if all 6 blocks fall on the same side. This is a consistency rule, not a significance test, and no error rate is claimed for it. Anything else is "no clear difference", which does not mean equal. If any reply in a later-round or continuous comparison ended early, a label also needs the elapsed-time ratios to fall on the same side in all 6 blocks.
All six ratios, the median and each day are shown.

Also reported, without labels: median and worst wait for first text (first rounds included), time to the 16th piece of text, the longest pause between pieces, and each agent's finish time. For continuous use: reply times by reply limit, as the median, nearest-rank 95th percentile and worst of the 96 replies pooled over the 6 blocks, with each pass's first turn also shown separately.

## Token counts
The engines report natural stops differently: for the same 31-token text ending in "stop", llama.blood reported 31 tokens and llama.cpp 32. So every reply keeps two counts: the one the server reported, and a recount of the returned text with one common tokenizer and no special tokens added. They must agree within 2.
- Finish reason "length": the reported count must equal the limit, and that count is used.
- Finish reason "stop": the recount is used, and must be above 0 and no larger than the limit.
This one count is used everywhere: screening, tokens per second, missing tokens, early endings and labels. A "stop" is provisional until the recount. The runner tests include identical 31-token replies at a limit of 32, reported as 31 and as 32; both must count as early with 31 tokens.

## Early endings
A valid early ending has status 200, finish reason "stop", non-empty text, a complete stream and a token count below its limit. Valid early endings are kept with their token count. A "stop" reply whose token count equals its limit is complete, not early. Anything else that is short stops the batch.
A comparison gets no "faster" label if, in either arm, more than 1% of replies ended early or more than 1% of the intended tokens are missing. This is checked separately for first rounds, later rounds and each continuous pass, and within each pass for each reply limit. Screening and pilot replies are not in any denominator. In practice this allows no early ending in a first round (48 or 96 replies per arm) or in any continuous reply limit (96 per pass), 1 of 144 in 8-agent later rounds and 2 of 288 with 16 agents. The rule is kept on purpose.

## Reply checks
The recount, blind reading, voiding rules and evidence chain of PLAN-FOLLOWUP-v6.md carry over. There are 8,640 timed replies. A timed reply whose text is exactly the start of an accepted solo reply to the same question counts as read. Every other distinct reply is read before scoring by the AI model running the study, from a sheet that hides the arm, and checked against its question. The number read and the number matched are both reported.

## Memory
Read once per session, after the last reply and before shutdown, with `footprint -p PID -f bytes --noCategories`: both `phys_footprint` and `phys_footprint_peak`. Reported beside each arm's configured capacity and the model file size. These figures leave out the memory-mapped model file and are not the RAM needed to run the model.

## Predictions, on later rounds unless stated
- 8B, 70-token questions: against arm 2, no clear difference or llama.cpp faster at 32 tokens; llama.blood faster at 128 and 512.
- 8B, 240-token questions: against arm 2, llama.cpp faster or no clear difference at 128; llama.blood faster at 512.
- 3B: against arm 2, llama.blood faster at 512 for both question lengths. No prediction at 32.
- Later arrivals: against arm 2, llama.blood faster at 50 ms and no clear difference at 250 ms. Against arm 3, llama.blood faster at both.
- 16 agents: llama.blood faster than both.
- Continuous: llama.blood faster than both in both passes, with a larger lead over arm 2 in pass 1.
- First rounds: llama.blood finishes sooner than both arms everywhere. Its lead is smaller against arm 3 than against arm 2.
- Memory: arm 2 at least twice llama.blood; arm 3 within 10% of llama.blood.

## Limits
One Mac, two models from one family, made-up story requests, greedy replies, no tools or conversation history. Two days cannot show long-term variation.

## Write-up
After scoring, one write-up covers all three studies. It leads with reply length and the wait for first text, says the long shared prompt comes from llama.blood's repository and the client is based on its benchmark, says AI models ran and reviewed the work, and moves audit detail to an appendix. A cleaned companion package holds plans, prompts, code and timings. Nothing is published without the owner's approval.
