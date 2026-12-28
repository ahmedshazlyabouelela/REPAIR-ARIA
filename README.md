# REPAIR & ARIA
### Intelligent Multi-Agent Systems for Infrastructure Recovery, Autonomous Negotiation, and Mathematical Optimization

<p align="center">
  <img src="assets/screenshots/dashboard.png" alt="REPAIR & ARIA Main Dashboard" width="100%">
</p>

<p align="center">
  <b>A Multi-Agent Infrastructure Recovery & Agentic AI Platform</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue?logo=python" alt="Python">
  <img src="https://img.shields.io/badge/AI-Multi--Agent%20Systems-purple" alt="Multi-Agent Systems">
  <img src="https://img.shields.io/badge/Architecture-BDI-orange" alt="BDI">
  <img src="https://img.shields.io/badge/Optimization-Operations%20Research-green" alt="Optimization">
  <img src="https://img.shields.io/badge/Hardware-Arduino%20%7C%20ESP32-teal" alt="Hardware">
  <img src="https://img.shields.io/badge/Status-Academic%20Project-success" alt="Status">
</p>

---

## 1. Overview

**REPAIR & ARIA** is an intelligent multi-agent platform designed to simulate, coordinate, and optimize infrastructure recovery operations under dynamic conditions.

The project explores how autonomous intelligent agents can cooperate, negotiate, allocate limited resources, respond to failures, and make decisions in complex environments.

The platform combines:

- Multi-Agent Systems (MAS).
- Belief–Desire–Intention (BDI) architecture.
- Contract Net-inspired negotiation.
- Game Theory and resource allocation.
- Mathematical Optimization and Operations Research.
- Fault Tolerance and Failure Recovery.
- Knowledge Retrieval and AI-assisted explanations.
- Physical hardware integration using Arduino and ESP32.

Rather than treating infrastructure recovery as a single centralized scheduling problem, REPAIR models autonomous entities with individual responsibilities, constraints, communication, and decision-making processes.

ARIA provides an intelligent assistance layer that helps users understand system behavior, interpret decisions, and explore optimization results.

## 2. Project Objectives

The main objectives are to:

1. Model autonomous agents responsible for infrastructure services and repair operations.
2. Coordinate distributed teams through structured communication protocols.
3. Handle service dependencies and cascading failures.
4. Allocate limited spare parts and charging resources.
5. Recover interrupted repair operations while preserving completed work.
6. Compare alternative allocation and optimization policies.
7. Extend the simulation into a multi-region city environment.
8. Demonstrate autonomous supplier negotiation through a robot dispatch scenario.
9. Connect software decisions to physical hardware indicators.
10. Provide an AI-assisted interface for explaining decisions and system knowledge.

## 3. System Architecture

REPAIR & ARIA consists of several interconnected subsystems.

| Subsystem | Responsibility |
|---|---|
| REPAIR Engine | Infrastructure simulation and recovery |
| Agent Architecture | Autonomous reasoning and execution |
| Communication Layer | Agent messaging and negotiation |
| Resource Market | Inventory and charging allocation |
| Scenario Lab | Configurable scenarios and experiments |
| Replay System | Recorded execution and event inspection |
| REPAIR City | Multi-region infrastructure simulation |
| Dispatch Arena | Supplier negotiation and robot allocation |
| ARIA | Knowledge retrieval and decision assistance |
| Hardware Bridge | Communication with Arduino and ESP32 |

### Architecture Diagram

```mermaid
flowchart TD
    U[User / Operator] --> UI[Web Dashboard]

    UI --> R[REPAIR Simulation Engine]
    UI --> A[ARIA Assistant]
    UI --> D[Robot Dispatch Arena]

    R --> AG[Autonomous Agents]
    AG --> B[BDI Decision Architecture]
    AG --> C[Communication Protocols]
    AG --> M[Resource and Charging Market]

    R --> S[Scenario Lab]
    R --> RP[Replay and Event Recording]

    D --> N[Supplier Negotiation]
    N --> O[Optimization Engine]

    A --> K[Knowledge Retrieval]
    A --> T[Mathematical Tools]

    R --> H[Hardware Bridge]
    H --> E[ESP32]
    H --> AR[Arduino UNO]
```

## 4. Multi-Agent System

