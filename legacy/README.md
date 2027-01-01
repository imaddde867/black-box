# Experiment 001 · Sequential baseline

001 compares one scientist working alone, a committee that never talks, and a team that does. Agents take turns, so what an earlier speaker says can shape what a later one sees. [Experiment 002](../docs/EXPERIMENT-002.md) replaced turns with simultaneous waves, which is what the [main lab](../README.md) studies. This code is kept so 001 can be run and replayed.

## Run

Use the [machine setup](../README.md#setup-on-this-machine) and stop the other engines first. Run from the repository root.

```powershell
.\legacy\Agora.ps1
.\legacy\Agora.ps1 -Replay latest
.\legacy\Stop-Agora.ps1
```

The first command opens http://127.0.0.1:8765 and waits for **START**. A cold load can take about 35 seconds. If the observer is already running, it reopens it. After completion, choose **Replay** or **New run**. Closing a tab leaves the server running. Stop-Agora releases the project model when idle. Replay on port 8766 uses saved events only. Give a folder like `-Replay runs\control-20261227-211107-928867` to select a specific log. Ctrl+C closes a foreground replay.

Pause takes effect between calls. Next skips a presentation delay or advances replay one interaction. Select a completed arm to read its history and select the active one to follow live again. Reveal shows the answer only in the browser. The observer sees private notes too. The model never gets browser access.

The engine is the same llama.cpp build as the main lab, serving a single 16,384-token slot on 127.0.0.1:18461, with no remote inference, tool calls or hidden reasoning channel. Keep both services local and use only on a trusted desktop. See [server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

## Protocol

The arms are A, Lone Scientist, B, Independent Committee, and C, Collaborative Laboratory.

- Each arm gets the same eight generated observations, 24 additional queries and 8,000 sampled tokens maximum. A has up to 18 investigative turns to use its full allocation. B gives each scientist 6 tests and 2,000 tokens. C pools both budgets. B and C have six round-robin passes. A and B may finish individually. C can proceed to private ballots on unanimous readiness and equivalent proposals. Otherwise there is a separate ballot pass. Budget caps are ceilings. Round limits, short responses and early votes can leave tokens unused.
- Each request reconstructs the scientist's view from allowed events. Recent notes are bounded to 550 characters each and 8,500 in total. Measurements and candidate expressions persist. In C, notes can be addressed directly or broadcast. All measurements and proposed expressions are public within C. The final ballots are sealed. Earlier speakers have an order advantage or disadvantage. No evaluator feedback enters prompts.
- Structured replies contain recipient, scientific note, formula, tests and readiness. One retry at most, charged in full, with 300 tokens reserved per outstanding final. A missing valid ballot abstains. Failed accounting stops the run. Prompt counts come from server usage. Inference seconds include local request overhead and prompt processing. Wall time includes presentation and pauses. GPU figures are device totals. Seeds repeat across matching turn positions. CUDA reproducibility is not guaranteed.
- Polynomial normalization expands bounded integer expressions into coefficient maps. Valid ballots vote by that map. Ties use a uniform seeded choice among sorted tied maps (1807). The shortest winning spelling is displayed. A revision means a change of map by the same scientist, including at the ballot. Contradictions use observed points alone. Reports flag possible challenges by keywords and count contributions. Read the referenced notes before drawing causal conclusions.
- Each arm gets 64 inner points from [-2,2]³ and 64 outside the allowed query cube [-8,8]³. A common seeded ordering skips points seen in that arm, so some inner cases can differ. Held-out predictions are computed from ballots. A single exploratory run cannot establish a collaboration effect.

A later audit found that the ballot schema allowed an empty formula the parser then rejected. See the [001 audit](../docs/EXPERIMENT-002.md#001-audit-public-summary).

## Modify and check

Stop the observer before editing. Edit ROUNDS, TOKENS, QUERIES and RESERVE in `legacy/lab.py`. Keep team budgets divisible by team size and sufficient for all ballots. These files are shared with the concurrent experiments, so a change there affects both:

- `agents.py`: NAMES, seeds and the reply schema.
- `mathbox.py`: INITIAL, the eight starting points. The rule itself goes in `.agora-rule`.
- `runtime.py`: MODEL, SERVER, OPTIONS and SAMPLING. Change them together as needed, then check chat template and structured output support.

```powershell
python -m unittest -v
python runtime.py
python -m legacy.observer --smoke
```

`python runtime.py` is a benchmark and writes `runs/benchmark.json`. The engine log is `runs/logs/engine.log`. Smoke uses CONTROL for one investigative round per arm plus ballots. Each session folder under `runs/` contains `config.json` (including the truth), `events.jsonl` (raw replies, actions, timestamps, usage, seeds, cases and predictions) and `report.md`. Keep them private. Preserve the Git revision with your logs for future studies.
