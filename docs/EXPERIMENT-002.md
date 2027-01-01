# Agora 002 · Independent thought before collaboration

Path note: this file moved to docs/. Run every command from the repository root. The Experiment 001 launchers it uses moved to legacy/.

**Question.** How much of the diversity present before disclosure survives discussion? A single task and sample cannot identify the causal effect of communication. The most informative comparison here is within a run, from sealed preliminary reports to private final votes.

## Launch on Windows

Use the Python 3.12, model and Ubuntu WSL CUDA setup in [README](../README.md). The new server needs llama.cpp continuous batching, Q8 KV, structured output, per-token timings and slots. Only one engine should occupy VRAM. Keep the two servers local to a trusted machine.

```powershell
.\legacy\Stop-Agora.ps1          # if the 001 engine is still loaded
.\Agora2.ps1                     # D alone, localhost 8771, waits for START
.\Agora2.ps1 -Replay latest      # 8774, read-only, no inference
.\Stop-Agora2.ps1                # stop idle 002 observers and release the model
.\legacy\Agora.ps1               # original A/B/C
.\legacy\Agora.ps1 -Replay latest # original 001 replay
```

Replay accepts a saved session directory in place of latest. A running observer reopens its session. Stop before changing it. The live view follows the newest round. Pause waits for a barrier. Next skips a pending delay. Click a round to inspect it and Return to latest to follow live. Replay steps through complete releases, not reconstructed token animations. Only the observer sees all workspaces. Final answers and truth open after all four ballots return or fail.

After D, run `.\Agora2.ps1 -MatchedC -Compare runs\exp2-D-<session>` with the actual saved path. C2 on 8772 uses the same allocations, structured reports, sampling and sealed votes but permits sequential communication from the outset. It is an additional matched control. Historical C remains available unchanged. Run one arm at a time.

## 001 audit, public summary

The original collaborative ballot schema permitted an empty formula even though the final parser rejected it. Three scientists returned well-formed JSON with blank formulas on both attempts. The generic retry did not resolve the conflict. Engine records showed complete, short requests with ample context. The orchestrator recorded the six failures as three abstentions. There was one valid vote, insufficient for a consensus claim.

Repeated notes criticized a candidate. They were genuine separate replies. A shared transcript, homogeneous model and exhausted experiments are plausible contributors. No one mechanism is established. The 24 queries in each of A, B and C added 16, 9 and 11 distinct non-seed points respectively. Cross-notebook duplicates in B were invisible to peers. C ran out of queries before its last two rounds. Some verification claims contradicted measurements. The original revision metric counted only transitions between nonempty structured formulas by the same author. It missed withdrawals and changes expressed only in prose. The detailed trace, payloads and archive hashes remain local.

## Prespecified D protocol

- One Qwen3-8B Q6_K model, non-thinking mode, temperature 0.6, top-p 0.9, top-k 20. Eight original seed points evaluated from the local rule. No tools or filesystem access for scientists. Each request gets a fresh transcript projected from the completed ledger. Seed = 41017 + 100 × one-based wave + 2 × zero-based scientist + retry index.
- Four concurrent calls per wave. A worker can stream to the human only. All workers must return or fail before the observer records a release and the next prompt can be built. Presentation waits occur outside inference. Within a batch, prompt order rotates one position per wave for all recipients. Chronology across waves is preserved. Rotation reduces a fixed last-speaker effect but cannot eliminate positional effects.
- Private rounds allow two tests and 290 generated tokens each, then a 320-token preliminary report. This totals four tests and 900 tokens per scientist. The disclosure includes measurements, proposed formula, note, self-reported contradictions and confidence. Earlier private drafts remain private. Canonical groups and observed conflicts are visible to the human. The model sees only self-reported checks by default.
- Three discussion rounds have 250 tokens each and allow 1, 1 and 0 tests. Broadcasts reach everyone. Direct notes, associated formulas and tests stay between sender and recipient. Each prompt includes the same public snapshot and the recipient's private state. Notes are limited to 380 characters per entry in future prompts. Raw outputs persist locally.
- Final reconsideration has 350 tokens per scientist, initially capped at 220 to leave retry room. The scientist supplies an expression or literal ABSTAIN, a justification, a change flag and supporting evidence. One retry per malformed action if at least 96 tokens remain. Rejected actions do not execute tests. The original decoder validates the polynomial and triples. No replacement of failed ballots. Failed network requests forfeit the allocated attempt, with unknown usage separately bounded. Timeout is 90 seconds of socket inactivity. No unused allowance moves between phases.
- Automatic correction is off. Query ceiling 24, generated ceiling 8,000. Sampling settings and the rule match 001. Differences include per-agent allocations, new ballot schema, synchronization, context projection, cache precision and concurrency. The improved form and retry guidance are potential confounds. C2 shares these changes apart from sequential early communication and ordering.
- Symbolic plurality groups exact coefficient maps. Resolve tied groups uniformly with seed 1807 before scoring. A sole valid vote is labeled explicitly. Consensus requires four equivalent valid votes. Compare individuals and aggregate on the same 128 points, 64 inside the seed coordinate bounds and 64 outside the allowed query range. Exclude all observed points across the included runs. Historical A/B/C come from the earliest complete matching 001 archive. Keep published original scores separate from common rescoring. Use -Compare to include the saved arm when running the next one.
- Pair agreement uses valid pairs only. Compare the number of valid submissions too. Repetition counts exact nonempty discussion notes beyond their first occurrence. Simultaneous duplicates cannot imply copying. Redundancy includes seed repeats. Conflicts check available observations and tests returned on the turn. Possible unsupported verification uses phrase matching and pre-request evidence, so read the cited notes. Peer matches require an earlier accessible equivalent expression before adoption. They do not prove influence. Discussion token totals describe phase cost, including repeated context. They are not a causal estimate of extra cost.

