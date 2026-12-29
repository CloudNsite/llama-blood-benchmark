# Reading of the timed replies (day1 and day2), 2026-12-29

Both timed days are complete: 108 sessions each, every recount matched. The looping rule, looping.py and test_looping.py are unchanged. No score has been run. Nothing has been written to the Mac as day1-ok.json or day2-ok.json.

## Result
- Day 1: 4,320 replies. 2,740 match the start of an accepted solo reply, and the rest are 277 distinct replies on the sheet.
- Day 2: 4,320 replies. 2,739 match, and the rest are 281 distinct replies on the sheet.
- The two sheets hold 306 distinct question and reply pairs together.
- Proposed verdicts: day1-ok.proposed.json and day2-ok.proposed.json, the unedited output of looping.py. Day 1 rejects reply 41, which repeats a passage of 31 words word for word. Day 2 rejects nothing.
- Reply 41 was given in one condition, 8b-q70-512. Its text does not occur on day 2. Under the plan, that condition gets no claim against either llama.cpp arm, in first or later rounds. Its ratios are still shown.

## Reading
The 306 were read by the AI model running the study from reading-days/union.txt, which merges the two sheets and hides the engine and model. The reader's findings were saved in reading-days/reader-before-script.json before looping.py was run on these replies. The runner's own LOOPED? marks had been seen only as a total per sheet.
- 87 in the merged file (day 1 reply 41) was marked as a suspected loop before the script ran.
- 73 leans on one stock phrase and 76 reuses some lines. Both stories move on, and both score below every cutoff.
- None was judged garbled or to answer another question.

## Next stage
Install both verdicts on the Mac, then run `run.py score` once.
