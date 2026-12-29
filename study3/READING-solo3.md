# Reading of screening round 3 (solo3), 2026-12-28

Round 3 screened 2 replacement questions, list positions 110 and 111. The looping rule, looping.py and test_looping.py are unchanged since they were fixed in audit-20261227/live22-study3-solo1/blood/. solo2-ok.json was installed on the Mac before this round ran. Nothing has been written to the Mac as solo3-ok.json, and round 4 has not run.

## Result
- 12 replies, 6 distinct, 2 questions, both used on 8B and 3B. Every reply reached 640 tokens and every recount matched.
- Proposed verdict: solo3-ok.proposed.json, the unedited output of looping.py. It rejects all 3 distinct replies to Teachers (position 111):
  - 4 (A): repeats a passage of 47 words word for word.
  - 5 (C): a paragraph restates earlier sentences, 72.3% on average.
  - 6 (C): a paragraph restates earlier sentences, 73.4% on average.
- Oysters (position 110) is kept. Its 3 distinct replies score at most 55% on B and 46.4% on C.
- No reply was judged garbled or to answer another question.
- Round 4 would be 6 replies to 1 question, list position 112. 7 of the 24 spares are left after that.

## Reading
All 6 replies were read in full from the runner's sheet, which hides the engine and model. The script had been run first and its output was shown above the sheet, so its hits were known before reading.
- 4 is a plain repeat.
- 6 replays the storm at the shutters and windows in nearly the same words before the lights go out.
- 5 is the least clear. Its flagged paragraph brings in a second group of travelers, which is a new event, but in mostly the same sentences as before. C has no exception for that, so the rule is applied as fixed. The question is rejected because of 4 whatever is decided about 5.
- 1 mentions oysters late, and 2 and 3 do not mention them. As in earlier rounds, a missed detail is not a reason for rejection.
