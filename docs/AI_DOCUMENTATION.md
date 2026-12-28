# REPAIR & ARIA — AI Documentation

## 1. Introduction

ARIA is the AI assistance component integrated into the REPAIR platform.

It provides a natural-language interface that helps users understand the Multi-Agent System, explore domain-specific knowledge, interpret simulation behavior, and interact with application-specific decision-support capabilities.

ARIA is designed to connect language-based interaction with structured knowledge and computational tools.

## 2. ARIA Architecture

ARIA combines several components:

- Language Model.
- Domain Knowledge Base.
- Retrieval-Augmented Generation (RAG).
- Context Construction.
- Application-Specific Tools.
- Mathematical and Optimization Interfaces.
- Response Generation.

### High-Level Architecture

```mermaid
flowchart TD
    U[User Question] --> I[ARIA Interface]
    I --> Q[Query Processing]

    Q --> R[Knowledge Retrieval]
    R --> K[Domain Knowledge Base]
    K --> C[Relevant Context]

    C --> L[Language Model]
    L --> T[Application Tools]

    T --> O[Optimization and Mathematical Engine]
    O --> L

    L --> A[Generated Response]
    A --> U
```

## 3. Language Model

ARIA uses a language model as its natural-language reasoning and response-generation component.

The model is integrated into the application rather than being described as a general-purpose model trained from scratch.

Its role includes:

- Understanding user questions.
- Interpreting retrieved information.
- Generating natural-language explanations.
- Supporting technical discussions.
- Explaining relevant application results.

**Model identification:** The exact model name, provider, version, and inference configuration must be documented from the actual project configuration and runtime settings.

The model identifier should not be guessed or replaced with an unverified model name.

## 4. Knowledge Base

ARIA uses a domain-specific knowledge base to provide information relevant to the project's academic and technical scope.

The knowledge sources include:

- Stanford CS329Z Engineering AI Agents lecture materials.
- Operations Research lecture materials.
- Course-related academic content.
- REPAIR project documentation and technical reports.

The knowledge base is organized into retrievable information units that can be used to construct relevant context for user questions.

The original educational materials remain subject to their respective copyright and distribution restrictions.

## Educational Knowledge Sources and References

ARIA's domain-specific knowledge is supported by a curated collection of educational and project-related references.

To respect intellectual property rights and the original distribution policies of educational materials, the repository provides links to original learning resources rather than redistributing restricted lecture files.

### Stanford CS329Z — Engineering AI Agents

Stanford educational resources are referenced through their publicly accessible original pages and lecture links, including:

- Official Stanford course resources.
- Public YouTube lecture recordings.
- Original lecture and course pages.

### University Course Materials

Additional knowledge sources include university lecture materials provided with permission from the respective instructors.

### Project Documentation

The assistant also uses project-related technical documentation and knowledge prepared specifically for REPAIR & ARIA.

### Source Directory

See [`KNOWLEDGE_SOURCES.html`](KNOWLEDGE_SOURCES.html) for the organized collection of educational and project reference links.

**Copyright and Attribution:** Original educational materials remain the property of their respective authors and institutions. This repository references the original sources and does not claim ownership of third-party educational content.

## 5. Retrieval-Augmented Generation (RAG)

Retrieval-Augmented Generation combines information retrieval with language generation.

Instead of depending exclusively on the language model's internal knowledge, ARIA can retrieve relevant information from its domain-specific knowledge base.

### RAG Workflow

1. The user submits a question.
2. The application processes the question.
3. Relevant knowledge is retrieved.
4. Retrieved information is assembled into context.
5. The language model receives the question and context.
6. The model generates a response.
7. The response is returned to the user.

```mermaid
flowchart TD
    A[User Query] --> B[Query Processing]
    B --> C[Knowledge Retrieval]
    C --> D[Relevant Documents]
    D --> E[Context Construction]
    E --> F[Language Model]
    F --> G[Generated Answer]
```

### Benefits of RAG

- Access to project-specific knowledge.
- Better grounding in supplied educational content.
- Reduced dependence on model memory alone.
- Ability to update knowledge without retraining the language model.
- Integration of external domain knowledge into responses.

## 6. ARIA Knowledge Domains

ARIA is designed to support questions across several technical areas.

### Multi-Agent Systems

- Agent definitions and characteristics.
- Autonomous behavior.
- Agent cooperation.
- Agent communication.
- Multi-agent coordination.

### Agent Architectures

- BDI Architecture.
- Beliefs.
- Desires.
- Intentions.
- Decision-making and planning.

### Agent Communication

- Contract Net Protocol.
- Call for Proposals.
- Proposals.
- Acceptance and rejection.
- Heartbeats and leases.

