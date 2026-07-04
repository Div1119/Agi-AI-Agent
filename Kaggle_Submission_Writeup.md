# Kaggle AI Agents Capstone: AgiAI Multi-Agent Farming System

## Subtitle
Cooperative Multi-Agent Agricultural Simulator and Farm Diagnostics Platform for Smallholder Farmers

## Track Selection
**Agents for Good** (Optimizing agriculture, public health, or advancing education/helping people)

---

## 1. Problem Statement
Smallholder farmers worldwide face unpredictable weather shifts, climate risks, and volatile market prices. Choosing what crop to plant, when to buy seeds, and how to allocate available cash requires balancing complex risk factors. Traditional agricultural advisory services are often slow, generic, or inaccessible.

**AgiAI** solves this by providing an intelligent, cooperative multi-agent farming manager system that:
- Runs dynamic weather simulations under varying rain probabilities and temperatures.
- Optimizes crop seed selection based on real-time suitability.
- Enforces strict financial safety limits to prevent smallholders from over-leveraging.
- Provides a multimodal image analyzer tool allowing farmers to upload pictures of crops or soil to receive instant diagnostics and action checklists.

---

## 2. Solution Design & Multi-Agent Architecture
The core architecture consists of four specialized, decoupled AI agents cooperating daily to reach a final management decision:

```mermaid
graph TD
    A[WeatherAgent] -->|Simulates weather & recommends crop| B[CropStrategyAgent]
    B -->|Compares profit, checks suitability| D[FarmManagerAgent]
    C[FinanceAgent] -->|Verifies available cash & max budget| D
    D -->|Resolves final action & quantity| E[(SQLite Database Logs)]
    F[Farmer Uploads File/Image] -->|Multimodal Diagnostic Analysis| G[FarmAnalyzerAgent]
```

### The Cooperating Agents:
1. **WeatherAgent**: Utilizes the Gemini 2.0 API to simulate weather hazards (temperature, rain probability, risk levels) dynamically for the day.
2. **CropStrategyAgent**: Evaluates the simulated conditions, compares expected crop suitability and profitability, and proposes the best crop action.
3. **FinanceAgent**: A rule-based agent that monitors the farmer's current cash reserves and establishes a strict, risk-averse maximum seed budget (30% of total capital).
4. **FarmManagerAgent**: The decision-maker. It synthesizes inputs from the other three agents, calculates cost/quantity tradeoffs, makes the final action choice (`buy_crop_seed` or `wait`), and logs results.
5. **FarmAnalyzerAgent**: A multimodal agent executing on the "Upload & Analyze" screen. Farmers can upload field images (e.g. leaf spots, soil dryness) or CSV records, getting back diagnosis details and printable checklists.

---

## 3. Course Concepts Demonstrated
The project demonstrates four key concepts from the Kaggle 5-Day AI Agents Course:

### A. Multi-Agent System (ADK)
Decoupled agent specialization allows for a cleaner code structure and robust fault-tolerance. If a single agent's Gemini API call fails, local fallback logic runs seamlessly, ensuring the simulation never crashes.

### B. Security & Secrets Protection
- Zero hardcoded credentials. All API integrations fetch from environment variables (`GEMINI_API_KEY`).
- Secure SQLite transaction handlers protect against SQL injection when storing logs.
- Sensitive credentials and logs are ignored via `.gitignore`.

### C. Deployability
- **Production-Ready**: The app is built with Flask, standard requirements, and gunicorn configurations for easy deployment to public clouds like Render.
- **Local Tunnels**: Includes `share_server.ps1` to expose the local server securely to the public internet using SSH tunnels, allowing users anywhere to interact with the agent instantly.

### D. Agent Skills
Exposes custom workspace capabilities in `.agents/skills/agricultural-optimization/SKILL.md` to guide future developers and developer agents in executing custom simulation runs.

---

## 4. How to Reproduce & Deploy
### Local Setup:
1. Clone the repository: `git clone https://github.com/Div1119/Agi-AI-Agent`
2. Create a virtual environment and install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set your environment variable:
   ```bash
   $env:GEMINI_API_KEY="your_api_key_here"
   ```
4. Run the application:
   ```bash
   python app.py
   ```

### Deploying to Render:
1. Go to **Render.com** and create a new **Web Service**.
2. Connect your public GitHub repository (`https://github.com/Div1119/Agi-AI-Agent`).
3. Set the build command to `pip install -r requirements.txt` and start command to `gunicorn app:app`.
4. In Environment Variables, add `GEMINI_API_KEY` with your Google Gemini API key.
5. Deploy!
