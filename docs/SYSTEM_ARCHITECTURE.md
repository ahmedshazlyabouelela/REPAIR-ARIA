# REPAIR & ARIA — System Architecture

## 1. Introduction

REPAIR & ARIA is an integrated intelligent platform designed to simulate infrastructure recovery operations through autonomous agents, distributed coordination, resource allocation, and AI-assisted decision support.

The architecture combines simulation engines, agent communication, optimization mechanisms, interactive interfaces, and physical hardware integration.

## 2. High-Level Architecture

The system is organized into interconnected layers:

| Layer | Responsibility |
|---|---|
| Presentation Layer | Interactive web dashboard |
| Simulation Layer | Infrastructure and repair simulation |
| Agent Layer | Autonomous agent behavior and decision-making |
| Communication Layer | Coordination and negotiation |
| Optimization Layer | Resource allocation and mathematical evaluation |
| AI Assistance Layer | ARIA knowledge retrieval and decision support |
| Hardware Layer | Arduino and ESP32 integration |
| Experimentation Layer | Scenario execution and replay |

## 3. System Components

### 3.1 REPAIR Engine

Responsible for:
- Infrastructure service simulation.
- Repair task management.
- Agent coordination.
- Service dependencies.
- Inventory management.
- Failure handling.

### 3.2 Autonomous Agents

The system includes agents with different operational roles:

- Repair Team Agents.
- Infrastructure Operator Agents.
- Depot Agent.

Each agent operates according to its assigned responsibilities and environmental constraints.

### 3.3 Communication Layer

Supports structured communication and coordination between agents.

The task allocation workflow follows Contract Net-inspired steps:

1. Call for Proposals (CFP).
2. Proposal submission.
3. Proposal evaluation.
4. Acceptance or rejection.
5. Task execution.

### 3.4 Resource Allocation

The resource management layer handles:

- Spare parts.
- Charging requests.
- Limited charging capacity.
- Allocation policies.
- Resource availability.

### 3.5 Scenario and Replay System

The Scenario Lab enables configurable simulation scenarios.

The Replay System supports inspection of recorded simulation events and historical execution states.

### 3.6 Robot Dispatch Arena

The Dispatch Arena models competition between robot suppliers.

It evaluates robot combinations according to:

- Skills.
- Battery constraints.
- Budget.
- Arrival deadlines.
- Travel distance and time.
- Optimization objectives.

Dijkstra's algorithm is used for shortest-path calculations within the simulated road network.

### 3.7 ARIA Assistant

ARIA provides an AI-assisted interface combining domain knowledge retrieval and application-specific tools.

Its responsibilities include:

- Answering domain-related questions.
- Explaining agent behavior.
- Supporting mathematical reasoning.
- Interpreting optimization results.
- Assisting users in understanding simulation outcomes.

### 3.8 Hardware Integration

The hardware integration layer connects software events to physical indicators using Arduino UNO and ESP32.

The communication bridge uses USB serial connections to exchange supported commands and status information.

## 4. Execution Flow

```mermaid
flowchart TD
    A[User Input] --> B[Web Dashboard]
    B --> C{Selected Module}

    C --> D[REPAIR Engine]
    C --> E[Robot Dispatch Arena]
    C --> F[ARIA Assistant]

    D --> G[Autonomous Agents]
    G --> H[Agent Communication]
    H --> I[Task Allocation]
    I --> J[Repair Execution]

    J --> K[Scenario Recording]
    K --> L[Replay and Analysis]

    E --> M[Supplier Negotiation]
    M --> N[Feasibility Evaluation]
    N --> O[Optimization]

    F --> P[Knowledge Retrieval]
    F --> Q[Application Tools]

    D --> R[Hardware Bridge]
    R --> S[Arduino UNO]
    R --> T[ESP32]
```

## 5. Fault Recovery Flow

The recovery workflow addresses interrupted repair operations.

```mermaid
flowchart TD
    A[Repair Team Executes Task] --> B{Team Available?}
    B -->|Yes| C[Continue Repair]
    B -->|No| D[Detect Failure]
    D --> E[Save Existing Progress]
    E --> F[Identify Eligible Replacement]
    F --> G[Reassign Task]
    G --> H[Restore Saved Progress]
    H --> I[Continue Repair]
    I --> J[Complete Task]
```

## 6. Hardware Communication

The physical demonstration uses:

- ESP32 for infrastructure service indicators.
- Arduino UNO for warehouse alerts.
- USB serial communication for connecting hardware to the platform.

The hardware layer provides a physical representation of selected simulation events.

## 7. Design Principles

The architecture emphasizes:

- Modularity.
- Separation of responsibilities.
- Agent autonomy.
- Explicit communication.
- Resource-aware decisions.
- Fault tolerance.
- Experiment reproducibility.
- Extensibility.

## 8. Future Architectural Improvements

Potential improvements include:

- Distributed agent execution.
- Cloud-based simulation services.
- Advanced agent memory.
- Reinforcement learning integration.
- Real-time sensor ingestion.
- Enhanced monitoring and observability.

---

**REPAIR & ARIA — System Architecture Documentation**