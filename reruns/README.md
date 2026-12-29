# December 29 reruns

Same Mac, builds, settings and question bank as the `8b-q70-128` test in the main study. These ran after the study and are not part of its results. The Mac was slower in these reruns, and I don't know why.

- `dec29-gap-check.jsonl` and `dec29-headline-check.jsonl` ran first. `dec29-fixed-marks-check.jsonl` ran after the 2 and 7.5 second marks were fixed.
- `loaded: false`, or round 0, is the first round on a fresh server. The posts use only the later rounds.
- `gap_ms` is the time between one request and the next. The 7.2 second figure for llama.blood comes from rounds where all 8 were sent together. With 10 ms gaps it took about 11.2 seconds and finished last.
- `elapsed` and `finish` are seconds from the first send to the last text. In `dec29-gap-check.jsonl`, `sent` is in milliseconds and `first` lists each reply's wait from its own send. In the other two files, `first` and `finish` give the earliest and latest times from the first send.
- `by2` counts replies with text by 2 seconds. `by7` counts replies finished by 7 seconds, the mark I first chose. llama.blood missed that mark in these reruns, so the posts use 7.5 seconds, counted in `by7_5`.

## Run them again

`gap_probe.py` made `dec29-gap-check.jsonl`, `headline.py` made `dec29-headline-check.jsonl` and `fresh.py` made `dec29-fixed-marks-check.jsonl`. They print one JSON line per round. `fresh.py` also prints a load line at the start and end.

1. Put these in `~/blood-study3`: `bin/llama-blood-server`, `llama/llama-server` with its library files, `models/8b.gguf`, `study3/picked.json` as `picked.json`, and `record/shared_3072.txt` as `shared.txt`. The servers and model are not in this package. `REPLICATION.md` lists the versions and `inputs.sha256` has the hashes. The scripts only read from this folder.
2. Make a new empty folder for each script. Copy in that script, `study1/client.py`, `study1/bench.py` and `study3/follow.py`. Copy `study3/run.py` in as `run_copy.py`.
3. From that folder, run the script, for example `python3 -B headline.py > headline.out`. Server logs are written to the same folder. A second run in the same folder stops, because the scripts will not overwrite old logs.
