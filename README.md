<div align="center">

# ReFlow

**A multi-agent factory rescheduling system**

[![Live demo](https://img.shields.io/badge/live_demo-open-ffc21a)](https://altunyuvao.github.io/reflow/)
![Python 3.10+](https://img.shields.io/badge/python-3.10+-0f6b75)
![Tests](https://img.shields.io/badge/tests-150-2fb56a)
[![MIT License](https://img.shields.io/badge/license-MIT-2f6fd0)](LICENSE)

[**Try it in your browser**](https://altunyuvao.github.io/reflow/) · [Results](#results) · [How it works](#how-do-the-agents-decide) · [Run it locally](#running-it-locally)

</div>

When a machine breaks down, a repair overruns or a rush order arrives, software agents negotiate a new production plan. A maintenance agent predicts failures and schedules repairs before they happen.

Machines bid for work, orders object to delays, and a coordinator picks the plan. If any order would finish later than before, the user has the final say.

![ReFlow demo: a machine breaks down, the agents propose a new plan, the user approves it](docs/demo.gif)

The [live demo](https://altunyuvao.github.io/reflow/) needs no installation. The first load takes 10-20 seconds, and the interface is in Turkish.

**In short**

- **50-85% less delay** than sticking to the original plan, across six different factories with two breakdowns a day
- **Within 4-9% of OR-Tools** on the three factories the solver can model, deciding in 0.2-0.4 seconds
- **Runs entirely in the browser**: the same Python code, no server

> This is a simulation. It does not connect to real machines, and the data of the sample factories is fictional.

## What it can do

- **When a machine breaks down**, it redistributes the work and compares two small timelines: what happens if we wait, and what happens with the agents' plan.
- **When a repair overruns** or **a rush order arrives**, it plans again.
- **Before a failure**, it services risky machines. It corrects its predictions by learning from past failures.
- **At the end of the day**, it shows how much delay each decision saved.
- **You can build your own factory** with a form on the screen. No code or YAML needed.

| Waiting vs. the agents' plan | End-of-day summary |
|---|---|
| ![Two small timelines compare waiting for the repair with the plan proposed by the agents](docs/decision.png) | ![A table compares the day with and without the agents, followed by the list of decisions](docs/summary.png) |

![The factory builder: a form for machines, products and orders](docs/builder.png)

## Results

The same code runs six different factories; only the configuration file changes. The metric is **weighted delay**: the sum of `minutes late × priority` over all orders. Lower is better.

**Rescheduling:** 200 random scenarios per factory, each with 2 breakdowns.

| Factory | Keep the original plan | Simple rule | Agents | vs. original plan |
|---|---|---|---|---|
| Furniture (5 machines, 20 orders) | 775 | 553 | **389** | 50% less |
| Textiles (6 machines, 24 orders) | 599 | 355 | **206** | 66% less |
| Food (7 machines, 24 orders) | 671 | 196 | **117** | 83% less |
| Car parts (10 machines, 40 orders) | 489 | 138 | **75** | 85% less |
| Bicycles, with assembly (8 machines, 20 orders) | 389 | 176 | **111** | 71% less |
| Drinks, continuous flow (8 machines, 18 orders) | 566 | 184 | **104** | 82% less |

**Harder days:** 200 scenarios per factory, each with 1 breakdown, 1 repair overrun and 1 rush order.

| Factory | Keep the original plan | Simple rule | Agents | vs. original plan |
|---|---|---|---|---|
| Furniture (5 machines, 20 orders) | 1371 | 1111 | **762** | 44% less |
| Textiles (6 machines, 24 orders) | 1094 | 731 | **353** | 68% less |
| Food (7 machines, 24 orders) | 1109 | 514 | **319** | 71% less |
| Car parts (10 machines, 40 orders) | 981 | 307 | **152** | 85% less |
| Bicycles, with assembly (8 machines, 20 orders) | 876 | 506 | **308** | 65% less |
| Drinks, continuous flow (8 machines, 18 orders) | 892 | 400 | **214** | 76% less |

**Distance from the best plan:** the same breakdowns were also solved with OR-Tools CP-SAT. 24 scenarios per factory, 1 breakdown each, at most 10 seconds for the solver.

| Factory | Simple rule | Agents | OR-Tools | Agents match OR-Tools |
|---|---|---|---|---|
| Furniture | 253.8 | 161.8 | **156.2** | 18 of 24 scenarios |
| Car parts | 35.7 | 21.4 | **20.0** | 20 of 24 scenarios |
| Bicycles | 45.4 | 21.1 | **19.4** | 22 of 24 scenarios |

The agents decided in 0.2-0.4 seconds on average. OR-Tools is still 4-9% better. It proved its plan optimal in 17 furniture scenarios and in 23 scenarios for each of the other two.

**Maintenance agent:** 48 random days per factory. Each cell shows the weighted delay without → with the agent. Before the test, the agent sees 30 past days without maintenance from the same kind of world and learns how failures behave there.

| Factory | Failures it knows | Lifetimes far from the prediction | Failures unrelated to wear |
|---|---|---|---|
| Furniture | 168 → **7** | 196 → **15** | 568 → 568 |
| Textiles | 69 → **23** | 95 → **38** | 494 → 494 |
| Food | 76 → **19** | 84 → **20** | 432 → 432 |
| Car parts | 78 → **25** | 88 → **23** | 556 → 556 |
| Bicycles | 178 → **147** | 211 → **150** | 792 → 792 |
| Drinks | 247 → **49** | 266 → **89** | 744 → 744 |

When failures depend on wear, the agent reduces delay by 17-96%, even if lifetimes are far from what its model predicts. When failures are purely random, it recognises this and proposes no maintenance, so it neither helps nor harms. The gain is smallest in the bicycle factory: with failures the agent knows, skipping maintenance was better on 15 of the 48 days.

**Failure model:** on the quarter of the AI4I 2020 data held out from training (2,500 rows, 85 failures), it caught 67% of the failures, and 89% of its alarms were correct. Its average precision is 0.80 (random guessing would score 0.03).

### What these results do not show

- All failures are simulated. The real value of the maintenance agent can only be measured with data from a real factory.
- The agents do not always win. In the two-breakdown scenarios they did worse than the simple rule in 2 to 11 of 200 cases, depending on the factory, because they cannot foresee later events. Preferring plans that leave slack before deadlines was tested as a fix; over 200 days per factory it did not lower the average delay, so it was left out.
- All proposals were approved automatically in the experiments.
- The repair time given at the moment of a breakdown is an estimate; the agents only learn about an overrun when it is reported. Interrupted jobs restart from the beginning, and moving work between machines is assumed to take no time.

## Running it locally

Requires Python 3.10 or newer. In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m ekran
```

The app opens in your browser and starts with a short tour. Start the day, then break a machine or add a rush order. The screen explains step by step which jobs were left without a machine and why each one moves, and then you decide whether to apply the plan.

From the command line (the output is in Turkish):

| Command (starts with `.venv\Scripts\python -m reflow fabrikalar/mobilya.yaml`) | What it does |
|---|---|
| `--ariza M1 09:00 60 --konusma` | Breaks M1 at 09:00 for 60 minutes and shows the agents' messages |
| `--deney 200` | Rescheduling experiment |
| `--olay-deneyi 200` | Repair overrun and rush order experiment |
| `--bakim-deneyi 48` | Maintenance agent experiment with three kinds of failures |
| `--optimum 24` | Comparison with OR-Tools |

- Tests: `.venv\Scripts\python -m pytest`
- Retrain the failure model: `.venv\Scripts\python -m reflow.egitim`
- Build the static site: `.venv\Scripts\python -m ekran.yayinla FOLDER`. On the published site, the same Python code runs in the visitor's browser through [Pyodide](https://pyodide.org).

## How do the agents decide?

The flow is based on the Contract Net Protocol:

```mermaid
flowchart TD
    E[Breakdown, repair overrun<br/>or rush order] --> C[Coordinator announces<br/>the affected jobs]
    W[Maintenance agent<br/>warns about a risky machine] --> X{Is servicing it now<br/>better than waiting?}
    X -- yes --> C
    X -- no --> K[Carry on]
    C --> M[Machine agents<br/>offer finishing times]
    M --> O[Order agents<br/>report their delays]
    O --> S[Swap round<br/>improves the plan]
    S --> Q{Does any order<br/>finish later?}
    Q -- no --> A[Apply automatically]
    Q -- yes --> U{User decides}
    U -- approve --> A
    U -- reject --> N[Show the next plan]
    N --> U
```

1. The **coordinator** announces the affected jobs (those of the broken machine, or those of a new order) to the machines that can do them.
2. **Machine agents** offer a finishing time for each job.
3. The coordinator tries every offer on a copy of the factory. The **order agent** reports how late it would be. The offer with the lowest delay for the whole factory wins.
4. Orders that are still late ask to be moved forward. The request is accepted only if it lowers the total delay.
5. In the **swap round**, orders propose trading places and machines. Up to 4,000 swaps are tried and the best plan is kept. This round is really a central search: negotiation gives a fast, explainable starting plan, and the search improves it.
6. If no order finishes later than before, the plan is applied automatically. Otherwise **the user** is asked.

The **maintenance agent** raises a warning before a risky machine starts its next job. The coordinator compares the expected delay of servicing it now with that of carrying on and risking a failure. For machines with sensors, the risk comes from a model trained on the AI4I data; for the others, it is calculated from the running time since the last service (Weibull). The agent learns from past days whether failures really follow these predictions. If they have nothing to do with wear, it stops proposing maintenance.

Decisions are made with rules, simulation and machine learning. No language model is used.

## Adding a factory

The easiest way is the **Kendi fabrikanı kur** (build your own factory) page in the app. The factory is stored in your browser and can be downloaded as YAML. To add one permanently, put a YAML file in the `fabrikalar/` folder; the app and the tests pick it up automatically. See [mobilya.yaml](fabrikalar/mobilya.yaml) for an example.

- `hazirlik`: setup time when a machine switches products ([tekstil.yaml](fabrikalar/tekstil.yaml))
- `en_cok_bekleme`: how long a product can wait before it spoils ([gida.yaml](fabrikalar/gida.yaml))
- Machines that can do more than one kind of job ([otomobil.yaml](fabrikalar/otomobil.yaml))
- `once`: parts made separately and joined in assembly ([bisiklet.yaml](fabrikalar/bisiklet.yaml))
- `akis`: the product flows to the next machine before the previous step ends ([icecek.yaml](fabrikalar/icecek.yaml))

**Scope:** factories where work passes through machines step by step, with assembly or in flowing batches. Plants that never stop, such as refineries, are not supported. `en_cok_bekleme` cannot be combined with assembly or flow. The OR-Tools comparison does not work for factories with setup times, waiting limits or continuous flow.

## Project structure

File names and code identifiers are in Turkish.

| File | Purpose |
|---|---|
| `fabrikalar/` | Factory definitions |
| `reflow/modeller.py`, `yukleyici.py` | Data models, YAML loading and validation |
| `reflow/simulasyon.py` | Runs the factory over time (SimPy) |
| `reflow/planlama.py` | Simple dispatching rules |
| `reflow/ajanlar.py` | Machine, order and maintenance agents, coordinator, messages |
| `reflow/takas.py`, `hizli.py` | Swap round and fast plan evaluation |
| `reflow/tahmin.py`, `egitim.py` | Failure risk, learning from history, model training (scikit-learn) |
| `reflow/arizalar.py` | Manual, random and wear-based failures, repair overruns |
| `reflow/karsilastirma.py`, `optimum.py` | Experiments and the OR-Tools comparison |
| `reflow/oturum.py` | The day shown on screen: clock, events and user decisions |
| `ekran/gun.py` | Python side of the app: validates requests and runs the day |
| `ekran/sunucu.py`, `yayinla.py` | Local server (FastAPI) and the static site builder |
| `ekran/sayfa/` | The live factory screen (HTML, CSS, JavaScript); it only displays, it makes no decisions |
| `testler/` | Automated tests |

## Data

[AI4I 2020 Predictive Maintenance Dataset](https://doi.org/10.24432/C5HS5C), UCI Machine Learning Repository, CC BY 4.0. It is a synthetic dataset.

## License

The code is released under the [MIT License](LICENSE). The AI4I 2020 dataset keeps its own CC BY 4.0 license.

## Author

Created by **Özge Altunyuva**, computer engineering student · [@altunyuvao](https://github.com/altunyuvao)
