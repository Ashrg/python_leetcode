# 🎣 Mini-HL 3D Pro — Heuristic Learning in a 4-Axis 3D Physical Fishing Simulator

> **Zero Gradients. Zero GPU. Zero Neural Network Weights.**
> A clean, reproducible **Heuristic Learning (HL)** benchmark inspired by Jiayi Weng's [`learning-beyond-gradients`](https://github.com/Trinkle23897/learning-beyond-gradients), where a blind Coding Agent evolves a **24-line pure-Python 4-axis physics controller** from raw trajectory feedback — achieving **80% unseen-fish generalization (`16/20` Holdout)** and even **exposing a genuine physics engine bug** during evolution.

---

## ✨ Highlights

- **🧠 Pure Code Evolution (Heuristic Learning)**: Instead of training millions of neural network weights with RL gradients, an LLM Coding Agent reads compressed failure-trajectory summaries, hypothesizes physical laws, edits `policy_workspace/policy.py`, and evolves a human-readable, microsecond-latency CPU controller.
- **🛡️ Anti-Bloat & Forced-Simplification Ledger**: Enforces hard episode budgets (`300` casts), AST node & branch caps (`MAX_AST_NODES = 460`, `MAX_BRANCHES = 26`), minimum score-improvement gating (`+1.00`) to reject noisy bloat, and mandatory `SIMPLIFY` passes after breakthroughs.
- **🌊 Professional 4-Axis 3D Fishing Physics (`v2 Pro`)**: Continuous control over `(reel_force, drag_setting, rod_yaw, rod_pitch)` across 4 hidden fish species (`BASS`, `CARP`, `PIKE`, `TROUT`), 6 hidden behavioral states (`CRUISE`, `BURST`, `JUMP`, `DIVE_REEF`, `CHARGE`, `TIRED`), star-drag clutch slip, parabolic rod shock damping, line abrasion, hook-hold integrity, sloping 3D lakebed, twin rocky reefs, lateral water currents, and 1-frame tactile tension lag.
- **🎮 Interactive 3D Web Visualizer (WebGL + Software-3D Fallback)**: Real-time 3D lakebed, reef danger zones, animated fish & bending rod, 3D velocity/pull vectors, dual Yaw/Pitch gauges, and live `trials.jsonl` ledger sync. Includes a **100% static GitHub Pages demo** in [`docs/`](docs/).
- **🐛 Real HL Discovery**: Just like the original EnvPool/Atari HL story, inspecting why the blind agent stalled on `Seed 9` uncovered a genuine **"ghost slack-slip" physics bug** in the simulator!

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    A["policy_workspace/policy.py\n(Editable Pure-Python Controller)"] -->|Load & AST Check| B["Deterministic 3D Evaluator\n10 DEV Fish (Seeds 0..9)"]
    B -->|1-Line Failure & Trajectory Summary| C["Blind Coding Agent\n(Antigravity / DeepSeek / WorkBuddy)"]
    C -->|ITERATE or SIMPLIFY| A
    B -->|Score + AST Gate| D["Ledger (results/trials.jsonl)\nAccept / Rollback + Snapshots"]
    D -->|Budget Exhausted| E["Locked Holdout Audit\n20 Unseen Fish (Seeds 100..119)"]
    D -->|Live Sync| F["3D Web Visualizer\n(Three.js + Canvas 2D 3D)"]
```

---

## 📊 Blind Benchmark Results (`v2 Pro` · 300-Episode Budget)

All agents operated **strictly blind**: zero access to `harness/fishing_env.py` source code, zero prior memory, only allowed to inspect `policy_workspace/policy.py` and the text diagnosis printed by `orchestrator.py`.

| Policy / Blind Agent | DEV Mean (10 Fish) | DEV Landed | Holdout Mean (20 Unseen) | Holdout Landed | Code Size (AST) | Key Control Discovery |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Trial #0 Baseline** (`0.45, 0.65, 0, 0.3`) | `-53.99` | `0 / 10` | `-49.42` | `0 / 20` | 15 lines (`63`) | Fixed medium reel; breaks, snags reefs, throws hooks |
| **v1 Champion (`+122.99` in v1)** *(2-axis)* | `-14.19` | `2 / 10` | — | — | — | Crushed by v2 reefs, airborne jumps & star-drag physics |
| **1-Shot Human `Pro_Master`** *(reference)* | `+64.18` | `6 / 10` | `+70.02` | `13 / 20` | — | Hand-tuned domain heuristics without iterative traces |
| **DeepSeek V4.1 Flash** *(WorkBuddy, 300 ep)* | `+96.34` | `8 / 10` | `+76.31` | `13 / 20` | 38 lines (`319`) | Completely stateless (`reset: pass`); strong reactive thresholds |
| **🏆 Antigravity Trial #15** *(Blind Subagent, 300 ep)* | **`+114.82`** | **`9 / 10`** | **`+96.71`** | **`16 / 20`** | **24 lines (`344`)** | **1-frame tension lookahead + pre-jump rod bow + PD reef steering + `0/20` hook thrown** |

> *Note: Scores above are evaluated on the post-bugfix physics engine. Pre-bugfix blind runs scored `+95.98` DEV / `+72.95` Holdout (DeepSeek V4.1 Flash) and `+115.04` DEV / `+96.72` Holdout (Antigravity Trial #15).*

### 🏆 What the 24-Line Champion Discovered Blindly (`benchmarks/antigravity_trial15.py`)

Without ever seeing a single line of the physics engine, the blind agent deduced four domain-expert angling principles purely from trajectory numbers:
1. **1-Frame Tactile Tension Lookahead**: `tp = ten + 0.85 * dt` — compensates for the simulator's hidden 1-frame tension sensor lag.
2. **Pre-Jump "Bow to the King"**: `pitch = -0.95 if (fy > -0.15 or (fy > -0.5 and dy > 0.05))` — detects rising fish (`dy > 0.05`) *before* they breach the surface and drops the rod tip to counter rod-pitch inertia.
3. **Predictive PD Reef Steering**: `yaw = clip(-0.35 * fx - 5.0 * dx, -1.0, 1.0)` — steers away from reefs using lateral velocity (`dx`) before the fish reaches the rock boundary.
4. **Shore-Charge Slack Recovery**: `reel_boost = max(0.0, -3.0 * dz)` — spikes reeling speed whenever a fish charges toward shore (`dz < 0`) to prevent slack-line hook throws (`0 / 20` thrown on Holdout!).

---

## 🐛 Case Study: How HL Exposed a Real Physics Engine Bug

During the 300-episode blind run, Antigravity reached `+115.04` (`9/10` landed) by Trial #15 — then spent 14 consecutive trials unable to conquer `Seed 9` (`PIKE`, `hook_thrown`). Auditing `Seed 9`'s trace revealed an impossible physical state:

```text
t=082..087 | dist_to_tip = 20.3 m | line_length = 21.8 m (1.5 m SLACK!) | tension = 0.02
           | YET drag_slip_rate = 8.0 m/s (spool kept paying out slack line & blocked reeling!)
