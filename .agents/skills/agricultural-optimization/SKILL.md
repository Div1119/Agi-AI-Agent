---
name: agricultural-optimization
description: Skills for analyzing weather records, optimizing crop suitability, and simulating manager budget controls on the AgiAI farming platform.
---

# Agricultural Optimization Skill

This skill allows agents to analyze farm logs, evaluate weather conditions, and execute multi-agent simulation loops on the AgiAI smart farming platform.

## Tasks and Workflows

### 1. Formulating Weather Simulations
When creating or checking custom weather CSV logs for simulations, ensure the structure conforms to the following schema:
- `day` (integer, starting at 1)
- `rain_probability` (integer, 0 to 100)
- `temperature` (float, in Celsius)
- `risk` (string: "low", "medium", or "high")
- `recommended_crop` (string: e.g. "rice", "wheat", "corn")

### 2. Evaluating Crop Suitability
Match weather risks against crop characteristics:
- **Rice**: High water requirement. Recommended for high rain probability (>70%) and warm temperatures.
- **Wheat**: Low water requirement. Recommended for low rain probability (<30%) and cool/moderate temperatures.
- **Corn**: Moderate water requirement. Recommended for moderate rain probability (30%-70%) and warm temperatures.

### 3. Financial Budget Management
- Maximum seed budget per turn is strictly **30% of available money**.
- Always check if the cumulative cost of seed purchases remains within the `max_seed_budget` and `available_money` bounds.
- If capital is low, the recommended action is to `"wait"` rather than buying seeds.
