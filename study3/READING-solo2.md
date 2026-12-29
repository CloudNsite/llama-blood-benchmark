# Reading of screening round 2 (solo2), 2026-12-28

Round 2 screened the 14 replacement questions, list positions 96 to 109. The looping rule, looping.py and test_looping.py are the ones fixed by all three reviewers in audit-20261227/live22-study3-solo1/blood/ and described in READING-solo1.md. None of them was changed. solo1-ok.json was installed on the Mac before this round ran. Nothing has been written to the Mac as solo2-ok.json, and round 3 has not run.

## Result
- 69 replies, 41 distinct, 14 questions. Every reply reached 640 tokens and every recount matched.
- Proposed verdict: solo2-ok.proposed.json, the unedited output of looping.py. It rejects 2 replies to 2 questions, both also used on 3B:
  - 12 (Boats, position 101): repeats a passage of 54 words word for word.
  - 23 (Zebras, position 98): two 40-word passages share 75% of their words in the same order.
- No reply was rejected under C or D alone. No reply was judged garbled or to answer another question.
- Round 3 would be 12 replies to 2 questions, list positions 110 and 111. 8 of the 24 spares are left after that.

## Reading
All 41 replies were read in full from the runner's sheet, which hides the engine and model. No shortened copy was used. The script had been run first, so its two hits were known before reading.

Closest replies that stay:
- 7 scores 65% on B. Jack's eyes stay fixed on the map in several paragraphs, but the elder arrives and reports the broken glacier.
- 18 scores 62.5% on B. Three cousins are described with the same sentence pattern, one after the other.
- 35 returns to rifles trained on the sisters several times. In between, a soldier speaks up, the others hesitate and the sisters step back.
- 37 says twice that the dog's barking grew louder and the sisters had to move after the lamp went out, and once in similar words before it. The lamp going out and the sisters finding they are lost are new events, so three cycles with nothing new were not found.
- 30 repeats that the sisters are trapped and exchange nervous glances. A cry is heard from outside and the lamp begins to fail.

Some replies leave out a detail the question asked for or place it late. As in round 1, that is not a reason for rejection.