The REPAIR simulation models autonomous agents with different responsibilities.

The original regional engine includes:

- 4 Repair Team Agents.
- 3 Infrastructure Operator Agents.
- 1 Depot Agent.

Each agent operates within its own role and constraints.

### Agent Responsibilities

| Agent | Main Responsibility |
|---|---|
| Repair Team Agent | Executes repair tasks and manages progress |
| Power Operator | Monitors and manages electrical infrastructure |
| Water Operator | Manages water service |
| Telecom Operator | Manages communication service |
| Depot Agent | Manages spare parts, inventory, and charging |

### BDI Architecture

The repair teams use a Belief–Desire–Intention-inspired decision architecture.

**Beliefs:** What the agent currently knows about its environment.

**Desires:** What the agent wants to achieve.

**Intentions:** The selected commitment or action it intends to execute.

The agent observes the environment, updates its beliefs, evaluates available actions, commits to a decision, and reconsiders when conditions change.

```mermaid
flowchart TD
    P[Perception] --> B[Update Beliefs]
    B --> D[Evaluate Desires]
    D --> I[Select Intention]
    I --> E[Execute Action]
    E --> O[Observe Outcome]
    O --> B
```

## 5. Agent Communication and Negotiation

The communication layer enables agents to coordinate tasks and exchange structured messages.

The platform implements Contract Net-inspired task allocation:

1. A task or service request is announced.
2. Eligible agents receive a Call for Proposals (CFP).
3. Agents evaluate their capabilities and constraints.
4. Agents submit proposals.
5. The coordinator evaluates the proposals.
6. An appropriate proposal is accepted or rejected.
7. The selected team executes the assigned task.

The system also explores communication challenges such as:

- Delayed messages.
- Duplicate messages.
- Expired proposals.
- Rejected proposals.
- Heartbeats and leases.
- Recovery and reassignment.

The message protocol is inspired by FIPA ACL concepts, with project-specific message types and validation.

## 6. Resource Allocation and Game Theory

Limited resources create competition between autonomous agents.

The project explores different charging allocation policies:

| Policy | Description |
|---|---|
| FIFO | First In, First Out |
| Priority | Allocation based on declared urgency |
| VCG | Vickrey–Clarke–Groves auction mechanism |

The charging market models:

- Battery levels.
- Charging requests.
- Limited charging slots.
- Queue management.
- Agent valuations.
- Virtual transfers and allocation outcomes.

The goal is to study the impact of different allocation policies on system performance and resource utilization.

### Charging Market Interface

<p align="center">
  <img src="assets/screenshots/charging-market.png" alt="Charging Market" width="95%">
</p>

## 7. Failure Recovery and Fault Tolerance

Infrastructure failures can interrupt ongoing repair operations.

REPAIR models recovery scenarios in which a failed repair team can be replaced by another eligible team.

The system preserves completed repair progress and allows the replacement team to continue from the saved state.

Key concepts include:

- Failure detection.
- Task reassignment.
- Progress preservation.
- Agent availability.
- Recovery coordination.
- Service dependency management.

A central demonstration is the recovery of an interrupted repair task without restarting the entire operation.

### Recovery Demonstration

<p align="center">
  <img src="assets/screenshots/Recovery.png" alt="Recovery Scenario" width="95%">
</p>

### Recovery Reports

<p align="center">
  <img src="assets/screenshots/Report1%20of%20Recovery.png" alt="Recovery Report 1" width="48%">
  <img src="assets/screenshots/Report2.png" alt="Recovery Report 2" width="48%">
</p>

## 8. Scenario Lab and Replay

The Scenario Lab provides configurable experiments and execution analysis.

Supported scenario categories include:

- Normal Operation.
- Recovery.
- Stock Shortage.
- Charging Pressure.
- Dependency Failure.
- Custom Scenarios.

The platform supports scenario JSON inputs, execution recording, event inspection, and replay.

Users can inspect:

- Simulation ticks.
- Agent decisions.
- Communication events.
- Task progress.
- Resource allocation.
- Recovery transitions.

### Scenario Lab

<p align="center">
  <img src="assets/screenshots/scenario-lab.png" alt="Scenario Lab Interface" width="95%">
</p>

### Available Scenarios

<p align="center">
  <img src="assets/screenshots/Scenarios.png" alt="Scenario Configurations" width="85%">
