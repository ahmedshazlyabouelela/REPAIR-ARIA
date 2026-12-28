# REPAIR — development entry points
The dashboard and CLI run the same modular Python agents. The historical engine in `baseline/engine_v1.py` is isolated and used only when reproducing original JSON exports or running a historical baseline.

| Code | Responsibility |
|---|---|
| `repair/agents/team.py`, `bdi.py` | Four independent repair teams; local beliefs, deliberation, commitment, execution and reconsideration. The frame holds the decision actually taken at the preceding tick. |
| `repair/agents/operator.py`, `thermal.py` | Three service operators. The power operator owns the local sensing/isolation/reset policy. |
| `repair/agents/depot.py`, `repair/market.py` | Inventory reservation, queues, eligible bidders, virtual slot allocation and transfers. |
| `repair/messaging.py`, `repair/protocol.py` | Delayed transport, duplicate deliveries and consumption, ACL envelopes, auction and charge conversations. |
| `repair/simulation.py`, `experiments.py` | Environment, dispatch authority, persisted progress, invariant checks, scenario setup and input validation. |
| `course_lab.py` | Paired multi-seed runs, missing/censored service times, fairness, sample SD and Pareto front. |
| `dashboard_server.py`, `dist/` | HTTP API, live/replay frames, dashboards and course labs. |
| `hardware_bridge.py`, `firmware/` | Two independent USB devices with distinct protocols, warehouse acknowledgement and watchdogs. |

```sh
python repair_agents_part1.py --scenario recovery --verbose
python baseline/engine_v1.py --scenario recovery --quiet
python run_experiment.py run --experiment dist/data/protocol_faults.json --out protocol_run.json
python run_experiment.py compare --experiment dist/data/charging_pressure.json --seeds 30 --out paired_runs.json
python -m pip install -r requirements.txt
python check_project.py
python check_project.py --firmware
```

The last command also compiles and exercises both sketches with host C++17 test doubles (requires g++ or clang++). These checks do not flash hardware. The two runnable archives contain the same live code. The project archive additionally contains the CLI, test suite and recording generator. The standalone dashboard has its own copy of every runtime dependency in this project; third-party USB/Word libraries are installed via requirements.txt.

The experiment editor accepts `charging_policy` (fifo, priority, vcg), `initial_batteries`, `charge_priorities`, `bid_overrides`, and `network_faults` (late_bid, duplicate_bid) in addition to original tasks, events, and stock. The shipping web form has a separate control for the policy. With timing noise disabled, different seeds may produce zero dispersion. Charging welfare sums the true proxy values of granted slots before virtual transfers; it is not the service-loss score. Waiting team-ticks count intervals in the depot queue (including unfinished waits), while mean granted wait only describes granted requests. Jain fairness uses actual repair work, including work before a team fails. Shared charging slots are identical and a team wants at most one per round. Incomplete recoveries remain missing, not zero.


In a live auction each team knows its own charging value; only its reported bid and public urgency enter the depot. The observer joins valuations to grant IDs after clearing. In the updated Utility/FIFO baseline, additional ACL traffic changes message counts relative to the historical engine. Weighted service loss is computed each tick with power/water/telecom weights 100/80/60.
