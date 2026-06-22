# How to Run ARIPAS Haneda Simulation

You have two options to run the simulation:

## Option 1: One-Click Script (Recommended)
1.  Double-click `run_demo.bat` in this folder.
2.  This will open the dashboard in your browser and start the simulation in the terminal automatically.

## Option 2: Manual Execution
You will need two separate terminal windows.

**Terminal 1 (Dashboard):**
```bash
streamlit run dashboard.py
```
*Wait for the browser window to open (http://localhost:8501).*

**Terminal 2 (Simulation):**
```bash
python simulation_jal516.py
```

## What to Watch
1.  **Dashboard**: Watch the **RADAR DISPLAY**.
    *   **T=0 to 200s**: JA722A (Coast Guard) is taxiing.
    *   **T=200s**: JA722A enters Runway 34R. **Runway Status** will turn **RED**.
    *   **T=230s**: JA722A stops on the runway.
    *   **T=400s+**: JAL516 approaches.
2.  **Alerts**:
    *   You will see a **"RUNWAY OCCUPIED"** alert appear.
    *   As JAL516 gets closer, the alert upgrades to **CRITICAL** (Flashing Red).
