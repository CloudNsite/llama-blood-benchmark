# Study 3 runner notes

Built to PLAN-STUDY3-v4.md (SHA-256 b6cbf3512b1b85b66bc19b4e17a0be23403ee5e02cd6edf2385fb3f572a83a20). Nothing has been screened, piloted or timed.

Files: make_questions.py writes candidates.json. run.py is the runner. follow.py is followup/run.py unchanged; run.py replaces some of its functions and lists them. test_run.py is the offline test, with output in test-run.txt (server) and test-run-mac.txt (Mac). phase1.json holds the hashes of the engines, models, client.py and bench.py. approved.json holds the hashes of the study 3 files.

Choices the plan left open:
- A "stop" whose text recounts to more than its limit stops the stage, as the plan's token rule says.
- Every stage, including each day, is recounted as soon as its sessions end. No speeds are computed then.
- In the later-arrival conditions the 20 and 50 ms limits apply to agents 3 to 8. The opening pair has the 4 ms flag and the 50 ms stop.
- A pass with both a late opening pair and a late refill is kept and flagged.
- A reply is matched only to accepted solo replies to the same question by the same model.
- The refill delay runs from the close of the reply stream to the next send. Round times end at the last text.
- Replacement questions come from the rest of the ordered list in candidates.json. A rejected question is dropped for every arm and model. Up to 6 screening rounds.
- The final vote is recorded in final.json, with the hashes of picked.json, pilot-done.json and the solo acceptance files. The days do not start without it, or if it leaves out any completed screening round.
- The pilot starts only when screening has nothing left to replace, and questions are picked only after the pilot.
- Sessions are verified before the recount starts, and the frozen inputs before and after it.
- A rejected reply voids every condition where the same question got the same text, on either day.
- If day 2 stops or is cancelled (day2-cancelled.txt), day 1 can still be read and scored alone, without labels.
- Pilot only: llama.blood's own step counter is read before and after each round, because it does not report prompt reuse. Reading the unread shared prompt takes 7 steps and a reused one takes 0. This can be worked out only for rounds where every agent sends one request at the start. For later arrivals and continuous use, pilotcheck says that reuse is not verifiable. The formula was checked on the real engine with throwaway questions, see audit-20261227/live18-study3-runner/build-check.

Already seen, in addition to the plan's list: the untimed probe in audit-20261227/live16-study3/blood/work-claude-opus-5-6, whose llama.cpp logs contain speeds (one line was seen), and the untimed probe in audit-20261227/live16-study3/blood/work-gpt-6.

Also already seen: the live17 reviewers' untimed Mac trials in audit-20261227/live17-study3-runner/blood (session lengths per arm were visible in work-claude-opus-5-6; its raw files were lost), and the untimed build check above.

The first version of this runner was rejected in audit-20261227/live17-study3-runner/blood. No stage was run with it.
