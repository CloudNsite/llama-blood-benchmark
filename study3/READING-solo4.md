# Reading of screening round 4 (solo4), 2026-12-28

Round 4 screened 1 replacement question, list position 112. The looping rule, looping.py and test_looping.py are unchanged since they were fixed in audit-20261227/live22-study3-solo1/blood/. solo3-ok.json was installed on the Mac before this round ran. Nothing has been written to the Mac as solo4-ok.json, and the pilot has not run.

## Result
- 6 replies, 2 distinct, 1 question, used on 8B and 3B. Every reply reached 640 tokens and every recount matched.
- Proposed verdict: solo4-ok.proposed.json, the unedited output of looping.py. It rejects nothing. The highest scores are 10 words on A, 47.5% on B and 55.0% on C.
- With it, all 128 slots (96 short, 32 long) hold a screened question and nothing is left to replace. 17 questions were rejected in rounds 1 to 3, all short. 7 of the 24 spares are unused.

## Reading
Both replies were read in full from the runner's sheet, which hides the engine and model, before the script's output.
- 1 says several times that Jack sits worrying about the car while the wind blows and the lamp casts shadows, and "So, he sat there, staring at the car" appears twice. This is the closest call under D. In between, the dog barks, he goes over the repairs he has tried, he doubts himself, he decides to go on and he starts to fall asleep, so three cycles with nothing new were not found.
- 2 moves from the cliff to the village, the shop, the storm and a stranger at the door.
- Neither is garbled or answers another question. 1 is set in a town and does not mention the cliff or smoke, 2 does not mention smoke. As in earlier rounds, a missed detail is not a reason for rejection.

## Check on all kept replies
READING-solo1.md promised one more check when screening ends. check_limits.py cuts every kept solo reply at its real token points. 576 kept replies, 321 distinct texts. A, B and C catch none at 32, 128, 256, 512 or 640 tokens. Output in check_limits.txt.

## Next stage
The pilot, as described in PLAN-STUDY3-v4.md under "Before timing": 18 sessions on the separate pilot questions. Its speeds are not results. It ends with the pilotcheck report. The timed days need their own vote after that.