</p>

### Live Simulation

<p align="center">
  <img src="assets/screenshots/during%20simulation.png" alt="Simulation in Progress" width="95%">
</p>

## 9. REPAIR City

REPAIR City extends the infrastructure simulation into two independent regions.

The city extension includes:

- 16 autonomous agents in total.
- 12 service facilities.
- 2 depots.
- 18 road nodes.
- Two independent regional simulation environments.

The visualization represents infrastructure facilities, repair teams, and their movement through the simulated network.

<p align="center">
  <img src="assets/screenshots/RepairCity.png" alt="REPAIR City" width="95%">
</p>

## 10. Robot Dispatch Arena

The Robot Dispatch Arena introduces a supplier competition and autonomous robot allocation scenario.

Two supplier agents participate:

- Modabbir Robotics.
- AgenticCore.

Each supplier offers robots with different capabilities, battery levels, locations, and resource constraints.

A factory submits a task request specifying:

- Required skills.
- Number of robots.
- Budget.
- Arrival deadline.
- Return battery reserve.
- Optimization objective.

The system evaluates feasible robot combinations and compares their cost and completion time.

### Optimization Process

1. Receive the factory request.
2. Identify eligible robots.
3. Generate supplier proposals.
4. Evaluate robot combinations.
5. Calculate feasible routes using Dijkstra's algorithm.
6. Check battery, inventory, skills, budget, and deadlines.
7. Compare feasible solutions.
8. Recommend an optimal team under the selected objective.
9. Dispatch the selected robots.
10. Record the negotiation and execution results.

### Optimization Objectives

- Lowest Cost.
- Fastest Arrival.

The mathematical model evaluates feasible combinations within the simulated environment.

The road network, distances, travel times, energy consumption, and prices are educational simulation assumptions, not real-world navigation data.

### Dispatch Arena Interface

<p align="center">
  <img src="assets/screenshots/dispatch-arena.png" alt="Robot Dispatch Arena" width="100%">
</p>

### Supplier 1 — Modabbir Robotics

<p align="center">
  <img src="assets/screenshots/dispatch-arena-company1.png" alt="Modabbir Robotics Supplier" width="85%">
</p>

### Supplier 2 — AgenticCore

<p align="center">
  <img src="assets/screenshots/dispatch-arena-company2.png" alt="AgenticCore Supplier" width="85%">
</p>

### Negotiation Results

<p align="center">
  <img src="assets/screenshots/negotiation.png" alt="Supplier Negotiation Results" width="100%">
</p>

## 11. ARIA — AI Assistance Layer

ARIA is the intelligent assistance component integrated into the REPAIR platform.

It helps users understand the system, explore knowledge, interpret decisions, and work with mathematical optimization results.

Its architecture includes:

- Knowledge retrieval.
- Domain-specific information.
- Decision explanation.
- Mathematical tools.
- Dispatch assistance.
- Contextual interaction with the platform.

ARIA uses a local knowledge and assistance pipeline, combining retrieved project/course knowledge with application-specific tools.

It is designed to support questions about:

- Multi-Agent Systems.
- BDI Architecture.
- Agent Communication.
- Contract Net.
- Game Theory.
- Operations Research.
- Mathematical Optimization.
- REPAIR simulation behavior.
- Robot dispatch decisions.

ARIA can also explain the results calculated by the optimization engine and help users understand why a particular solution was selected.

**Important:** ARIA's domain-specific knowledge and application tools should not be confused with training a general-purpose LLM from scratch. Its knowledge retrieval and decision-support capabilities are part of the integrated application architecture.

<p align="center">
  <img src="assets/screenshots/aria.png" alt="ARIA AI Assistant" width="95%">
</p>

### Knowledge Sources

ARIA's knowledge ecosystem references curated educational and technical resources.

- Stanford CS329Z — Engineering AI Agents.
- Operations Research course materials.
- University lecture materials shared with instructor permission.
- REPAIR project documentation.

Explore the educational references:

[Stanford CS329Z Lecture Index](docs/KNOWLEDGE_SOURCES.html)


## 12. Mathematical Optimization

The platform includes optimization and analysis tools for evaluating alternative decisions.

The Robot Dispatch Arena evaluates feasible robot combinations under multiple constraints.

