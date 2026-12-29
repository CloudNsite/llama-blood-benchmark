# Blood follow-up plan, version 6 (written before any follow-up run)

Replaces version 5, which one of the three reviewers rejected. Earlier files are in followup/v2/ to followup/v5/. The design, questions and prompts are unchanged from version 3. Only the runner and its rules changed.

Question: does llama.blood's higher total reply speed with 8 agents hold for longer questions, staggered starts and a short shared prompt?
The reviewers' exploratory checks prompted this. Those results are not reused.

## Setup
Same Mac, binaries, model files, greedy 128-token replies and safety limits as phase 1. 8 agents, 8 slots. New questions that differ from the first word, never used before, written and frozen before any timing.
The runner records `powermode`. Phase 1 searched for the wrong name and logged a blank. No server starts, including for the recount, unless that value is 0, the Mac is on AC power, Game is closed and no other model job is running. Model jobs are found by command line and by memory use, because another private job shows up only as "Python". The same checks apply after each session.
Runs in a new folder, ~/blood-followup on the Mac, under `nohup caffeinate -dims`, detached, with output going to a file. Files from phase 1 are copied with `cp -c`, never linked, and its folder ~/blood-test is not touched. The Mac is reserved for this run: no other model job is started until it ends. The runner looks for other model jobs only before and after each session, so it would miss one that starts and ends in between. Every file must match either the reviewed hashes (followup/approved.json) or phase 1's frozen hashes (followup/phase1.json).

## Engines, three arms
1. llama.blood, phase 1 settings.
2. llama.cpp, the setting phase 1 chose for 8 agents on that model.
3. The same llama.cpp setting plus `-cram 0`, which turns off its prompt cache in RAM.

## Conditions
- Question length: about 70, 240 and 400 tokens (70 to 74, 232 to 246 and 392 to 405 counted), starting together, long shared prompt, 3B and 8B.
  llama.blood stops grouping requests above 256 private tokens, so it answers the 400-token questions one at a time. The 240-token questions stay under that limit. That is its real behaviour and the write-up will say so.
- Start gap: 50 ms and 250 ms, 70-token questions, long shared prompt, 8B only.
- Short shared prompt: 104 tokens of storytelling instructions, not a cut-down version of the long coding prompt, so it is a separate workload, 70-token questions, starting together, 8B only.

## Solo replies first, untimed
Each arm answers every question once on its own, with each shared prompt it will meet. This is also the first trial of the new questions on real models. The replies are read before any timed run. If a question fails, the questions are changed and reviewed again. solo-ok.json records which replies were accepted.

## Runs
6 blocks. Each block runs all three arms once per condition on fresh servers. Each arm goes first, second and third twice in every condition. Condition order is shuffled per block from a saved seed. One uncounted warmup round, then 3 counted rounds. 15 s rest between servers.

## Scoring
Block value is the median of 3 rounds. Reported for every condition: total reply tokens per second, time until all replies finish, median and worst time to first text.
Main comparison: llama.blood against arm 2 on total reply tokens per second. The same comparison against arm 3 is reported beside it. "Faster" only if all 6 block ratios fall on the same side of 1, otherwise "no clear difference". This is a consistency rule, not a significance test. There are 18 comparisons, and with equal engines each would still have about a 1 in 32 chance of looking like a win or a loss.
With staggered starts, the token rate includes the stagger itself (0.35 s or 1.75 s).

## Checks
Each round is checked as soon as it is saved, before the next is sent: exact questions, full 128-token replies, the exact expected prompt token count, and send times. Together means under 50 ms from first to last. The 50 ms gap allows 20 ms of error and the 250 ms gap allows 50 ms, both from the start and between neighbours.
The batch stops at the first failure of any kind, including lost power between sessions, a signal or a crash. A STOPPED or RUNNING file then blocks every later command, recount and scoring included, until there is a new review. Nothing is resumed, retried or replaced. Each stage (solo, run, recount) runs once, from start to end. It refuses to start if anything from it or from a later step already exists. An interrupted stage therefore needs a new review. A refusal before the first server of a command is only logged in refused.log.
A server must still be running when the runner asks it to stop, and must then exit with code 0 or from that request. Any other ending, including a forced kill, fails the session or the recount, even if every reply was already saved. The exit code is stored. Exit codes were not recorded in phase 1. In the version 5 reviews, both real engines passed this rule on the Mac with throwaway prompts.
Every session and round stores its own name and place in the schedule. When a session completes, the hashes of its files, including the server and machine logs, are saved, and they are checked again before each later stage and before scoring. A session cannot complete if any of these files is missing or empty. Each session also stores the hash of the one before it, which fixes the order without relying on the clock. When a stage ends, its session count and the hash of its last session are saved outside the session folders, so a lost session is noticed.
Every reply is recounted once with one tokenizer, under the same machine checks. Each count is written to disk and checked before the next request. The first one off by more than 2 stops everything. The recount stores the machine readings before and after each of its two servers, and their exit codes. When it ends, the hashes of its files are saved. Scoring needs those files unchanged, both servers good, exactly one count per reply in order, and both reading approvals.
Before scoring, every distinct reply is read next to its question and the solo replies, with engine names hidden and the replies to each question in shuffled order. Different wording from the solo reply is looked at but is not a failure by itself. A reply is bad if it is garbled, loops, or answers another question. A story cut off at 128 tokens is expected and is not bad. Rejecting a reply voids every condition where that question got the same text, from any engine, model or shared prompt. A missing opening word is not a failure and is no longer flagged. The approval is tied to the exact text that was read. Some questions share a similar character and place, so those replies are compared closely with their solo replies.

## Limits
Hiding engine names is only partly effective: the two llama.cpp arms usually give the same text, so a reply that differs is probably from llama.blood. Replies are judged only by the definition of a bad reply above.
Send times are measured at the client. They do not prove that llama.blood grouped all eight requests together.
One Mac, two models from one family, 8 agents only, fixed reply length. It compares two engines, not programming languages.

## Before anything runs
All three reviewers approve this plan and the files in followup/. This version of the runner has only run against a fake server (followup/test_run.py, output in followup/test-run.txt). A reviewer ran version 5 on both real engines with other questions.
