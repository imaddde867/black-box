# Project Agora

Agora is a local lab for studying how different concurrent agents talk and work with each other simultaneously.

Four language model "scientists", Atlas, Nova, Orion and Sage, work at the same time on one shared problem: recover a hidden integer polynomial f(x,y,z) from measurements. The polynomial is the vehicle. It gives every claim an exact check, so an agent's message, its evidence and its change of mind can each be compared with the facts. The questions are about the exchange:

- What does each agent believe before it hears the others, and what survives discussion?
- Do agents converge, and do they converge on something correct?
- When an agent is shown evidence against its own or a peer's claim, what does it do next?
- How much of the talk, testing and token budget is duplicated work?

## How the agents interact

A run has seven waves. Each wave works like this:

1. **Snapshot.** The coordinator freezes the ledger of everything released so far and builds one prompt per agent from the part that agent may see.
2. **Four concurrent replies.** All four agents answer from the same snapshot. Nobody sees a peer's reply while writing.
3. **Barrier.** The wave waits until all four have returned or failed. A malformed reply gets at most one retry, paid from the same wave allowance.
4. **Release.** Requested tests are measured and all four turns enter the ledger together. Peers can read them from the next wave on.

So a message sent in one wave can be answered in the next wave at the earliest. A message in the last discussion wave can only affect votes.

| Wave | Stage | New tests per agent | Who sees the turn |
|---|---|---:|---|
| 1, 2 | Private | 2 each | Only the author |
| 3 | Proposal | 0 | Everyone: formula, note, confidence, self-reported contradictions |
| 4, 5, 6 | Discussion | 1, 1, 0 | The chosen recipients |
| 7 | Sealed vote | 0 | No agent, ever |

In discussion each turn has one address, and it covers the note, the formula and the test results:

- **All** reaches all four agents.
- **One named peer** reaches only the sender and that peer. The other two are not told.
- **Self** is the only address in the private, proposal and vote stages. Proposals are still released to everyone.

Measurements from the private waves become public once all four proposals are released. Private notes and draft formulas stay private. Agents see at most the first 380 characters of any note. Within a wave, the order of turns in the prompt rotates so no agent is always read last. The group answer is a plurality over symbolically equal ballots, with a seeded tie break. See [protocol.py](protocol.py) and [visibility.py](visibility.py).

## What each experiment varies

