#!/usr/bin/env bash
# Fetch research papers referenced by DESIGN.md into ./papers/.
# Idempotent: skips files already present. Papers are gitignored.
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p papers

# arxiv_id | short_name
# Keep in sync with DESIGN §3 (Building Blocks Reused) and reading_list §0 (2026 SOTA).
papers=(
  "2603.21362|adarubric"               # AdaRubric — rubric layer
  "2601.06487|arenarl"                 # ArenaRL — Seeded Single-Elim tournament
  "2601.07477|judgeflow"               # JudgeFlow — block-level blame
  "2601.19583|architecture-aware"      # Architecture-Aware eval metrics
  "2601.19793|caster"                  # CASTER — related work / model-scale router
  "2601.21557|mce"                     # Meta Context Engineering
  "2601.22208|sbc-stalled-biased"      # Stalled/Biased/Confused — 16 failure modes
  "2404.18796|poll"                    # PoLL — panel of LLM evaluators
  "2306.05685|mt-bench"                # MT-Bench — position-swap judge
  "2303.17651|self-refine"             # Self-Refine (forbidden on math)
  "2310.04408|recomp"                  # RECOMP — context compression (forbidden on multi-hop)
  "2203.11171|self-consistency"        # Self-Consistency (needs verifiable signal)
  "2305.14325|multi-agent-debate"      # Du et al. debate
  "2406.07496|textgrad"                # TextGrad — related work
  "2310.03714|dspy"                    # DSPy — related work
  "2309.03409|opro"                    # OPRO — related work
  "2406.10522|nyer-captions"           # NYer cartoon caption preferences (Agent 1 data)
)

fetched=0
skipped=0
for row in "${papers[@]}"; do
  arxiv_id="${row%%|*}"
  short="${row##*|}"
  out="papers/${arxiv_id}_${short}.pdf"
  if [[ -s "$out" ]]; then
    skipped=$((skipped+1))
    continue
  fi
  url="https://arxiv.org/pdf/${arxiv_id}.pdf"
  echo "[fetch] $short  <-  $url"
  curl -fsSL --retry 3 -o "$out" "$url" || {
    echo "[warn] failed $arxiv_id — skipping"
    rm -f "$out"
    continue
  }
  fetched=$((fetched+1))
done

echo "done. fetched=$fetched skipped=$skipped  dir=papers/"
ls -1sh papers/ | head -30
