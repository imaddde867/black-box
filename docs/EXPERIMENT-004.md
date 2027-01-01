# Agora 004 · Model and reasoning

Path note: this file moved to docs/. Run every command from the repository root.

Exploratory design. Both runtime adapters are implemented. Qwen4 requires session qualification. No official 004 results are included. Historical 003 remains independent. A fresh A run is required.

| Arm | Checkpoint | Backend | Mode | Status |
|---|---|---|---|---|
| A | Qwen3-8B Q6_K | llama.cpp b11721-ff5a23376 | direct | control tested |
| B | same | same | thinking | control tested |
| C | Qwen4-35B-A3B NVFP4 pack | Basalt | none | qualified with two workers |
| D | same | same | high with bounded reasoning | qualified with two workers |

## Reproduce locally

Use the existing Windows Python 3.12 and WSL2 CUDA setup in [README](../README.md). Place the same GGUF at the repository root. The private rule and matching completed 003 archive are required for official mode. Controls work separately. Never publish runs, logs, weights or the private rule. Keep other model clients idle.

```powershell
python -m unittest discover
python studio.py --four A --control linear --smoke
python studio.py --four B --control linear --smoke
python studio.py --four A --control interaction --smoke
python studio.py --four B --control interaction --smoke
# Pass the linear A directory printed above
python bench004.py $linearDirectory
python studio.py --four A --open
```

The loopback observer on port 8784 waits for START. Choose A/B on llama.cpp or C/D on the qualified Basalt server. After A, Prepare next configuration clears the displayed ledger and waits for another START. Pause takes effect at a barrier. Inspect released waves with the timeline. Failed sessions can be inspected on disk and relaunched. Do not retry selectively based on accuracy. Record failed trials. Switch families with Agora4.ps1.

```powershell
# Offline, port 8785. Substitute B or a saved directory as needed
python studio.py --four A --replay latest --open
# Compare completed official run directories after both finish
python factorial.py $aDirectory $bDirectory
# Stop an idle live observer. Ctrl+C also stops a foreground observer or replay
$url = 'http://127.0.0.1:8784'
Invoke-RestMethod "$url/shutdown" -Method Post -Headers @{Origin=$url}
```

The existing inference service is separate. Only after all studies are idle, use .\Stop-Agora2.ps1 to stop the legacy observers and their local four-slot engine. Never launch Basalt alongside it.

## Frozen protocol and architecture

The private archive check runs before admission. Only the original seed measurements and the run's ledger reach protocol.prompt. Experiment 003's Settings with explicit verification, no repetition intervention and degree four are reused. The only protocol parameter change is scale 3. Atlas, Nova, Orion and Sage work from one immutable snapshot per wave. The coordinator commits in original order after all workers return. No reasoning text enters the ledger. Notes retain 003's existing 380-character prompt excerpt rule. No additional context trimming. Reconstructed all 30 private 003 requests including retries, matching feedback and 30,819 direct prompt tokens. Longest direct/thinking inputs were 2,186/2,182. This audit used template rendering and tokenization only.

| Stage | Tokens per scientist | Queries per scientist |
|---|---:|---:|
| Private twice | 870 each | 2 each |
| Disclosure proposal | 960 | 0 |
| Discussion three times | 750 each | 1, 1, 0 |
| Sealed vote | 1,050 | 0 |

6,000 per scientist, 24,000 total, 24 tests. First ballot capped at 660. Up to one retry within remaining wave allowance if at least 96 tokens remain. Unknown usage charges the attempted cap and disqualifies comparison. Early finishes leave unused tokens. Both scales tested on identical long vote histories. All 14 responses at each scale passed parsing and mode checks. The higher scale increased four-stream thinking overlap time from 10.34 to 14.94 seconds without improving completion reliability in this sample. Freeze the lower ceiling before official data collection.

For A/B, parallel.py renders and tokenizes each request before admission against 6,144 per slot. The four-slot configuration uses Q8_0 KV, flash attention and 24,576 total context. runtime.py sets enable_thinking per request and reasoning_budget_tokens to zero or max(1, cap minus 256) to leave answer space. JSON schema remains active. Presence of separate reasoning deltas was verified in B and absence in A, even with the legacy server default off. Temperature 0.6, top_p 0.9, top_k 20 and the original wave, agent and attempt seed schedule are fixed. Prompt caching is requested off. Different parallel scheduling can still change samples.

Stream timing includes the first reasoning or visible delta. Hidden content is separately retokenized in memory then discarded. The server provided total completion usage without an exact reasoning split. Estimated counts omit markers and can differ at token boundaries. Slots are sampled independently of arrival intervals. Prefill duration is available from completed timings. Live per-agent prefill cannot be inferred reliably from slot counters. Energy integrates sampled whole-GPU power between samples including any presentation delays. No whole-system energy, reliable page-in counters or independently confirmed layer-placement split.

## Measured controls on RTX 5060 Ti 16 GB

Windows, 32 GB RAM, local CUDA service. One trial per cell. Seconds exclude presentation delay. Invalid attempts include polynomial rejection even when JSON parses. All four final votes were valid on each control. No output length stops.