| Study | What changes in the interaction | Launcher | Live port |
|---|---|---|---:|
| [001](legacy/README.md) | Solo, independent committee, or collaboration by turns. Sequential, kept as history | `.\legacy\Agora.ps1` | 8765 |
| [002, D0](docs/EXPERIMENT-002.md) | Four concurrent agents, private work before disclosure, no checking of claims | `.\Agora2.ps1` | 8771 |
| [002, C2](docs/EXPERIMENT-002.md) | Control for D0: same budgets, but agents take turns in the private and discussion stages and may talk from the start | `.\Agora2.ps1 -MatchedC` | 8772 |
| [002.1, D1](docs/EXPERIMENT-002.md#d-with-numerical-verification) | Each contradicted claim carries one conflicting measurement | `.\Agora2.ps1 -Verify` | 8775 |
| [003, D2](docs/EXPERIMENT-003.md) | The same check spelled out: prediction, measurement, error | `.\Agora3.ps1` | 8776 |
| [004, A to D](docs/EXPERIMENT-004.md) | D2 exchange with triple token ceilings, across two models with reasoning off or on | `.\Agora4.ps1` | 8784 |

The letters are reused. In 002 and 003, D names the concurrent protocol. In 004, A and B are Qwen3-8B direct and thinking, C and D are Qwen4-35B-A3B direct and thinking.

## What is measured

Scoring happens after the last barrier and never enters a prompt.

| Measure | What it shows | What it cannot show |
|---|---|---|
| Distinct formulas and agreeing pairs, proposal to vote | Whether the group converged | Why, or whether the shared answer is right |
| Consensus | Four valid, equivalent votes, marked correct or incorrect | Anything about a three to one split |
| Individual change | Accuracy of each agent's vote against its own proposal | That discussion caused the change |
| Revisions | An agent submitted a symbolically different formula from its last one | Withdrawals, or doubts expressed only in prose |
| Peer matches | An agent changed its formula and its vote equals one a peer had already shown it | Influence. It may have reached the same formula alone |
| Response to a counterexample (D1 and later) | Whether the next submission keeps, changes or drops the contradicted formula, for own and peer claims | That the agent read or understood the check |
| Contradicted peer match (003, 004) | An agent moved to a peer's formula that its own visible data already ruled out | Whether it was deferring or made its own error |
| Duplicate notes | Exact repeats in discussion | Paraphrase. Repeats within one wave cannot be copying |
| Redundant tests | Queries that repeat a seed point or another query | Carelessness. Agents choosing at the same time cannot see each other's choice |
| Possible unsupported claims | Phrases such as "verified" beside a contradicted or missing formula | A judgement. It is a phrase match, so read the note |
| Stream overlap | Seconds with four replies arriving at once, per wave | That agents reacted to each other. Within a wave they cannot |

The sources are [measure.py](measure.py), [evidence.py](evidence.py) and [telemetry.py](telemetry.py). Recipients are saved with every turn, but no summary yet counts who addressed whom or whether a question was answered.

## Limits today

- All four agents in a run are copies of one model. They differ only in name, sampling seed and the private history they build up. "Different agents" in the sense of different models, roles or skills is not tested yet.
- There is one hidden rule and mostly one run per condition. Results are descriptive. They do not establish an effect or a cause.
- The first official 004 D run is excluded from the primary contrasts because one truncated request was never resolved. Its record and the rerun plan are in [the 004 protocol](docs/EXPERIMENT-004.md#completion-plan-recorded-before-a-and-b).
- C and D are qualified with two engine workers, so at most two of the four replies are generated at once. The shared snapshot and barrier are unchanged.
- 004 compares models that also differ in engine, precision, template and scheduling. Equal token ceilings are not equal compute.

## Quick start

Run everything from the repository root in Windows PowerShell, after the setup below.

```powershell
python studio.py --control interaction --open   # public control task, port 8773
.\Agora2.ps1                                    # D0
.\Agora2.ps1 -Verify                            # D1, needs a completed D0
.\Agora3.ps1                                    # D2, needs completed D0 and D1
.\Agora3.ps1 -Replay latest                     # saved events only, no inference
.\Stop-Agora2.ps1                               # stop idle observers and the engine
```

Every live observer waits for **START**. Pause takes effect at a barrier. Only one engine should hold the GPU, so stop one before starting another.

```powershell
.\Agora4.ps1 Qwen3 A                            # 004 A or B
.\Agora4.ps1 Staged C -MaxWorkers 2             # 004 C or D, after Install
.\Agora4.ps1 Replay A
.\Agora4.ps1 Stop
```

Official 004 runs need the private rule and the matching private 003 archive. Without them, use the controls in the [004 protocol](docs/EXPERIMENT-004.md#reproduce-locally).

## Setup on this machine

Windows, Python 3.12 (standard library only), Git, Ryzen 5 7500F, 32 GB RAM, RTX 5060 Ti 16 GB, NVIDIA driver 621.47. All inference is local and bound to 127.0.0.1. Agents have no tools, files or network.

**Qwen3 (001 to 003, 004 A and B).** A CUDA build of llama.cpp, 11721 (ff5a23376), in Ubuntu-24.04 WSL. The concurrent lab uses four slots of 6,144 tokens on port 18462. Experiment 001 uses one slot on port 18461. If llama-server is not on the WSL PATH, put its absolute Linux path in `$env:AGORA_SERVER` or in an ignored `.agora-server` file. The [official weights](https://huggingface.co/Qwen/Qwen3-8B-GGUF) go in the repository root:

```powershell
curl.exe -fL -o Qwen3-8B-Q6_K.gguf https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q6_K.gguf
Get-FileHash Qwen3-8B-Q6_K.gguf
```

Expected SHA-256 `cb042ccd76795a8830d6be6bd4165245847cc68e41797b13bd61aed4c2cfbce6`.

**Qwen4 (004 C and D).** Native Windows Basalt on port 18464. See [docs/BASALT.md](docs/BASALT.md).

**The rule.** The repository ships a public sample polynomial. For a blind run, put your own on one line in `.agora-rule` before startup: x, y, z, integers, explicit `*`, `+`, `-` and powers, total degree up to four.

## Repository map

| Path | Role |
|---|---|
| `agents.py`, `visibility.py`, `protocol.py` | The team, who can read each message, the wave protocol. Start here |
| `mathbox.py` | The polynomial task |
| `measure.py`, `evidence.py`, `telemetry.py`, `factorial.py` | Measures and the 004 audit |
| `studio.py`, `studio.html`, `archive.py` | Observer: live view, recording, loading and replay |
| `runtime.py`, `parallel.py`, `basalt.py` | Local model engines |
| `qualify004.py`, `bench004.py`, `audit_prompts.py` | Control qualification, benchmark, prompt token audit |
| `docs/`, `legacy/`, `tests/` | Protocols and Qwen4 setup, sequential 001, unit tests |
| `Sync-Agora4.ps1` | One-off Git reconciliation from publishing 004 |
| `runs/` | Private: session folders, `logs/`, `benchmark.json`, `_archive/` |

## Privacy

This repository is public. Never publish `runs/`, logs, model weights or `.agora-rule`. Git ignores them. Each session folder holds the rule in `config.json` and the full exchange in `events.jsonl`. Agents never receive the rule or any score.

## Tests

```powershell
python -m unittest
```

Run from the repository root. The tests need no GPU, model or server.
