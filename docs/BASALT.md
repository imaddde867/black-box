# Windows inference for Agora 004

This covers the launcher, the Qwen4 engine and the control benchmarks for [Experiment 004](EXPERIMENT-004.md), which asks how the same four-scientist exchange changes with the model and its reasoning mode. What the scientists see and when is described in the [README](../README.md). Run every command from the repository root.

Use a normal PowerShell terminal in the project directory. Keep other GPU clients idle. The observer never sends START. Installation uses the current user's local application data and requires uv, curl.exe, Python 3.12, an existing NVIDIA driver and CUDA 13 cuBLAS. No driver, pagefile, WSL or security policy edits.

```powershell
.\Agora4.ps1 Check
.\Agora4.ps1 Install
.\Agora4.ps1 Staged C -MaxWorkers 2
# After inspection, select D in the same observer. Each run needs a fresh click.
# From a second terminal when idle, switch to A or B
.\Agora4.ps1 Qwen3 A
.\Agora4.ps1 Replay A
.\Agora4.ps1 Stop
```

`Qwen4 C` combines installation and qualification. `Staged C` uses installed files offline, rechecks hashes and starts a fresh qualification. Use `-MaxWorkers 2` or `-MaxWorkers 1` for constrained hardware. Use the same width and reserve for C and D. The live observer uses loopback 8784. Replay uses 8785, defaults to the latest official directory for that arm and also accepts `-Replay runs\<folder>`. Close replay with Ctrl+C. Stop refuses a busy lab. If a previous WSL server cannot be managed by the caller, run the launcher from the same Windows account that owns Ubuntu-24.04.

The optional `Sync-Agora4.ps1` is specifically for the original Experiment 003 working checkout. Run only after publication. It fetches refs, requires exact normalized blob matches and no staged changes, attaches the published branch, fast-forwards main and creates an annotated agora-003 at the PR #2 merge if absent. It never replaces a tag or checks out files over edits.

## Windows accounts and access

If the desktop sandbox has its own Windows login, start the engines from a normal terminal belonging to the owner of the existing Ubuntu-24.04 distribution. After the Windows installation is present and any older transfer has exited, run `.\Agora4.ps1 Connect C`. The command checks Ubuntu, stages a digest-checked copy of the release encoder under ignored runs/, resumes a direct curl .part file if needed, verifies the pack and enters the same qualification path as Staged. It leaves Hub cache files untouched. An in-progress download must finish or exit before Connect. The server and observer remain on loopback. The other account can inspect service responses without general access to the owner's profile or Ubuntu shell. Run Stop and Qwen3 from the same owner terminal. No shared login, firewall change or distribution re-registration is required.

For optional single-worker tuning after a Qwen3 interaction control is available, use `.\Agora4.ps1 Sweep`. It tests two reserves, FP16 versus INT8 KV and DFlash 2 at window eight. Probe results cannot unlock an official run.

## Software and storage

