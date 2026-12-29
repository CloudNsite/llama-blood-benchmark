# llama.blood and llama.cpp on one Mac

An independent test of [llama.blood](https://github.com/Heman10x-NGU/llama.blood) at commit [b725c79](https://github.com/Heman10x-NGU/llama.blood/commit/b725c792a00561ce2406c39f865bef27572a77e1) against [llama.cpp](https://github.com/ggml-org/llama.cpp) build b13707, by Ryan McCain, CloudNSite. This project is not affiliated with either one. AI models wrote and ran the tests and checked the replies.

With a long shared prompt loaded, llama.blood wrote longer replies faster than llama.cpp, but its first words came later. llama.cpp won other tests, including one user, 400-token questions and requests that arrived one by one. I used one Mac and story requests, not real agent work.

To check all 73 comparisons without a model, run `python3 -B tools/check_ratios.py`.

## What is here

- `plans/`: the plan for each of the three studies.
- `record/shared_3072.txt`: the long shared prompt used in all three studies.
- `study1/`, `study2/`, `study3/`: questions, test code and final scores. `study3/` also has the reply-reading records and the loop rule (`looping.py`).
- `tables/`: ratios, waits, pauses, finish times and memory readings. Start with `tables/README.md`.
- `reruns/`: small checks from December 29, after the main study, with their scripts. They are not part of its results.
- `tools/`: a script that recalculates all 73 comparisons, and the tokenizer helper.
- `REPLICATION.md`: how to check the numbers and run the offline tests.

Study 1 is the first study, study 2 the follow-up and study 3 the main study. Studies 2 and 3 use `client.py` and `bench.py` from `study1/`.

## What is not here

Raw reply streams, server logs, model files and engine binaries are not included. Study 3 has individual reply times. Studies 1 and 2 have round summaries.

## What was changed for release

- An unrelated second phase was trimmed from `plans/PLAN-STUDY1.md`.
- Names of unrelated private programs were replaced with neutral words in the plans, runners and tests. The runners check that those programs are closed.
- The question generators now point to `tools/gguf_tokenizer.py`, which holds the same two functions they used before.

Because of these edits, some files no longer match the hashes recorded during the studies. The originals are kept. Folders starting with `audit-` are internal review notes and are not included.

## License and credits

My code, tables and notes are under the MIT license in `LICENSE`.

`record/shared_3072.txt` is `tests/prompts/shared_3072.txt` from llama.blood at commit b725c79. `study1/client.py` is based on its `bench/http_bench.py`. Both are MIT licensed. See `LICENSE-llama.blood`.
