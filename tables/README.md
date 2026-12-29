# Tables for the three Mac studies

I checked the figures against the saved reply streams. These tables contain timing and memory data. The raw reply streams, machine logs and model files are not in this package.

## Main study

One agent is a simulated client. An engine serves all the clients in its session. They share a coding prompt with 3,101 rendered tokens in common and ask for stories. They send no conversation history. I use seconds for elapsed time and milliseconds for fields ending in ms. All blocks, phases and arms remain in the data, including the one condition with no winner allowed.

- `blood` means llama.blood. `separate` and `shared` are the two llama.cpp setups, named for how they store the prompt. Both llama.cpp setups have the separate RAM prompt cache switched off. Each has one slot per client.
- In names like `8b-q70-128`, the first number names the model size, the middle number is roughly the question length and the last is the reply limit in tokens. The default is eight clients sending together. `8b-16` uses 16 clients. In `mid50` and `mid250`, two send together and six follow at intervals of 50 or 250 ms. All three of these tests use short questions and 128-token replies.
- Each client sends one request in each fixed round. `first` starts before the server has read the common prompt. `later` covers three more rounds in that session. In `8b-cont`, all eight clients start each pass together. Each sends its next request as soon as the previous stream closes. Every client sends six requests in each pass, two each at 32, 128 and 512 tokens. The second pass starts after all 48 replies in the first pass finish and uses 48 different questions.
- `comparisons.csv` contains all six paired ratios for each comparison. Blocks 0 to 2 were on day 1 and blocks 3 to 5 on day 2. Each day column gives its three-block median. For first rounds I divide llama.cpp elapsed time by llama.blood elapsed time. For later rounds and continuous passes I divide llama.blood total reply tokens per second by llama.cpp total reply tokens per second. For each setup I take the median of its three later rounds within each block before forming the paired ratio. The final figure is the median of six ratios. A ratio above one favors llama.blood. A winner requires all six to point one way and the reply and timing checks to pass. A rejected reply cancels all four winner labels for `8b-q70-512`.
- `rounds.csv` has one row per round or pass. I time from the first request send through the last piece of text received, including any planned delay between sends. The closed column extends that interval through the last stream closure as an extra check. The first and 16th piece columns give the median wait from each client's own send.
- `waits.csv` groups the individual reply measurements by condition, phase and setup. First means the first nonempty text, p16 means the 16th piece of text, and pause means the longest gap between pieces within a reply. A piece is a nonempty text update in the stream. It can be part of a word. Reply time runs from that request's send through its last text. The two block columns are medians across six blocks. A ratio of those two setups' medians can differ from the reported median paired ratio.
- `continuous.csv` breaks out reply time in seconds by limit and pass. The all rows include the first turn. I report the first turn on its own as well. For the 95th percentile I sort and take the item at rank 0.95 times the count rounded up, counting from one.
- `per_reply.csv` holds the individual waits and reply times, numbering clients and turns from one. `agent-finish.csv` gives each client's finish time from the group's first send. For continuous use that is the last text on the client's sixth reply in that pass.
- `memory.csv` has one reading per session, after the final reply and before shutdown. `footprints.csv` gives the median and maximum across six sessions for both the process footprint and the peak reported by macOS. I use bytes and decimal GB. The readings leave out the memory-mapped model file. The capacity column gives the total configured token storage. The setups divide that space differently between shared and private text.

## Earlier studies

`earlier.csv` has all 25 comparisons. `earlier-rounds.csv` holds the 738 counted rounds. Its `tok_s` column is blank for study 1 test D, which compared only first-text waits. Every reply limit was 128 tokens. The measured rounds followed an uncounted warmup. I keep these two studies separate from the main one.

- Study 1 used settings chosen for llama.cpp by a pilot. A, B and C used one, eight and sixteen clients. D used eight clients sending 250 ms apart. D alone reports the ratio of first-text waits, llama.cpp over llama.blood, using the within-round median, then the median of three rounds. The other comparisons use total reply speed.
- Study 2 used eight clients. q70, q240 and q400 give approximate question lengths with clients sending together. gap50 and gap250 started with one client and spaced every request by that many milliseconds. These rows used short questions. The short row used a different, short storytelling prompt and short questions. The main comparison used the llama.cpp RAM cache on (`llama`). The second used it off (`llama_cram0`). Both used separate slots.

## Screening

`screening.csv` has one row for each of the 145 questions tried for the main study. `REPLICATION.md` explains its columns.

## Exploratory arrival check

`arrival-probe.txt` is the raw output of a small check run by an AI reviewer after the main study. It is not one of the planned studies. It used the 8B model, 8 agents, short questions from `study3/picked.json` and 128-token replies. Some rounds used different questions.

- `gap` is the time between agents' starts, in seconds. `tok/s` is total reply speed.
- `first` lists each agent's wait for first text, in seconds.
- `idle starts` means the agents started one after another on an idle server.
- `ub2048` means llama.cpp ran with `-b 2048 -ub 2048`.
- The final `[]` means the reply check found no problems.