| Control | Arm | Input | Generated | Reasoning est. | Visible est. | Seconds | Invalid attempts | GPU Wh approx. |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Linear | A | 22021 | 2294 | 0 | 2265 | 28.92 | 1/29 | — |
| Linear | B | 22597 | 17466 | 14989 | 2337 | 108.92 | 0/28 | — |
| Interaction | A | 32915 | 3462 | 0 | 3431 | 36.80 | 4/31 | 1.63 |
| Interaction | B | 36053 | 18684 | 15244 | 3296 | 120.97 | 0/28 | 5.77 |

All 28 waves showed four-way stream overlap. Maximum sampled VRAM 10,081 MiB and RAM 21.57 GiB. Allow roughly 47–55 seconds A and 127–139 seconds B at three seconds between waves, before manual pauses. Harder tasks and retries may take longer.

Long linear-control final prompts with explicit verification, including a challenged ballot. Rates are tokens/s. Agent and prompt rates and TTFT are arithmetic means. Overlap is the intersection of all first-to-last arrival spans. Maximum server-active slots matched requested concurrency in every cell. Minimum available RAM across probes 10.59 GiB.

| Scale | Mode | Slots | Aggregate | Agent | Prompt | TTFT s | Overlap s |
|---|---|---:|---:|---:|---:|---:|---:|
| 3 | Direct | 1 |45.8|45.8|2717|0.50|—|
| 3 | Direct | 2 |40.1|20.2|1593|0.90|3.86|
| 3 | Direct | 4 |93.0|24.1|1541|1.70|1.77|
| 3 | Thinking | 1 |53.9|53.9|2697|0.83|—|
| 3 | Thinking | 2 |47.1|23.6|1580|1.15|20.20|
| 3 | Thinking | 4 |159.5|40.2|1520|2.15|10.34|
| 4 | Direct | 1 |40.7|40.7|2699|0.81|—|
| 4 | Direct | 2 |40.6|20.5|1606|0.83|3.86|
| 4 | Direct | 4 |93.3|24.2|1517|1.68|1.78|
| 4 | Thinking | 1 |56.7|56.7|2721|0.53|—|
| 4 | Thinking | 2 |47.6|23.9|1600|1.15|29.01|
| 4 | Thinking | 4 |164.7|42.1|1529|2.02|14.94|

## Admission and replay

[Windows setup, control benchmarks and Qwen4 qualification](BASALT.md) describe the two backends. C and D require proof from both control modes for the exact live server session. Switching workers or reserve between paired Basalt arms invalidates the paired comparison. Four logical scientists always commit at a common barrier even if a smaller scheduler is necessary.

The earlier verification flag only checked mode and accounting evidence. It could pass a fully truncated run. The new audit reconstructs the frozen configuration, seeds, token limits, input counts, seven releases, four ordered scientists and retry outcomes. An unresolved length stop, transport failure, missing usage, wrong mode or unfinished protocol excludes the run. Completed but rejected actions, wrong hypotheses, invalid ballots and explicit abstentions remain scientific outcomes. A successful retry preserves its predecessor and both charges. A run may be eligible but have no score. Replay recomputes these fields in memory and the comparison command checks the event stream again. Historical files and original scores are unchanged.

## Interpretation

factorial.py preserves original group rows and recomputes group and individual scores on 128 common points excluding all included observations. Report B−A, D−C, C−A, D−B and (D−C)−(B−A). Missing arms remain unavailable. Read the original report for diversity, corrections, contradicted matches, order and consensus. Suspect claims are heuristic. Matching a peer does not establish influence. Backend, dense versus MoE architecture, precision, template, tokenizer and scheduling confound cross-family comparisons. Equal ceilings do not equal compute. Treat the first campaign as descriptive only.


## Completion plan, recorded before A and B

Retain the first official C. Exclude the first official D from primary contrasts and report it alongside the replacement regardless of the replacement outcome. D had 19,859 generated tokens including 14,406 reported reasoning tokens, 125.391 inference seconds, 21 revisions and four valid ballots. One unresolved request excludes it despite the ballots.

Offline replay showed that Atlas used division in private wave two. The integer grammar excludes division. Its 109-token retry ended inside the formula string at the generation ceiling. Sage supplied a 122-character cubic in the first discussion round. The existing 120-character input limit runs before expression parsing. Only 59 tokens remained, below the retry minimum of 96. This completed rejection is distinct from the unfinished Atlas response. No answers, rules or scores were altered.

Use `.\Agora4.ps1 Finish` under the runtime owner's Windows account. Inspect A, prepare B, then prepare the single D rerun using the observer buttons. Each requires manual START. Five-second presentation delay is adjustable. The D handoff only accepts the original two workers and 700 MiB reserve, with fresh control qualification. If that handoff fails before an official attempt, use `.\Agora4.ps1 RerunD`. The completion launcher checks counts before START. Keep every attempt, including interruptions. Never replace a failed replacement. Compare eligible archives only with factorial.py, retaining their original scores and using common points excluding all included observations. Describe individual change without assuming discussion caused it.
