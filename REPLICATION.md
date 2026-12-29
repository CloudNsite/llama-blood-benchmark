# How to check the figures

I kept the original runners and plans as records of the experiment. The notes in each study describe what I knew at the time. The final scores and tables cover the completed runs. A proposed second phase on a different question was trimmed from the first plan.

## Check the numbers without a model

Run this command from the package folder with Python 3. It reads the two round tables, the two comparison tables and the three score files.

```sh
python3 -B tools/check_ratios.py
```

I paired the results for each setup by block. Each comparison has six blocks. The check takes the median within each block for the three repeated rounds, forms each block's ratio, and checks the overall median and the daily medians where applicable. It uses the study 3 score file for the recorded decision to withhold a claim after a rejected reply. Only the original, private streams could establish what the engines returned and when.

In `tables/earlier-rounds.csv`, rounds 1 to 3 follow the warmup. The columns `first_ms` and `worst_ms` give the median and maximum wait for the first text within each round. The column `elapsed` gives seconds from the first send to the last text. I left `tok_s` empty for study 1 condition D because the plan specified only a comparison of first-text waits.

In `tables/screening.csv`, each row represents one question I tried in study 3. The columns `candidate` and `slot` count from zero within each bank. The first points to the question in `study3/candidates.json` and the second gives its intended place in `study3/picked.json`. A replacement takes the same slot as the rejected question. The two counts of runs include duplicates. The two distinct counts count each answer to that question once. The rejected IDs match the numbered answers in the reading notes for that stage. A one in `kept` marks a question I used in the timed runs.

## Run the offline tests

These tests use temporary folders and local connections to fake servers. I used Python 3.12 on Linux. Run from the package folder. The second and third commands use the same client and benchmark code as study 1.

```sh
(cd study1 && python3 -B test_limits.py && python3 -B test_offline.py)
PYTHONPATH="$PWD/study1" python3 -B study2/test_run.py
PYTHONPATH="$PWD/study1" python3 -B study3/test_run.py
python3 -B study3/test_looping.py
```

## Identify the original inputs

I used `record/shared_3072.txt` as `shared.txt` in every study. It is the file `tests/prompts/shared_3072.txt` from llama.blood commit `b725c792a00561ce2406c39f865bef27572a77e1`. I included the source repository's license in `LICENSE-llama.blood`. The short-prompt test used `study2/short.txt`, a different set of instructions for stories. I fixed the chat template date at 26 July 2024.

The names in `inputs.sha256` are the names in each original run folder. The 3B file was Llama 3.2 3B Instruct Q4_K_M and the 8B file was Llama 3.1 8B Instruct Q4_K_M. I used Blood 0.0.22 and llama.cpp build 13707, commit `6db905fd7`. I have left the binaries and models out.

The pilot choices are in `study1/settings.json`. Each value names a setting in `PILOT` in `study1/bench.py`. The list I tried is in `study1/variants.json`. The logging patch in `study1/proof-logging.patch` was for a separate, untimed build. The study 1 reuse check printed failures for the single-user cases and the staggered case because it expected the shared length to stay fixed. I checked the logs and found that the first 3,105 tokens remained available after warmup. In this study the questions had extra words in common.

## Use the original code

The question generators use the original folder names. To regenerate them, use a fresh working folder. Put the two GGUF files in `dl/`, the long prompt in `record/`, and the tokenizer helper in `tools/`. Use `harness/`, `followup/` and `study3/` as the names of the three study folders. The second and third generators load two functions from the tokenizer helper. The third generator uses Jinja2. Generate in order, running the first generator from `harness/` and the other two from the working folder. The generators write their outputs directly.

The timed runners also require the original Mac layout, binary files, input manifests and stage approvals. They check previous stages before they will proceed. The package supplies the data for checking the published arithmetic, the questions and the offline tests. A fresh timing study would need its own manifests, screening and decisions. The historical approvals, machine logs and raw answer streams stay private.