### Game Theory

- Strategic interaction.
- Resource competition.
- Auctions.
- Charging allocation.
- VCG mechanisms.

### Operations Research

- Optimization problems.
- Objective functions.
- Constraints.
- Feasibility.
- Resource allocation.
- Multi-objective optimization.

### REPAIR Platform

- Infrastructure services.
- Repair teams.
- Service dependencies.
- Scenario Lab.
- Failure Recovery.
- Resource management.
- Robot Dispatch Arena.

## 7. Application-Specific Tools

ARIA is integrated with application-specific capabilities.

These tools extend the assistant beyond ordinary question answering.

Depending on the available integration, ARIA can support:

- Mathematical calculations.
- Optimization-related operations.
- Feasibility analysis.
- Dispatch decision support.
- Interpretation of simulation results.
- Explanation of selected solutions.

The actual execution of optimization is handled by the relevant application engine, while ARIA provides a natural-language interface for interpreting and explaining the results.

## 8. ARIA and Robot Dispatch Arena

ARIA can assist users in understanding the supplier negotiation and robot allocation process.

The Dispatch Arena evaluates:

- Supplier proposals.
- Robot capabilities.
- Battery constraints.
- Required skills.
- Budget limitations.
- Arrival deadlines.
- Feasible robot combinations.

The optimization engine evaluates candidate solutions according to the selected objective.

ARIA can help explain:

- Why a solution is feasible.
- Which constraints affect a proposal.
- How cost and arrival time influence decisions.
- Why a particular allocation was selected.

```mermaid
flowchart TD
    U[User Request] --> A[ARIA]
    A --> D[Dispatch Application]
    D --> S1[Supplier 1]
    D --> S2[Supplier 2]
    S1 --> E[Feasibility Evaluation]
    S2 --> E
    E --> O[Optimization Engine]
    O --> R[Optimization Result]
    R --> A
    A --> X[Natural Language Explanation]
```

## 9. ARIA and Autonomous Agents

ARIA provides an assistance and interaction layer around the Multi-Agent System.

It can help users understand:

- Agent roles.
- Agent objectives.
- Communication protocols.
- Negotiation outcomes.
- Resource allocation decisions.
- Recovery behavior.

An important architectural distinction is that ARIA does not automatically replace the autonomous agents.

The agents remain responsible for their assigned operational behaviors, while ARIA supports human interaction and understanding through its integrated capabilities.

## 10. Knowledge Preparation and Maintenance

The knowledge preparation workflow includes:

1. Identifying relevant academic and project sources.
2. Extracting usable textual content.
3. Organizing knowledge into retrievable units.
4. Preparing the knowledge base.
5. Integrating retrieval into the assistant.
6. Testing answers against relevant questions.
7. Updating knowledge when project documentation changes.

The exact chunking, embedding, indexing, and retrieval configuration should be documented from the implemented source code.

## 11. Evaluation Considerations

ARIA should be evaluated using representative questions from its supported knowledge domains.

Suggested evaluation dimensions include:

| Dimension | Evaluation Goal |
|---|---|
| Relevance | Does the answer address the question? |
| Grounding | Is the answer supported by retrieved knowledge? |
| Accuracy | Are the technical explanations correct? |
| Completeness | Does the answer cover the important concepts? |
| Tool Usage | Are application tools used appropriately? |
| Robustness | Does the assistant handle unclear questions safely? |

Evaluation should include both academic knowledge questions and questions about actual REPAIR platform behavior.

## 12. Limitations

The assistant's performance depends on:

- Language model capabilities.
- Knowledge base coverage.
- Retrieval quality.
- Context limits.
- Tool availability.
- Accuracy of supplied source material.

A retrieved passage may not always contain the complete answer.

ARIA should communicate uncertainty when the available knowledge or tools are insufficient.

## 13. Future Improvements

Potential future developments include:

- Improved retrieval quality.
- Better document processing.
- Source-aware answers and citations.
- Expanded domain knowledge.
- More advanced tool calling.
- Agent-aware contextual assistance.
- Automated knowledge updates.
- Systematic answer evaluation.
- Improved memory and conversation context.
- Enhanced security and access control.

## 14. Conclusion

ARIA extends REPAIR & ARIA with an intelligent natural-language assistance layer.

By combining a language model, domain-specific knowledge retrieval, and application-specific tools, it helps users understand complex multi-agent behavior and interpret optimization decisions.

Its architecture demonstrates how AI assistance can complement autonomous agents and mathematical decision-making within an integrated engineering platform.

---

**REPAIR & ARIA — AI Documentation**