The REPAIR experimentation framework supports comparisons between policies across independent simulation runs.

The evaluation considers measures such as:

- Service Loss.
- Resource Utilization.
- Repair Completion.
- Waiting Time.
- Fairness.
- Battery Constraints.
- Cost and Completion Time.

The platform also supports Pareto-front analysis and multi-seed experimental evaluation through its course laboratory.

The optimization results are interpreted within the assumptions and constraints of each simulation model.

## 13. Hardware Integration

REPAIR & ARIA includes a physical hardware demonstration connected to the simulation.

### ESP32 — Infrastructure Indicators

The ESP32 represents infrastructure service states through three LEDs:

| LED | Service |
|---|---|
| Yellow | Electrical Power |
| Blue | Water |
| Red | Telecommunications |

An optional SHT31 temperature and humidity sensor can provide environmental readings.

### Arduino UNO — Warehouse Alert

The Arduino UNO represents the warehouse inventory alert.

Its hardware outputs include:

- Warehouse status LED.
- Buzzer for shortage alerts.

The system uses separate USB serial connections for the ESP32 and Arduino UNO.

The hardware bridge communicates simulation events to the corresponding microcontroller firmware.

The hardware indicators are designed to demonstrate system states and alerts, rather than independently controlling real infrastructure equipment.

### Hardware Dashboard

<p align="center">
  <img src="assets/screenshots/HardWare.png" alt="Hardware Monitoring Dashboard" width="95%">
</p>

### Physical Prototype

<p align="center">
  <img src="assets/media/Make%26Hardware.jpg" alt="Physical Hardware Prototype" width="85%">
</p>

## 14. Project Defense and Demonstration

REPAIR & ARIA was presented and discussed in an academic project defense attended by faculty members and academic supervisors.

The demonstration covered the system architecture, multi-agent coordination, supplier negotiation, optimization, AI assistance, and physical hardware integration.

### Live Project Demonstration

<p align="center">
  <img src="assets/media/defense1.jpg" alt="Project Defense Demonstration 1" width="48%">
  <img src="assets/media/defense2.jpg" alt="Project Defense Demonstration 2" width="48%">
</p>

<p align="center">
  <img src="assets/media/defense3.jpg" alt="Project Defense Demonstration 3" width="48%">
  <img src="assets/media/defense4.jpg" alt="Project Defense Demonstration 4" width="48%">
</p>

### REPAIR & ARIA Development Team

<p align="center">
  <img src="assets/media/Team.jpg" alt="REPAIR & ARIA Project Team" width="85%">
</p>

<p align="center">
  <i>From theoretical concepts to practical implementation: a collaborative journey in Multi-Agent Systems and Agentic AI.</i>
</p>

## 15. Technology Stack

| Technology | Application |
|---|---|
| Python | Simulation and backend |
| JavaScript | Interactive dashboard |
| HTML5 / CSS3 | User interface |
| JSON | Scenario configuration and recording |
| Mermaid | Architecture documentation |
| Arduino C++ | Hardware firmware |
| ESP32 | Infrastructure indicators |
| Arduino UNO | Warehouse alerts |
| USB Serial | Hardware communication |
| Git | Version control |
| GitHub | Project hosting |

## 16. Project Structure

```text
REPAIR-ARIA/
│
├── aria/
├── baseline/
├── dist/
├── firmware/
├── repair/
├── tests/
│
├── assets/
│   ├── screenshots/
│   │   ├── aria.png
│   │   ├── charging-market.png
│   │   ├── dashboard.png
│   │   ├── dispatch-arena.png
│   │   ├── dispatch-arena-company1.png
│   │   ├── dispatch-arena-company2.png
│   │   ├── during simulation.png
│   │   ├── HardWare.png
│   │   ├── negotiation.png
│   │   ├── Recovery.png
│   │   ├── RepairCity.png
│   │   ├── Report1 of Recovery.png
│   │   ├── Report2.png
│   │   ├── scenario-lab.png
│   │   └── Scenarios.png
│   │
│   └── media/
│       ├── Make&Hardware.jpg
│       ├── defense1.jpg
│       ├── defense2.jpg
│       ├── defense3.jpg
│       ├── defense4.jpg
│       └── Team.jpg
│
├── docs/
│
├── arena.py
├── dashboard_server.py
├── hardware_bridge.py
├── experiments.py
├── course_lab.py
├── start_platform.py
├── requirements.txt
├── START_WINDOWS.bat
├── README.md
├── README_AR.md
└── .gitignore
```

