# 003 · Explicit numerical verification

Path note: this file moved to docs/. Run every command from the repository root.

Does showing a computed discrepancy help a model correct its own polynomial? D1 supplied the first conflicting measurement beside each eligible expression. D2 replaces that suffix with a numerical check. For example, a toy proposal might appear as

```text
formula x+y | check (x,y,z)=(2,1,0) predicted 3, measured 5, absolute error 2: CONTRADICTED
```

The formula remains in its existing notebook entry. No extra query, symbolic suggestion, rejection or change to the instructions occurs. A valid but incorrect vote counts. The verifier uses the same restricted integer evaluator and first conflicting point in the same recipient-visible ordering. Sender and recipient retain direct messages. Private tests become public after simultaneous disclosure. Sealed votes never enter another prompt.

## Run locally

Use the [Windows setup](../README.md) and [002 protocol](EXPERIMENT-002.md). Run one live study at a time. The annotated snapshots are agora-001 (public sample), agora-002 and agora-002.1. Historical Boolean verify values map to OFF and IMPLICIT. D2 stores the string explicit.

```powershell
.\Agora2.ps1
.\Agora2.ps1 -Verify
.\Agora3.ps1
.\Agora3.ps1 -Replay latest
.\Stop-Agora2.ps1
```

D2 on port 8776 selects the earliest completed implicit D folder and follows its saved peer to D0. To pin D1 use `python studio.py --explicit --compare runs/<D1-folder> --open`. Both archives must exist with matching settings, observations and rule. Replays on 8777 read events without inference. The replay launcher reopens an existing session on the same port. Use the stop script between sessions. For a control without historical archives use `python studio.py --control linear --explicit --smoke` or substitute interaction. Official sessions live under runs/exp3-D-* and controls under runs/smoke3-D-*. Keep this directory private.

## Fixed design

Qwen3-8B Q6_K via CUDA llama.cpp b11721, four continuously batched slots of 6,144 tokens, Q8_0 K/V, Flash Attention, thinking off. Sampling stays at temperature 0.6, top-p 0.9 and top-k 20. The same seeds, rotating presentation, degree-four grammar and canonical seeded vote apply. Each agent receives 290 + 290 + 320 private tokens, three 250-token discussions and 350 final tokens with the original 220 first-attempt cap. Six tests each, four private and two shared. Repetition intervention remains off.

The local server formats and counts each D2 prompt including retries before generation. Overflow stops the session with a visible error. No silent clipping or budget adjustment. Preflight and reference counting add local overhead to inference-wave time. The server timing columns separate prefill and decode. Use `python audit_prompts.py runs/<D1-folder>` for tokenization only. The audit checks unchanged schemas, visible source IDs, row order and historical usage. On the reference histories 30 calls including retries rose from 28,215 to 30,705 inputs. Maximum D2 prompt was 2,198 with 3,596 spare after reserving 350. Actual trajectories can differ.

## Reading the evidence

Open Exact annotations for the suffixes. The blue strip prioritizes the last challenged own expression. Orange checks are computed by the observer. The full table links each source to the next submission. Empty optional proposals do not establish withdrawal. Explicit abstention, invalid output and contradictory final votes with no later turn are distinct. Agreement counts valid pairs in each wave, without carrying forward blank submissions. Event IDs give display order within simultaneous releases, not causal priority. Peer matches describe visible prior formulas contradicted by recipient evidence.

The report compares original scores and common rescoring on 64 inner and 64 outer cases excluding the union of observations including historical A/B/C. It separates individual accuracy, consensus, efficiency and resource samples. Earlier GPU peaks use sparse event samples. Missing values and zero denominators are unavailable. Annotation token overhead uses each run's own history against OFF. D1 overhead is reconstructed. A response can be associated with several earlier annotations. Outcome counts collapse retries, repeated exposures count duplicate recipient, canonical expression and input combinations. Turn ratios use only the last prior own expression when challenged and followed by a valid expression. A resolved point may leave other contradictions. Even fitting every observation does not establish exact recovery. These exploratory runs cannot establish significance or cause.

## Validation

Run `python -m unittest`. Control tests measured four-way content overlap in every wave, 9.032 s total for linear and 14.593 s for interaction. All 56 server input counts matched preflight. Token counts and server acceptance establish delivery, without demonstrating comprehension.
