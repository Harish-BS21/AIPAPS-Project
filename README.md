# ✈️ AIPAPS (Airborne Intelligent Position Alerting & Prevention System)

Welcome to the **AIPAPS / RIPS (Runway Incursion Prevention System)** project. This repository contains the source code for an advanced runway safety and conflict detection system designed to prevent airport runway incursions and near-misses. 

By integrating multi-sensor data fusion, kinematic predictive models, and safety-critical inhibition logic, AIPAPS acts as a consultative "digital safety net" for air traffic controllers and flight crews.

---

## 🚀 Quick Start (Haneda Airport Simulation Demo)

You can run the simulation and view the radar dashboard in two ways:

### Option 1: One-Click Script (Recommended)
1. Double-click `run_demo.bat` in the root folder.
2. This will automatically open the dashboard in your default web browser (at `http://localhost:8501`) and start the simulation in your terminal.

### Option 2: Manual Execution
You will need two separate terminal windows:

*   **Terminal 1 (Radar Dashboard):**
    ```bash
    streamlit run dashboard.py
    ```
    *Wait for the browser window to open (http://localhost:8501).*

*   **Terminal 2 (Simulation):**
    ```bash
    python simulation_jal516.py
    ```

---

## 🛠️ Key System Components

### 🧠 1. Core Logic (The Brain)
*   **[RIPS_core.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/RIPS_core.py)**: The central decision-making engine. It runs the conflict detection pipeline (`detect_conflicts()`), identifies aircraft locations (On Runway vs. Approaching), and issues alerts. It utilizes:
    *   **Second-Order Kinematic Prediction**: Predicts Time-to-Runway (TTR) taking acceleration/deceleration into account to minimize nuisance warnings.
    *   **Dynamic ROT (Runway Occupancy Time)**: Computes runway occupancy times based on `WakeTurbulenceCategory` (e.g., Heavy vs. Light) adjusted for runway/precipitation conditions.
    *   **Safety Inhibition Logic**: Suppresses warnings when safe action is impossible (e.g., ignoring "STOP" alerts during takeoff if speed is > 80 knots, or landing caution alerts below 50 ft).
*   **[FusionEngine.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/FusionEngine.py)**: Fuses data from cooperative (ADS-B, LDACS/GPS) and non-cooperative (Radar, MLAT) sensors based on variance weights. It also performs integrity cross-checks to detect sensor spoofing or errors.
*   **[CommunicationManager.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/CommunicationManager.py)**: Standardizes transmission protocols and routes alerts (Caution, Warning, Directive) through appropriate channels (LDACS, VDL Mode 2, ACARS) based on latency limits.
*   **[Datatypes.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/Datatypes.py)** & **[Constants.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/Constants.py)**: Provide strict datastructures, enums, physical constants, and ICAO alerting parameters.

### 🎮 2. Simulation Scenarios
The codebase includes pre-configured test scenarios mirroring historical or complex near-misses:
*   **[simulation_jal516.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/simulation_jal516.py)**: Simulates the Haneda Airport Runway Collision (JAL516 vs. Coast Guard Dash-8) on Runway 34R to verify stationary obstacle detection.
*   **[simulation_mumbai.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/simulation_mumbai.py)**: Simulates the Mumbai Runway 27 near-miss to test high-speed takeoff inhibition rules (>80kts V1 regime).
*   **[simulation_austin.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/simulation_austin.py)**: Simulates the Austin-Bergstrom low-visibility/fog CAT III landing approach near-miss.

### 📊 3. Visualization & Output
*   **[dashboard.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/dashboard.py)**: A Streamlit-based Radar display rendering aircraft positions, runways, conflict indicators, and alert priority cards in real-time.
*   **[acars_alerts.log](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/acars_alerts.log)**: The audit log for all transmitted messages, crucial for post-incident investigations.

---

## 🛡️ Verification & Test Suite

The system includes comprehensive automated tests to ensure compliance with safety constraints and algorithmic correctness.

To run the full test suite:
```bash
python run_tests.py
```

*   **[test_aripas_upgrade.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/test_aripas_upgrade.py)**: Tests sensor integrity checks, kinematic TTR correctness, and dynamic ROT.
*   **[verify_scenarios.py](file:///c:/Users/haris/Desktop/AIPAPS%20TEST/verify_scenarios.py)**: A fast verification utility that executes all simulations instantaneously without real-time sleep loops to check if alert states trigger correctly.

---

## 🛑 Fail-Operational Safety & Degradation

AIPAPS is designed with safety-critical redundancy:
1.  **Sensor Failure**: Automatically falls back to Radar + MLAT if ADS-B/GPS telemetry is lost.
2.  **Datalink Failure**: If digital alerting networks fail, controllers use the dashboard to relay standard vocal warnings ("*Runway Occupied, Go Around*").
3.  **System Crash**: The system serves as a consultative layer overlaying primary safety tools (like ASDE-X and RWSL).