## Reproduction and optional changes

```powershell
python -m unittest -v
python parallel.py
python studio.py --control linear --smoke
python studio.py --control interaction --smoke
python studio.py --control interaction --open
python studio.py --arm D --verify --discourage-repeat --scale 2 --degree 3 --open
```

The last command shows independent opt-ins. Verification adds observed counterexamples to prompts, repetition guidance adds a visible duplicate count, scale doubles token caps, and degree restricts accepted polynomials (1–4). Set AGORA_MODEL to another compatible local GGUF filename before cold startup. Check the chat template, context, throughput and memory again after model changes. Keep an appropriate private .agora-rule for any new task. Smoke mode requires a separate control. Saved config, JSONL and Markdown go under ignored runs/smoke2-* or runs/exp2-*. Never publish those files. GPU scheduling can change token selection even at fixed seeds. Deterministic tests check that delays do not change prompt construction, budgets or scoring.

## Measured concurrency

RTX 5060 Ti 16 GB, llama.cpp b11721 CUDA, four isolated slots, 24,576 total context (6,144 per slot), Flash Attention, Q8_0 K/V, continuous batching. Synchronized 160-token requests, 403–465 prompt tokens, first pass with at most five cached tokens. Aggregate includes prefill. Per-stream decode and prompt rates are server timings. First token and last content use client monotonic timestamps. Peaks are sampled whole-machine usage, including other workloads.

|Requests|Aggregate tok/s|Decode tok/s each|Prompt tok/s each|First token s|Finish s|All streaming s|Peak VRAM MiB|Used RAM GiB|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|1|46.3|45.4|1840|0.219|3.453|3.234|15119|26.32|
|2|83.2|44.1|791–873|0.516|3.844|3.328|15110|26.36|
|4|142.7|40.6|487–564|0.859–0.875|4.484|3.609|15116|26.44|

The slots endpoint showed 1, 2 and 4 busy slots respectively. A second pass with per-token telemetry, cached prompts and higher system memory use measured 23.1, 47.1 and 89.6 aggregate tokens/s. Four streams overlapped for 6.891 seconds with 15,430 MiB VRAM and 30.36 GiB RAM in use. These are exploratory timings, not guaranteed rates. Review runs/parallel-bench.json for individual samples. Long prompts and competing GPU workloads may slow the observer.

## Code map

- parallel.py starts and benchmarks the engine. runtime.py streams local replies for both experiments.
- protocol.py projects context, validates actions, enforces limits and releases complete waves.
- measure.py groups votes and scores held-out predictions after the final barrier.
- studio.py records sessions and serves studio.html. The browser has no endpoint for sending messages to scientists.

## D with numerical verification

Run `./Agora2.ps1 -Verify` (port 8775, manual START). It selects the first completed local D by timestamp. Use `-Compare runs/<baseline-directory>` to pin it. Use `./Agora2.ps1 -Replay runs/<session>` for offline review. Close a previous observer on the same port before changing sessions.

Only verify changes in the protocol. The saved peer is used after voting for evaluation. Startup compares recorded settings, sampling, model, intended engine flags, build, seed policy, plan, task and historical source. A running engine's launch flags are not independently attested by its model name. Keep the same server. No correction to the retry policy.

The prompt builder appends the first disagreeing visible row to each visible, contradicted notebook entry. Exact integer evaluation uses the canonical polynomial. There is no fitting, automatic query or held-out access. The blue strip shows one such entry, preferring the latest own example. The prediction is computed for the observer only. The prompt receives just the appended measurement. Expand the counterexample table for every completed exposure. Orange checks at submission are observer diagnostics. A discrepancy on a final vote has no later opportunity for feedback.

Each response is compared with each annotated source formula, including repeated historical entries. Counts therefore weight repeated proposals. A different expression can already have been in use. Check the symbolic revision marker separately. Consistency uses the recipient's pre-turn rows. An empty optional field alone cannot establish withdrawal. Explicit abstentions and invalid replies stay separate. These are associations, never evidence of intent. Consistency does not prove recovery. The common 128 cases exclude both arms' observations and historical inputs. Original scores stay separate. One pair is exploratory.

### First D audit

Sage's final attempt and retry exhausted 220 and 130 tokens. JSON ended inside evidence and then after a comma. Both fragments contained an admissible polynomial. Neither was a ballot. The parser correctly rejected both. Finish reasons were unavailable historically and are now captured when supplied. A future short-evidence retry would be a separate intervention.

All seven waves had four overlapping streamed responses on four distinct server slots. Four-way seconds were 5.609, 3.718, 3.859, 5.437, 5.265, 2.047 and 8.125. That covers 42.4% of summed first-to-last content windows including the solo retry. The benchmark used balanced 160-token outputs and short prompts. In D, prompt sizes grew, decode rates varied, and uneven lengths left idle slots. The 32.12 aggregate tokens/s includes prefill and retry but excludes presentation gaps. System-wide samples cannot attribute load to a particular process.

The report lists each attempt including retry, content span, server prefill and decode, context tokens, and estimated completion-to-release wait. Server durations overlap across slots. Client content arrivals approximate decoding and include transport effects. Resource peaks are sampled about once per second in new runs and at event boundaries historically. Unknown request usage stays unverified. The timeline uses a separate scale per wave.
