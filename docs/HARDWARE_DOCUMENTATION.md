# REPAIR & ARIA — Hardware Documentation

## 1. Introduction

The REPAIR & ARIA platform includes a physical hardware demonstration that connects software simulation events to real electronic indicators.

The hardware prototype demonstrates how infrastructure service states and warehouse conditions can be represented physically through microcontrollers, LEDs, and alert devices.

The hardware integration is an important part of connecting the virtual simulation environment with a physical demonstration.

## 2. Hardware Architecture

The prototype uses two microcontroller platforms:

- ESP32.
- Arduino UNO.

Both boards communicate with the software platform through USB serial connections using the hardware communication bridge.

### Hardware Architecture Diagram

```mermaid
flowchart TD
    A[REPAIR Dashboard] --> B[Simulation Events]
    B --> C[Hardware Bridge]

    C --> D[ESP32]
    C --> E[Arduino UNO]

    D --> F[Infrastructure LEDs]
    E --> G[Warehouse Status LED]
    E --> H[Buzzer Alert]
```

## 3. ESP32 — Infrastructure Service Indicators

The ESP32 is used to represent the status of infrastructure services through LED indicators.

The LEDs provide a visual representation of the simulated service conditions.

### Service Indicators

| LED | Represented Service | Purpose |
|---|---|---|
| Yellow LED | Electrical Power | Indicates power service status |
| Blue LED | Water | Indicates water service status |
| Red LED | Telecommunications | Indicates telecommunications status |

The indicators change according to the corresponding events and status updates received from the simulation.

### ESP32 Responsibilities

- Receiving supported status commands.
- Updating infrastructure indicators.
- Representing service availability.
- Reflecting selected simulation events.

## 4. Arduino UNO — Warehouse Monitoring

The Arduino UNO represents warehouse conditions and inventory alerts.

Its physical outputs include:

### Warehouse Status LED

Represents the warehouse operational or inventory status.

### Buzzer

Provides an audible alert when a configured shortage or warning condition occurs.

### Arduino Responsibilities

- Receiving supported warehouse status commands.
- Controlling the warehouse indicator.
- Activating the buzzer for configured alerts.
- Demonstrating the physical representation of warehouse events.

## 5. Hardware Components

The prototype includes the following categories of components:

| Component | Purpose |
|---|---|
| ESP32 | Infrastructure indicators |
| Arduino UNO | Warehouse alerts |
| LEDs | Visual status representation |
| Resistors | LED current limiting where required |
| Buzzer | Audible warning |
| Breadboards | Circuit prototyping |
| Jumper Wires | Electrical connections |
| USB Cables | Programming and serial communication |
| Sensor (if connected) | Environmental measurements |

The exact wiring and pin assignments should follow the final tested firmware and circuit diagram.

## 6. Software-to-Hardware Communication

The hardware communication bridge connects the software simulation to the physical microcontrollers.

The general communication workflow is:

1. A simulation event occurs.
2. The application identifies the relevant hardware state.
3. The hardware bridge prepares a supported command.
4. The command is transmitted through USB serial.
5. The microcontroller receives the command.
6. The corresponding LED or alert device is updated.

### Communication Flow

```mermaid
sequenceDiagram
    participant S as REPAIR Simulation
    participant H as Hardware Bridge
    participant E as ESP32
    participant A as Arduino UNO

    S->>H: Service Status Event
    H->>E: Infrastructure Command
    E->>E: Update LEDs

    S->>H: Warehouse Alert Event
    H->>A: Warehouse Command
    A->>A: Update LED / Buzzer
```

## 7. Hardware Demonstration Scenarios

The physical prototype can demonstrate selected platform events.

### Normal Operation

The service indicators represent the normal operational status of the infrastructure.

### Infrastructure Failure

An affected service indicator reflects the corresponding simulated service state according to the configured mapping.

### Recovery

The indicators can reflect service restoration when the simulation reports a successful recovery.

### Stock Shortage

The warehouse indicator and buzzer demonstrate a configured shortage alert.

### Hardware Demonstration Image

![Hardware Dashboard](../assets/screenshots/HardWare.png)

## 8. Physical Prototype

The physical prototype connects the electronic components through breadboards, jumper wires, and microcontroller boards.

![Physical Hardware Prototype](../assets/media/Make%26Hardware.jpg)

The prototype demonstrates the practical connection between autonomous software decisions and physical electronic indicators.

## 9. Safety and Electrical Considerations

- Use appropriate current-limiting resistors for discrete LEDs.
- Verify voltage compatibility before connecting components.
- Ensure common ground where required by the circuit.
- Avoid connecting loads beyond the microcontroller's current limits.
- Use suitable driver circuits for loads requiring higher current.
- Verify serial communication settings before operation.
- Disconnect power before modifying wiring.

## 10. Limitations

The current hardware prototype is an educational demonstration.

It represents selected simulation events through indicators and alerts. It does not directly operate real infrastructure equipment.

Further work may include:

- Additional environmental sensors.
- Improved hardware feedback.
- Wireless communication.
- Expanded actuator integration.
- Physical robotic demonstrations.
- More detailed electrical schematics.

## 11. Future Improvements

Potential enhancements include:

- Real-time sensor integration.
- Wireless ESP32 communication.
- More advanced infrastructure monitoring.
- Automated hardware diagnostics.
- Expanded physical simulation scenarios.
- Improved fault detection and alert handling.

## 12. Conclusion

The hardware integration demonstrates how a Multi-Agent simulation can be connected to a physical prototype.

By using ESP32 and Arduino UNO, REPAIR & ARIA provides a practical representation of infrastructure service states and warehouse alerts, bridging software simulation and embedded systems.

---

**REPAIR & ARIA — Hardware Documentation**