* [Stable native Windows v0.11.0](https://github.com/jesdga95/basalt/releases/tag/v0.11.0), source 14a54d7236. Archive SHA-256 `9858b53058cb57808cb44b49049cc90360767dee3efe430eceeefa06fdb1db65`, executable `f9607dbf2e8f905bdaba8405bfe109c1b00009e17519738dc77a17f850c22fb6`. The installer verifies the release digest and runs frozen uv sync and doctor. The Windows text checks passed on RTX 5060 Ti SM 12.0, driver 621.47, CUDA toolkit 13.3 and cuBLAS 13.6. FFmpeg is optional for text.
* [Maintainer pack](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt) from [Qwen BF16](https://huggingface.co/Qwen/Qwen4-35B-A3B). File `Qwen4-35B-A3B-NVFP4.basalt`, about 34.4 GB. Expected SHA-256 `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0`. The Hub client can reuse partial downloads. Files stay under `%LOCALAPPDATA%\Agora\basalt`. No alternative fine-tune or lower precision fallback.
* [Pack layout](https://github.com/jesdga95/basalt/blob/v0.11.0/docs/models/qwen4-35b-a3b.md) combines NVFP4 experts, int8 dense projections, mixed auxiliary formats and an IQ4_NL n-gram table. Direct SSD reads keep that table out of the RAM budget. Remaining experts use host memory and transfer over PCIe. The 16 GB limit applies to resident allocations. The pack includes MTP and DFlash 2. Speculation is disabled for controlled trials.
* Native Windows avoids the WSL guest memory cap. The existing GGUF stays on its original WSL llama.cpp path. The [5070 Ti report](https://www.reddit.com/r/LocalLLM/comments/1yq1v34/finally_decided_to_spend_time_setting_up_a_local/) and [earlier Windows issue](https://github.com/jesdga95/basalt/issues/1806) are external context only.

## Admission

The generated local v2 config binds 127.0.0.1 port 18464, one named model, 8,192 context, int8 KV and no prefix or conversation cache. The installation changes only the dedicated copy's web monitor retention from 100 conversations to zero. A nonzero monitor capacity blocks the session. Do not enable debug request logging. Private run data and runtime logs stay under ignored runs/. Never upload these directories.

The adapter checks the release encoder digest, rendered template, special-token boundaries, input capacity and usage. C requests none and zero reasoning budget. D requests high with bare wrap-up. See the cap-specific allocation below. Both request schema-constrained answers. Mode requires agreement of streamed reasoning presence and reported reasoning counts. Text is discarded in memory. Reported completion totals already include reasoning. Visible text is retokenized separately and can omit control markers. Seeds and sampling are requested identically. Different samplers need not produce identical draws.

The launcher tries four workers first, then two and one. Each tries 700 and 1,200 MiB reserves. A failed trial alone cannot establish memory pressure. Check the actual error. A new process must pass two full independent control tasks per mode, offline audit, repeated private and challenged ballot batches and observed overlap before it can admit official runs. The proof is tied to process and settings. The scheduler always uses a four-agent snapshot and release barrier. Fewer workers add queue latency and can change batching. A JSON object with the correct fields can still contain an invalid polynomial. Report both outcomes.

## RTX 5060 Ti measurements

Qwen3 was already warm. Fresh interaction controls with four active slots each took 36.359 s (A, 33,099 input, 3,074 generated, 0 reasoning, about 3,045 visible, 1.60 GPU Wh) and 123.516 s (B, 34,418 input, 18,733 generated, about 15,511 reasoning and 3,077 visible, 5.96 GPU Wh). Both completed 29 calls, one recovered rejection each, zero length stops or invalid ballots. B had one abstention. Sample peaks were 10,617 MiB VRAM and 22.46 GiB system memory.

Two repetitions per cell on the interaction control. Aggregate range includes prefill. Per-agent decode and prompt rates are server means in tokens/s. First delta, first visible delta and elapsed times are means in seconds. Overlap is the minimum common arrival span. Slots reached requested width in every cell. R/V sums are retokenized estimates. All 56 requests stopped normally with expected mode. Acceptance includes mathematical parsing.

|Prompt|Arm|Width|Aggregate|Agent|Prompt/s|First|Visible|Elapsed|Overlap|Accepted|R/V|VRAM MiB|RAM GiB|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Private|A|1|39.09-40.16|56.79|2774.11|0.83|0.83|2.3|-|2/2|0/180|10139|21.65|
|Private|A|2|94.6-101.38|52.06|1979.92|0.17|0.17|1.88|1.36|2/4|0/364|10139|21.66|
|Private|A|4|142.5-160.78|46.56|711.4|0.38|0.38|2.62|1.66|4/8|0/782|10139|21.65|
|Private|B|1|59.45-60.84|56.07|2694.83|0.14|10.27|11.52|-|2/2|1226/150|10230|21.7|
|Private|B|2|110.56-112.24|52.72|1424.25|0.24|10.99|13.2|12.61|4/4|2452/470|10350|21.64|
|Private|B|4|187.17-187.48|46.0|684.15|0.53|12.62|15.43|13.64|8/8|4904/837|10404|21.8|
|Vote|A|1|39.32-42.19|53.96|2728.73|1.1|1.1|3.56|-|2/2|0/288|10166|21.78|
|Vote|A|2|60.52-62.12|46.9|1695.59|1.8|1.8|5.38|2.76|4/4|0/656|10292|21.78|
|Vote|A|4|68.13-70.47|28.87|1584.53|2.95|2.95|8.8|2.59|8/8|0/1212|10104|21.57|
|Vote|B|1|50.12-50.25|52.37|2755.81|1.36|8.51|11.44|-|2/2|806/332|10128|21.35|
|Vote|B|2|85.9-91.28|47.8|1708.99|1.91|9.65|12.54|10.42|4/4|1612/588|10128|21.41|
|Vote|B|4|131.75-134.2|37.96|1538.12|3.56|12.83|16.12|11.62|8/8|3224/1022|10247|21.18|

## Qwen4 qualification on 29 December 2026

Native Windows v0.11.0 verified the specified pack on one 5060 Ti. Reproduce the qualified configuration using Staged C -MaxWorkers 2. Cold launch to health took 26.10 s. Use two workers for both arms, 700 MiB reserve, automatic expert placement, SSD table, INT8 KV, 8192 per slot and speculation off. The two-worker schedule still releases all four scientists together.

Four active generations were observed. Four-worker interaction controls took 31.52 and 28.67 s direct. Thinking with 256 answer tokens left one unresolved truncation after two recoveries. A 384-token reserve recovered its one truncation but missed the stricter zero-truncation qualification criterion. Automatic fallback changed worker count before the next test. Four workers have not been retested with the final allocation. This is not evidence of a two-slot hardware limit. Earlier interrupted controls are excluded. One previous session spilled 7.1 GiB of experts to SSD and logged low system commit. The cause of cancellation is unknown.

Before official runs, D now requests 180 reasoning tokens at cap 660 and 70 at cap 390, reserving 480 and 320 respectively. Other caps use max(1, cap minus 256). These are request limits by cap, including any coincident retry caps. The server may count a closing marker. The ceiling, query policy, prompts, attempts and individual phase totals remain frozen. Qwen3 retains its original 256 reserve. This allocation difference and worker count confound cross-family comparisons. Record both. The reserve was calibrated on controls and does not guarantee completion.

|Control|Arm|Input|Generated|Reasoning reported|Visible est.|Inference s|GPU Wh|
|---|---|---:|---:|---:|---:|---:|---:|
|Interaction|C|41259|4470|0|4442|36.31|1.25|
|Interaction|D|43414|19040|14404|4607|128.97|4.60|
|Linear|C|27319|3348|0|3320|30.62|0.95|
|Linear|D|32110|17503|13699|3769|116.70|4.14|

112 completed calls, no parser rejection, invalid ballot or truncation. Peak control VRAM 15273 MiB and system RAM 21.07 GiB. Qualification samples reached 10.72 GiB GPU expert allocation, 8.17 GiB host experts and 10.28 GiB Basalt working set. Last cumulative counters showed 98.4% GPU lookups and no SSD expert lookups. Device-wide PCIe receive peaked at 22296030 KB/s. Sampled Windows page inputs peaked at 2082/s, outputs at zero. File-backed reads also count as page inputs.

Warm batches repeated twice. All 24 responses passed. Rates are tokens/s. Agent and prompt columns divide server counter deltas by corresponding decode and prompt seconds. Times are mean seconds except minimum two-stream overlap. R/V sums reported reasoning and estimated visible counts.

|Prompt|Arm|Width|Aggregate|Agent|Prompt/s|First|Visible|Elapsed|Overlap|R/V|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Private|C|1|88.83-92.90|116.77|1210|0.24|0.24|1.16|-|0/210|
|Private|C|2|139.55-148.25|92.02|1329|0.33|0.33|1.73|1.05|0/496|
|Private|D|1|106.61-107.14|116.52|1402|0.22|5.80|6.58|-|1230/174|
|Private|D|2|170.73|96.04|1288|0.36|7.20|9.01|8.23|2460/612|
|Vote|C|1|90.76-92.95|115.19|5137|0.49|0.49|2.51|-|0/459|
|Vote|C|2|130.38-141.47|88.01|5340|0.72|0.72|3.52|2.11|0/956|
|Vote|D|1|92.90-94.78|115.62|5069|0.50|2.54|5.24|-|362/620|
|Vote|D|2|121.43-130.80|87.86|5220|0.73|3.52|6.16|4.34|724/824|