## 17. Installation and Setup

### Requirements

- Windows, Linux, or macOS.
- Python 3.10 or newer.
- Git (for cloning the repository).

### Clone the Repository

```bash
git clone https://github.com/ahmedshazlyabouelela/REPAIR-ARIA.git

cd REPAIR-ARIA
```

### Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### Run on Windows

Double-click:

```text
START_WINDOWS.bat
```

Alternatively:

```bash
python start_platform.py
```

The platform starts a local HTTP server and displays the local dashboard address.

Keep the terminal window open while using the platform.

### Run on Linux or macOS

```bash
python3 start_platform.py
```

The core simulation and agent experiments use Python's standard library. Additional dependencies are used for optional USB communication and document export.

## 18. Testing and Verification

The repository includes automated checks and dedicated test modules.

Run the project verification:

```bash
python check_project.py
```

Check firmware compilation and host-side firmware tests:

```bash
python check_project.py --firmware
```

Run the Dispatch Arena and Challenge tests:

```bash
python -m unittest test_arena test_challenge
```

Run the recovery example:

```bash
python repair_agents_part1.py --scenario recovery --verbose
```

Run an experiment:

```bash
python run_experiment.py run --experiment dist/data/protocol_faults.json --out protocol_run.json
```

Compare charging policies:

```bash
python run_experiment.py compare --experiment dist/data/charging_pressure.json --seeds 30 --out paired_runs.json
```

Hardware tests require the appropriate physical boards and USB connections. Host-side firmware tests do not flash microcontrollers.

## 19. Experimental Evaluation

The project includes a configurable experimental framework for comparing simulation policies and evaluating system behavior.

The evaluation framework supports:

- Multiple independent random seeds.
- Policy comparison.
- Service performance analysis.
- Fairness evaluation.
- Sample standard deviation.
- Pareto-front analysis.
- Per-seed result recording.
- JSON export.

Detailed experimental results, configurations, and reproducibility notes will be documented in the `docs/` directory.

## 20. Future Work

Potential directions for further development include:

- Unified multi-region resource allocation.
- Larger-scale heterogeneous multi-agent environments.
- Advanced learning-based agent policies.
- More sophisticated negotiation and bidding strategies.
- Enhanced fairness-aware optimization.
- Real-time sensor integration.
- Additional physical robot integration.
- Improved ARIA retrieval and evaluation.
- Automated experiment orchestration.
- Cloud deployment and remote collaboration.
- Advanced monitoring and observability.

## 21. Academic Context

REPAIR & ARIA was developed as an academic engineering project in Intelligent Agent-Based Systems.

The project brings together concepts from:

- Artificial Intelligence.
- Multi-Agent Systems.
- Agent Architectures.
- Game Theory.
- Operations Research.
- Mathematical Optimization.
- Software Engineering.
- Embedded Systems.

The implementation focuses on connecting theoretical concepts with executable simulations, interactive visualizations, experiments, and physical hardware demonstrations.

## 22. Team and Acknowledgments

**Project Team:** REPAIR & ARIA Development Team

**Team Leadership:** [Team Leader Name]

**Team Members:** See `CONTRIBUTORS.md`.

**Academic Institution:** [University Name]

**Course:** Agent-Based Systems

**Academic Supervision:**

- Prof. Dr. [Supervisor Name]
- Dr. [Course Instructor Name]

We sincerely thank our academic supervisors, faculty members, and everyone who contributed to the development, evaluation, and discussion of this project.

## 23. License and Usage

This repository is intended for academic demonstration and educational purposes.

The licensing status of third-party resources, course materials, and external assets must be respected. No ownership of third-party educational materials is claimed.

A formal open-source license will be added after confirming the rights of all contributors and included resources.

---

<p align="center">
  <b>REPAIR & ARIA</b>
  <br>
  Intelligent Agents. Autonomous Decisions. Optimized Recovery.
  <br><br>
  <i>Bridging Multi-Agent Intelligence, Mathematical Optimization, and Physical Systems.</i>
</p>