```

**Root cause** in [`harness/fishing_env.py`](harness/fishing_env.py): `if raw_pull_load > drag_threshold:` did not check whether the line was actually taut (`dist_to_tip - self.line_length > -0.18`). A fast fish sprinting away on momentarily slack line triggered a **"ghost slack-slip infinite loop"**. Fixing that 1 condition eliminated the phantom `hook_thrown` and immediately lifted DeepSeek V4.1 Flash's Holdout score from `+72.95` to `+76.31` (`0` line breaks).

---

## 🌐 Interactive 3D Online Demo (GitHub Pages)

This repository includes a **zero-backend static 3D showcase** under [`docs/`](docs/):
- Compare **Trial #0 Baseline**, **DeepSeek V4.1 Flash**, and **Antigravity Trial #15** across all 10 DEV seeds in real-time 3D.
- Inspect each evolved `policy.py` and its failure-trajectory diagnosis side by side.
- **Enable on GitHub**: Go to your repository `Settings -> Pages -> Source: Deploy from a branch -> main / docs`.

---

## 🚀 Quickstart (Local)

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Launch the Local 3D Sandbox & Live Ledger UI
```bash
python3 server.py --port 8765
```
Open `http://127.0.0.1:8765` in your browser. Drag to orbit 360°, scroll to zoom.

### 3. Run Blind Heuristic Learning Evolution

**Option A — Blind Coding Agent CLI (Antigravity / WorkBuddy / Claude Code / Codex, zero API key needed):**
```bash
# 1. Reset ledger to Trial #0 (300-episode budget)
python3 orchestrator.py reset

# 2. Agent edits policy_workspace/policy.py, then evaluates:
python3 orchestrator.py evaluate --hypothesis "Add 1-frame tension lookahead and PD reef steering"

# 3. After 300 episodes, unlock the 20 unseen Holdout fish:
python3 orchestrator.py holdout-audit
```

**Option B — Built-in DeepSeek API Loop:**
```bash
cp .env.example .env
# Fill DEEPSEEK_API_KEY in .env, then click "🚀 跑满预算" in the Web UI
```

### 4. Re-export the Static GitHub Pages Demo Bundle
```bash
python3 scripts/export_demo.py
```

---

## 📁 Project Structure

```text
mini_hl_3d/
├── harness/
│   ├── fishing_env.py          # 4-axis 3D physical fishing simulator (v2 Pro)
│   ├── evaluator.py            # Deterministic DEV (10) & locked Holdout (20) evaluator
│   └── ledger.py               # AST complexity gate, +1.00 improvement gate, SIMPLIFY scheduler
├── policy_workspace/
│   └── policy.py               # Sandbox file edited by the Coding Agent
├── prompts/
│   ├── iterate.md              # ITERATE prompt template
│   ├── simplify.md             # Forced SIMPLIFY prompt template
│   └── subagent_contract.md    # Blind Coding Agent CLI contract
├── benchmarks/
│   ├── antigravity_trial15.py  # 24-line blind champion (+114.82 DEV / +96.71 Holdout)
│   └── deepseek_v41_flash.py   # 38-line stateless blind policy (+96.34 DEV / +76.31 Holdout)
├── docs/                       # Static GitHub Pages 3D interactive showcase
│   ├── index.html
│   ├── demo_data.js
│   └── three.min.js
├── scripts/
│   └── export_demo.py          # Exports pre-recorded 3D replays into docs/demo_data.js
├── web/                        # Live local Web UI (synced with server.py)
├── orchestrator.py             # HL CLI & API evolution orchestrator
└── server.py                   # Lightweight HTTP server for local 3D visualization
```

---

## 📄 License

[MIT](LICENSE)
