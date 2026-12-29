# Pilot and freeze before the timed days, 2026-12-28

The runner, plan, questions and looping rule are unchanged since they were accepted. solo4-ok.json was installed on the Mac before the pilot, which closed screening. The timed days have not run and final.json is not on the Mac.

## Pilot
18 sessions and 864 replies on the separate pilot questions. Every recount matched. Output of the runner's check: pilotcheck.txt. Raw files: pilot-raw/, with Mac hashes in pilot-mac.sha256.
- Flags, replies that ended early and pause messages: 0 in all 18 sessions. No line in the 18 server logs contains "warn", "error" or "fail".
- Largest gap in an opening pair: 0.13 ms (flagged above 4 ms). Largest refill delay in continuous use: 2.16 ms (flagged above 50 ms).
- llama.cpp, both arms: after the first round or pass, every reply reported at least the 3,101 shared prompt tokens as cached.
- llama.blood: reuse was confirmed in the three conditions where it can be worked out (16 agents, and 240-token questions on 8B and 3B). For later arrivals and continuous use it cannot be verified. The write-up will say so.
- A memory reading was recorded for every session.

## Time needed
The pilot took about 36 minutes including rests. Its 6 conditions add up to 1,891 seconds of session time per block. The other 6 conditions were not piloted. Guessing them from similar ones gives about 1 hour per block, so about 3 hours a day. The plan said about 3.5.

## Frozen for the timed days
- picked.json was written on the Mac by the runner after the pilot: 96 short and 32 long questions, no repeats. SHA-256 f3b275c04581707da83dadebc57adb8203a69abad7c271ace4fcd407c0534b37.
- final.proposed.json holds the hashes of picked.json, pilot-done.json and the four solo acceptance files. It becomes final.json on the Mac if all three reviewers agree.

## Already seen, in addition to the earlier lists
- Pilot session lengths per arm are printed by pilotcheck and were seen. No speeds were computed from the pilot.
- A reviewer's untimed rehearsal of the 3B, 240-token, 512-reply condition in audit-20261227/live25-study3-solo4/blood/work-claude-opus-5-6. Its log shows when each arm finished.

## Corrections and notes to the reading records
- READING-solo4.md says both replies were read before the script's output. They were returned together in one output, replies first, so that reading was not blind to the script's result.
- Round 1, looping rule: the last word is also left out when only spaces or line breaks follow it. The record says "nothing after it".
- Round 2, replies 7 and 8 never reach the busy station their question asks for. Both are set in an inn. They were kept as missing a detail.
- Round 2, reply 7: its last paragraph would score 79.5% on C if it were judged. C does not judge a final paragraph that the limit may have cut.
