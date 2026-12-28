# REPAIR & ARIA — Agent Documentation

## 1. Introduction

REPAIR & ARIA is built around a Multi-Agent System (MAS) in which multiple autonomous agents cooperate, coordinate, and make decisions to achieve infrastructure recovery and resource allocation objectives.

Each agent has a defined role, responsibilities, operational constraints, and interactions with other agents.

The architecture demonstrates how distributed intelligent entities can work together in a dynamic environment.

## 2. Agent Architecture

The original regional REPAIR engine contains eight agents:

| Agent Category | Number | Main Responsibility |
|---|---:|---|
| Repair Team Agents | 4 | Infrastructure repair execution |
| Infrastructure Operator Agents | 3 | Service monitoring and management |
| Depot Agent | 1 | Inventory and resource management |
| **Total** | **8** | |

The expanded REPAIR City environment extends the simulation to 16 agents.

## 3. Repair Team Agents

Repair Team Agents are responsible for executing infrastructure repair tasks.

Their responsibilities include:

- Receiving assigned repair tasks.
- Evaluating task requirements.
- Checking resource availability.
- Executing repair operations.
- Updating repair progress.
- Reporting operational status.
- Responding to failures and reassignment.

The repair teams are central to the infrastructure recovery process.

## 4. Infrastructure Operator Agents

Infrastructure Operator Agents manage the availability and operational state of essential services.

### 4.1 Power Operator

Responsibilities:

- Monitoring electrical service status.
- Managing power-related incidents.
- Reporting service availability.
- Supporting dependency-aware recovery.

### 4.2 Water Operator

Responsibilities:

- Monitoring water infrastructure.
- Reporting water service failures.
- Coordinating recovery requirements.
- Responding to power dependency conditions.

### 4.3 Telecommunications Operator

Responsibilities:

- Monitoring communication infrastructure.
- Reporting telecommunications failures.
- Coordinating restoration requirements.
- Responding to infrastructure dependencies.

## 5. Depot Agent

The Depot Agent manages shared resources required by repair operations.

Its responsibilities include:

- Spare-parts inventory.
- Resource availability.
- Stock management.
- Charging resource coordination.
- Responding to resource shortages.
- Supporting repair team requirements.

The depot plays an important role in preventing resource allocation conflicts.

## 6. BDI Decision Architecture

The project applies Belief–Desire–Intention (BDI)-inspired concepts to autonomous decision-making.

### 6.1 Beliefs

Beliefs represent the information available to an agent about its environment.

Examples:

- Current service status.
- Available resources.
- Team availability.
- Repair progress.
- Active tasks.

### 6.2 Desires

Desires represent the goals an agent aims to achieve.

Examples:

- Restore an infrastructure service.
- Complete an assigned repair.
- Maintain resource availability.
- Minimize operational delays.

### 6.3 Intentions

Intentions represent the actions or plans selected by the agent.

Examples:

- Accept a repair assignment.
- Request required spare parts.
- Continue an interrupted task.
- Participate in task negotiation.

### BDI Workflow

```mermaid
flowchart TD
    A[Environment Perception] --> B[Belief Update]
    B --> C[Desire Evaluation]
    C --> D[Intention Selection]
    D --> E[Action Execution]
    E --> F[Outcome Observation]
    F --> B
```

## 7. Agent Communication

Agents exchange information to coordinate operations and make distributed decisions.

The communication layer supports project-specific message types and negotiation workflows.

Important communication concepts include:

- Call for Proposals (CFP).
- Proposals.
- Acceptance and rejection.
- Heartbeats.
- Leases.
- Message validation.
- Delayed and duplicate message handling.

The communication workflow is inspired by Contract Net and FIPA ACL concepts.

## 8. Contract Net Protocol

The Contract Net-inspired mechanism supports distributed task allocation.

### Workflow

1. A task is announced.
2. Eligible agents receive a CFP.
3. Agents evaluate their capabilities and constraints.
4. Agents submit proposals.
5. The coordinator evaluates the proposals.
6. A proposal is accepted or rejected.
7. The selected agent executes the task.

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant A as Agent A
    participant B as Agent B

    C->>A: Call for Proposals
    C->>B: Call for Proposals

    A->>C: Proposal A
    B->>C: Proposal B

    C->>A: Accept / Reject
    C->>B: Reject / Accept

    A->>C: Execution Status
```

## 9. Failure Detection and Recovery

The system considers agent failures during ongoing repair operations.

The recovery process includes:

1. Detecting an unavailable repair team.
2. Preserving the existing task progress.
3. Identifying an eligible replacement.
4. Reassigning the interrupted task.
5. Restoring the saved progress.
6. Continuing the repair operation.

This supports fault-tolerant task execution.

## 10. Charging and Resource Allocation

Agents may compete for limited charging resources.

The project explores different allocation policies:

| Policy | Description |
|---|---|
| FIFO | First In, First Out |
| Priority | Priority-based allocation |
| VCG | Vickrey–Clarke–Groves auction mechanism |

These mechanisms provide different ways to evaluate resource allocation under limited capacity.

## 11. Robot Supplier Agents

The Robot Dispatch Arena introduces a separate supplier competition environment.

It includes two supplier agents:

### 11.1 Modabbir Robotics

Represents a supplier that offers available robots according to their operational capabilities and constraints.

### 11.2 AgenticCore

Represents a competing supplier that submits robot offers for the factory task.

### Supplier Negotiation

Both suppliers participate in a negotiation process involving:

- Robot availability.
- Required skills.
- Battery constraints.
- Budget.
- Arrival deadlines.
- Feasibility evaluation.

The dispatch optimization engine evaluates feasible combinations and identifies the best solution according to the selected objective.

## 12. Agent Interaction in the Dispatch Arena

```mermaid
flowchart TD
    F[Factory Task Request] --> S1[Modabbir Robotics]
    F --> S2[AgenticCore]

    S1 --> P1[Supplier Proposal]
    S2 --> P2[Supplier Proposal]

    P1 --> E[Feasibility Evaluation]
    P2 --> E

    E --> O[Optimization Engine]
    O --> D[Selected Robot Allocation]
    D --> R[Dispatch Execution]
```

## 13. REPAIR City Agent Extension

The REPAIR City environment extends the agent-based simulation into two independent regions.

The expanded environment contains:

- 16 agents.
- 12 service facilities.
- 2 depots.
- 18 road nodes.

This extension demonstrates the ability to model a larger multi-region infrastructure environment.

## 14. Agent Design Principles

The agent architecture emphasizes:

- Autonomy.
- Role specialization.
- Distributed coordination.
- Goal-oriented behavior.
- Resource awareness.
- Communication.
- Adaptability.
- Fault tolerance.

## 15. Conclusion

The Multi-Agent System is the core of REPAIR & ARIA.

Through autonomous repair teams, infrastructure operators, resource management, negotiation, and supplier agents, the platform demonstrates how intelligent entities can cooperate to solve complex infrastructure recovery and allocation problems.

---

**REPAIR & ARIA — Agent Documentation**