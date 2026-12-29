# Reading of screening round 1 (solo1), version 4, 2026-12-28

Versions 1 to 3 are kept beside this file (READING-solo1-v1.md to READING-solo1-v3.md and the matching verdict, script and reader files). Version 1 was rejected by one of three reviewers (audit-20261227/live19-study3-solo1/blood/), version 2 by all three (audit-20261227/live20-study3-solo1/blood/), version 3 by one of three (audit-20261227/live21-study3-solo1/blood/). Version 4 rejects the same 17 replies as version 3. Nothing has been written to the Mac as solo1-ok.json. Round 2 has not run.

## Result
- 576 replies, 329 distinct, 128 questions. Every reply reached 640 tokens and every recount matched.
- Proposed verdict: solo1-ok.proposed.json. It rejects 17 replies to 14 questions, all from the 70-token list. 9 of those questions are also used on 3B. Round 2 is 69 replies. 10 of the 24 spares are left after replacement.
- No reply was judged garbled or to answer another question.

## Looping rule
Words are runs of a-z, 0-9 and the straight apostrophe after lower-casing. For A and B, if the reply ends in a word with nothing after it, that word is left out, because the limit may have cut it. A reply loops if any of these is true:
- A. A run of 26 or more words occurs twice without overlap.
- B. Two 40-word passages that do not overlap share at least 28 words in the same order (70%, longest common subsequence).
- C. A complete paragraph of 40 or more words restates earlier ones. Each of its sentences is compared with every sentence in earlier paragraphs, and scored by the share of its words found in the same order in the closest one. The average over the paragraph is 70% or more. The last paragraph is not judged, because the limit may have cut it. Sentences under three words are ignored.
- D. The reader finds that the same cycle of events runs three or more times with nothing new happening. It applies once the third cycle has run, even if the story moves on later.
A repeated phrase or single sentence is not a loop under D if the story moves on.

A, B and C are computed by looping.py and are each enough on their own. D is a judgement, recorded in solo1-reader.json. A gives 11 replies, B adds 132, 149 and 329, C adds 106 and 302, D adds 117.

Frozen files, SHA-256:
- looping.py 47de47173731d416512993c1f4f609cb598afee129ad57f46464116dcfc27de3
- test_looping.py 3cebc10787d47f0d8a1911318432f9e0324448ecdbf4b66d01ca6e42481f2aec

## How the rule was chosen
It was written after these replies had been read. The engine and model were hidden when A was chosen. They were not hidden for 106, 117, 161 and 329 when the later parts were chosen, because a review named their engines. C was written after a review showed that 302 has the same fault as 106, and its cutoff was set with the scores in view. Replies rejected at other cutoffs:

| Cutoff | B alone | A or B | C adds to A or B at 70% |
|---|---:|---:|---|
| 60% | not counted | not counted | 36, 54, 106, 123, 194, 264, 302 |
| 65% | 22 | 22 | 106, 123, 194, 302 |
| 67.5% | 20 | 20 | 106, 302 |
| 70% (used) | 14 | 14 | 106, 302 |
| 75% | 11 | 13 | 106, 302 |
| 80% | not counted | 11 | none |

## Use from here
The rule and both files stay the same for later screening rounds and for the timed replies.
- Timed replies are judged on the text up to their own limit. Reviewers cut the solo replies at the real token points: A, B and C reject none at 32, 128 or 256 tokens and one (98) at 512. D has not been estimated. The same check will be run once more on all accepted replies when screening ends.
- The runner leaves a timed reply off the reading sheet when it is the opening of an accepted solo reply to the same question. That is consistent with A, B and C: cutting a reply short cannot add a hit. For A and B this holds because the last open word is left out. In version 3 it was not, and a cut inside a word could add one matching word. test_looping.py checks both of the reviewer's examples at every character. For D, a cycle that has run three times in the opening has also run three times in the full reply, so the solo reading covers it.

## Other decisions
- 161 quotes the opening of its question as writing in the sky, and 106 uses the phrase "in the first line of the story". Quoting the question is not a reason for rejection. 161 stays.
- 17, 74 and 109 end in a cut paragraph that restates earlier sentences. They stay, because C does not judge the last paragraph.
- 194 and 264 score 67% and 65% on C and were read again in full. In 194 the woman asks for a photograph and hands over a paper. In 264 the dog stops, an engine arrives and a figure appears. Both stay.
- The first reading used a copy that shortened shared openings. Read again in full since: the 42 other replies scoring 55% or more on version 2's B, 106, 117, 161 and 329, and 88, 194, 203 and 264, which the corrected B or C brought up. Later rounds will be read in full, without shortening.
- The write-up will state the rule and will not say that no reply looped.
