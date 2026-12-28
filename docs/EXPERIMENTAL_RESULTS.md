# REPAIR & ARIA — Experimental Results

## 1. Introduction

This document describes the experimental evaluation framework used in REPAIR & ARIA.

The platform supports controlled simulation experiments to study infrastructure recovery, resource allocation, agent coordination, and system performance under different operating conditions.

The experiments are designed to compare alternative policies and analyze their impact on system behavior.

## 2. Experimental Objectives

The main experimental objectives are:

- Evaluate infrastructure recovery performance.
- Compare alternative resource allocation policies.
- Study agent coordination and negotiation.
- Analyze system behavior under failures.
- Evaluate fairness in resource allocation.
- Examine the impact of charging constraints.
- Study the effect of communication failures.
- Assess the performance of robot dispatch decisions.

## 3. Experimental Framework

The project includes an experimentation framework supporting:

- Configurable simulation scenarios.
- Multiple independent random seeds.
- Policy comparisons.
- Recorded execution results.
- Statistical summaries.
- JSON-based result export.
- Pareto-front analysis where applicable.

Using multiple random seeds helps evaluate whether observed results are consistent across different simulation runs.

## 4. Evaluated Scenarios

The platform supports different simulation conditions.

| Scenario | Experimental Purpose |
|---|---|
| Normal Operation | Establish baseline system behavior |
| Recovery | Evaluate interrupted task recovery |
| Stock Shortage | Study limited inventory conditions |
| Charging Pressure | Evaluate charging resource allocation |
| Dependency Failure | Examine cascading infrastructure failures |
| Communication Faults | Study communication reliability |

## 5. Resource Allocation Policies

The charging market explores alternative allocation mechanisms.

### FIFO

First In, First Out.

Requests are considered according to their arrival order.

### Priority-Based Allocation

Requests are evaluated using their declared priority.

### VCG

Vickrey–Clarke–Groves mechanism.

An auction-based allocation mechanism that uses declared valuations and externality-based payments under its applicable assumptions.

### Comparison Objectives

The policies can be evaluated according to:

- Waiting time.
- Charging allocation.
- Resource utilization.
- Service performance.
- Fairness.

The actual effectiveness of each policy depends on the scenario and evaluation metrics.

## 6. Failure Recovery Evaluation

The recovery experiments examine whether an interrupted repair operation can continue after a team becomes unavailable.

The evaluation focuses on:

1. Failure detection.
2. Existing progress preservation.
3. Replacement team selection.
4. Task reassignment.
5. Continuation from the saved state.
6. Successful completion.

The purpose is to demonstrate recovery behavior without unnecessarily restarting completed work.

## 7. Performance Metrics

The experimental framework considers multiple performance dimensions.

| Metric | Description |
|---|---|
| Service Loss | Measures degradation in infrastructure service |
| Fairness | Measures how fairly resources or outcomes are distributed |
| Waiting Time | Measures time spent waiting for resources or tasks |
| Resource Utilization | Measures usage of available resources |
| Task Completion | Measures successful repair completion |
| Recovery Performance | Evaluates the handling of interrupted operations |
| Cost | Evaluates resource expenditure in dispatch scenarios |
| Arrival Time | Evaluates robot delivery or task arrival time |

Metrics are interpreted according to the specific experiment and its configuration.

## 8. Statistical Evaluation

Where supported by the experiment runner, the project uses:

- Multiple independent random seeds.
- Mean performance.
- Standard deviation.
- Per-seed result recording.
- Comparative analysis.

For a metric \(X\) across \(n\) independent runs:

\[
\bar{X} = \frac{1}{n}\sum_{i=1}^{n}X_i
\]

The sample standard deviation is:

\[
s = \sqrt{\frac{\sum_{i=1}^{n}(X_i-\bar{X})^2}{n-1}}
\]

These measures help summarize average performance and variability.

## 9. Pareto Analysis

For multi-objective decisions, Pareto analysis can be used to identify non-dominated solutions.

A solution is Pareto-dominated if another feasible solution performs at least as well across all considered objectives and strictly better in at least one.

In the Dispatch Arena, relevant objectives may include:

- Total Cost.
- Arrival Time.

A Pareto-front analysis helps illustrate trade-offs between competing objectives.

## 10. Reproducibility

The experimentation workflow supports reproducible runs through:

- Scenario configuration files.
- Random seed specification.
- JSON output files.
- Recorded experiment parameters.
- Structured result summaries.

Example commands from the project workflow:

```bash
python run_experiment.py run --experiment dist/data/protocol_faults.json --out protocol_run.json
```

Compare charging policies:

```bash
python run_experiment.py compare --experiment dist/data/charging_pressure.json --seeds 30 --out paired_runs.json
```

The exact commands should be verified against the current repository version before use.

## 11. Experimental Reporting

The repository can use this document alongside generated experiment outputs and reports.

Recommended artifacts include:

- Experiment configuration JSON files.
- Per-run result JSON files.
- Aggregated comparison tables.
- Performance charts.
- Recovery execution records.
- Dispatch optimization results.

Only verified experimental outputs should be published as numerical findings.

## 12. Limitations

Experimental results are influenced by:

- Simulation assumptions.
- Scenario configuration.
- Agent policies.
- Resource availability.
- Random seed selection.
- Model constraints.
- Evaluation metric definitions.

Simulation results should not automatically be interpreted as real-world infrastructure performance.

## 13. Future Experimental Work

Potential future experiments include:

- Larger-scale multi-region simulations.
- More extensive statistical comparisons.
- Additional fairness metrics.
- Learning-based agent policies.
- Robustness testing under communication failures.
- Sensitivity analysis.
- Expanded multi-objective optimization.
- Real-world hardware feedback experiments.

## 14. Conclusion

The experimental framework provides a structured way to evaluate REPAIR & ARIA under different scenarios and policies.

It enables the analysis of recovery behavior, agent coordination, resource allocation, fairness, and optimization trade-offs.

---

**REPAIR & ARIA — Experimental Results Documentation**