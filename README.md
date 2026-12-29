# Project Agora

[Experiment 004](EXPERIMENT-004.md) compares direct and thinking modes under matched ceilings. Start the Qwen3 observer with `python studio.py --four A --open`. Only a manual START launches an official run. See [Basalt setup and controls](BASALT.md) for Qwen4. The live server must pass both control modes before C or D can start.

A local lab for observing how language models test mathematical claims. Experiment 001 compares solo, independent and communicating investigators. Experiment 002 delays communication until disclosure. Experiments 002.1 and 003 vary what numerical evidence reaches each scientist.

| Study | PowerShell | Feedback |
|---|---|---|
| 001 | `.\Agora.ps1` | Historical A/B/C |
| 002 · D0 | `.\Agora2.ps1` | Off |
| 002.1 · D1 | `.\Agora2.ps1 -Verify` | Conflicting measurement |
| [003 · D2](EXPERIMENT-003.md) | `.\Agora3.ps1` | Prediction, measurement and error |

Complete D0 and D1 locally in order before D2. Each launcher waits for START. Use `-Replay latest` with the corresponding launcher, or specify the saved folder. Stop the multi-slot services with `.\Stop-Agora2.ps1` when idle. For a standalone D2 demonstration use `python studio.py --explicit --control interaction --open`.

**[Experiment 002 · Independent thought before collaboration](EXPERIMENT-002.md)** — four concurrent scientists, synchronized disclosure, discussion and private votes. Launch with `.\Agora2.ps1`. Stop the other engine before switching experiments.

## Experiment 001

Run these commands from the Black box folder in Windows PowerShell.

```powershell
.\Agora.ps1
.\Agora.ps1 -Replay latest
.\Stop-Agora.ps1
```

The first command opens http://127.0.0.1:8765 and waits for **START**. A cold load can take about 35 seconds. If the observer is already running, it reopens it. After completion, choose **Replay** or **New run**. Closing a tab leaves the server running. Stop-Agora releases the project model when idle. Replay on port 8766 uses saved events only. Give a folder like `-Replay runs\control-20261227-211107-928867` to select a specific log. Ctrl+C closes a foreground replay.

Pause takes effect between calls. Next skips a presentation delay or advances replay one interaction. Select a completed arm to read its history and select the active one to follow live again. Reveal shows the answer only in the browser. The observer sees private notes too. The model never gets browser access.

## Setup on this machine

Windows Python 3.12 standard library, Git, NVIDIA driver 621.47, Ryzen 5 7500F, 32 GB RAM, RTX 5060 Ti 16 GB. Existing Ubuntu-24.04 WSL CUDA llama.cpp build 11721 (ff5a23376) serves a single 16,384-token slot on 127.0.0.1:18461. No remote inference, tool calls or hidden reasoning channel. Keep both services local and use only on a trusted desktop.

[Official weights](https://huggingface.co/Qwen/Qwen3-8B-GGUF) are ignored by Git. To restore a missing file:

```powershell
curl.exe -fL -o Qwen3-8B-Q6_K.gguf https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q6_K.gguf
Get-FileHash Qwen3-8B-Q6_K.gguf
```

Expected SHA-256 `cb042ccd76795a8830d6be6bd4165245847cc68e41797b13bd61aed4c2cfbce6`. Set $env:AGORA_SERVER to the absolute Linux path to llama-server if it is outside the WSL PATH. The public demo includes a sample polynomial. For a blind run, place your own expression on one line in the ignored .agora-rule file before startup. See [server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

## Protocol

- Each arm gets the same eight generated observations, 24 additional queries and 8,000 sampled tokens maximum. A has up to 18 investigative turns to use its full allocation. B gives each scientist 6 tests and 2,000 tokens. C pools both budgets. B and C have six round-robin passes. A and B may finish individually. C can proceed to private ballots on unanimous readiness and equivalent proposals. Otherwise there is a separate ballot pass. Budget caps are ceilings. Round limits, short responses and early votes can leave tokens unused.
- Each request reconstructs the scientist's view from allowed events. Recent notes are bounded to 550 characters each and 8,500 in total. Measurements and candidate expressions persist. In C, notes can be addressed directly or broadcast. All measurements and proposed expressions are public within C. The final ballots are sealed. Earlier speakers have an order advantage or disadvantage. No evaluator feedback enters prompts.
- Structured replies contain recipient, scientific note, formula, tests and readiness. One retry at most, charged in full, with 300 tokens reserved per outstanding final. A missing valid ballot abstains. Failed accounting stops the run. Prompt counts come from server usage. Inference seconds include local request overhead and prompt processing. Wall time includes presentation and pauses. GPU figures are device totals. Seeds repeat across matching turn positions. CUDA reproducibility is not guaranteed.
- Polynomial normalization expands bounded integer expressions into coefficient maps. Valid ballots vote by that map. Ties use a uniform seeded choice among sorted tied maps (1807). The shortest winning spelling is displayed. A revision means a change of map by the same scientist, including at the ballot. Contradictions use observed points alone. Reports flag possible challenges by keywords and count contributions. Read the referenced notes before drawing causal conclusions.
- Each arm gets 64 inner points from [-2,2]³ and 64 outside the allowed query cube [-8,8]³. A common seeded ordering skips points seen in that arm, so some inner cases can differ. Held-out predictions are computed from ballots. A single exploratory run cannot establish a collaboration effect.

## Modify and check

Stop the observer before editing. Change .agora-rule or edit INITIAL in mathbox.py. Use x, y, z, explicit multiplication, addition, subtraction and integer powers up to total degree four. In **lab.py** edit NAMES, ROUNDS, TOKENS, QUERIES and RESERVE. Keep team budgets divisible by team size and sufficient for all ballots. In **runtime.py** change MODEL, SERVER, OPTIONS or SAMPLING together as needed. Check chat template and structured output support after model changes.

```powershell
python -m unittest -v
python runtime.py
python observer.py --smoke
```

The benchmark writes benchmark.json. Smoke uses CONTROL for one investigative round per arm plus ballots. Each runs/ folder contains config.json (including the truth), events.jsonl (raw replies, actions, timestamps, usage, seeds, cases and predictions) and report.md. Preserve the Git revision with your logs for future studies.

