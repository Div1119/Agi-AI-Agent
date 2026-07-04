# Agi-AI-Agent — Kaggriculture Multi-Agent Farming System

A multi-agent AI system built for the **Google x Kaggle 5-Day AI Agents Intensive Capstone**.

---

## Description
Agi-AI-Agent is an automated farming simulation workspace that leverages a collaborative multi-agent setup. Each day of the simulation, multiple AI and rule-based agents work in tandem to evaluate weather reports, analyze crop-specific profitability parameters, calculate budget constraints, make optimal purchase choices, and log the execution history in a persistent SQLite database.

---

## Agent Architecture

The multi-agent workflow operates in a sequential, decoupled chain of responsibilities:

```
                  ┌────────────────────────┐
                  │      WeatherAgent      │
                  └───────────┬────────────┘
                              │ Sends weather conditions
                              ▼
                  ┌────────────────────────┐
                  │   CropStrategyAgent    │
                  └───────────┬────────────┘
                              │ Recommends best crops
                              ▼
   ┌───────────────────────────────────────────────────────┐
   │                     FinanceAgent                      │
   │ (Tracks SQLite history & verifies seed affordability) │
   └──────────────────────────┬────────────────────────────┘
                              │ Transmits all reports
                              ▼
                  ┌────────────────────────┐
                  │    FarmManagerAgent    │
                  └───────────┬────────────┘
                              │ Makes final seed purchases
                              ▼
                  ┌────────────────────────┐
                  │    SQLite database     │
                  │       (farm_log)       │
                  └────────────────────────┘
```

### 1. WeatherAgent
- **Model**: `gemini-2.0-flash`
- **Responsibility**: Simulates weather statistics (probability of rain, temperature, risk profile, and initial crop recommendation) for any day of the simulation.

### 2. CropStrategyAgent
- **Model**: `gemini-2.0-flash`
- **Responsibility**: Analyzes the weather metrics from the `WeatherAgent` to compute expected crop profitability comparisons for rice, wheat, and corn.

### 3. FinanceAgent
- **Type**: Rule-based Agent
- **Responsibility**: Queries the historical records from the SQLite database to compute current available balance (starting from a default budget of 50,000 rupees), tracks seed budget constraints (30% cap of available balance), and determines purchase affordability for each seed type.

### 4. FarmManagerAgent
- **Model**: `gemini-2.0-flash`
- **Responsibility**: Acts as the ultimate decision-maker. Receives reports from the other three agents, analyzes risks, constraints, and profits, and outputs the optimal purchase action, seed quantity, estimated cost, and expected returns.

### 5. FarmAnalyzerAgent [NEW]
- **Model**: `gemini-2.0-flash` (Multimodal)
- **Responsibility**: Runs a deep diagnostic review of user-uploaded files. It accepts soil metrics data files (CSV, JSON, TXT) and leaf or crop photos (PNG, JPG, WEBP), performs diagnostic comparisons or visual health checkups, and compiles a comprehensive Markdown report with status badges and an interactive action checklist for the farmer.

---

## Memory Design
All simulation history is logged inside a persistent SQLite database (`memory/farm.db`). It contains the `farm_log` table configured with the following schema:

| Column | Type | Description |
| :--- | :--- | :--- |
| `id` | `INTEGER` | Primary Key (Auto-Incrementing) |
| `day` | `INTEGER` | The day of the simulation turn |
| `weather_data` | `TEXT` | JSON string containing simulated weather details |
| `crop_chosen` | `TEXT` | The final crop action taken (e.g. `buy_wheat_seed`) |
| `money_spent` | `REAL` | Total seed purchase cost in rupees |
| `profit_earned` | `REAL` | Expected return on harvest in rupees |
| `decision_made` | `TEXT` | The reasoning/explanation behind the manager's decision |
| `timestamp` | `TEXT` | ISO-formatted datetime string for record insertion |

---

## Tech Stack
* **Python 3.14**: Execution runtime
* **Gemini 2.0 Flash**: Large Language Model for AI agents
* **Google Generative AI SDK**: python library (`google-generativeai`) to connect with Gemini API
* **SQLite**: Local relational database engine
* **Antigravity IDE**: Development workspace environment

---

## How to Run Locally

1. **Clone or navigate** to the root workspace folder:
   ```bash
   cd Agi-AI-Agent
   ```

2. **Configure Environment Variables**:
   Create a `.env` file in the root folder with your Google Gemini API key:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key_here
   ```

3. **Run the CLI Simulation**:
   Execute the orchestrator CLI script:
   ```bash
   python main.py
   ```

4. **Run the Interactive Web Server**:
   Execute the Flask web app script:
   ```bash
   python app.py
   ```
   Open `http://localhost:5000` in your browser.

5. **Access Remotely (Local Network Sharing)**:
   Because the server binds to `0.0.0.0`, you can access the application from any device on your local Wi-Fi network (like your phone or tablet):
   - Find your computer's IP (open command prompt and run `ipconfig`, look for IPv4 Address e.g., `192.168.1.XX`).
   - Navigate to `http://192.168.1.XX:5000` on any device connected to the same network.

---

## Sample Output
```text
=========================================
   STARTING 5-DAY FARMING SIMULATION     
=========================================
[System] GEMINI_API_KEY loaded successfully.
[System] All agents initialized successfully.

--- Day 1 ---
[WeatherAgent] Simulating weather conditions...
Weather Report: {
  "rain_probability": 17,
  "temperature": 22.5,
  "risk": "medium",
  "recommended_crop": "wheat"
}
[CropStrategyAgent] Analyzing crop profitability...
Crop Report: {
  "best_crop": "wheat",
  "expected_profit": 46666,
  "confidence": "high",
  "reasoning": "Wheat offers stable profitability under medium weather risk and 22.5C temperature."
}
[FinanceAgent] Checking financial status...
Finance Report: {
  "available_money": 50000,
  "max_seed_budget": 15000,
  "can_afford_rice": true,
  "can_afford_wheat": true,
  "can_afford_corn": true
}
[FarmManagerAgent] Making final farming decision...
Final Decision: {
  "action": "buy_wheat_seed",
  "quantity": 4,
  "estimated_cost": 12000,
  "expected_return": 46666,
  "reasoning": "Purchased 4 units of wheat seed to maximize returns within the max seed budget constraint."
}
[Database] Saving turn data...
----------------------------------------

...

=========================================
           SIMULATION SUMMARY            
=========================================
Total Days Simulated: 5
Total Money Spent: 25000.0 rupees
Total Expected Return: 94999.0 rupees
Net Profit Expected: 69999.0 rupees
Decisions Made: buy_wheat_seed, buy_corn_seed, buy_rice_seed, buy_wheat_seed, buy_corn_seed
=========================================
```
