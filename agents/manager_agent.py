import os
import json
import google.generativeai as genai

class FarmManagerAgent:
    def __init__(self):
        # Load GEMINI_API_KEY from environment variables
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set.")
        
        # Configure the generative AI library
        genai.configure(api_key=self.api_key)
        
        # Initialize the model (using gemini-2.0-flash as requested)
        self.model = genai.GenerativeModel("gemini-2.0-flash")

    def make_decision(self, weather_report: dict, crop_report: dict, finance_report: dict, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Acts as a farm manager and makes a final farming decision based on weather, crop, and financial reports.
        
        Parameters:
            weather_report (dict): Weather conditions/predictions.
            crop_report (dict): Recommendations and suitability calculations.
            finance_report (dict): Available budget and seed affordabilities.
            crops_list (str): Comma separated list of crops to evaluate.
            
        Returns:
            dict: A dictionary containing:
                - action (str, e.g. 'buy_rice_seed')
                - quantity (int)
                - estimated_cost (int)
                - expected_return (int)
                - reasoning (str)
        """
        prompt = f"""
You are an expert farm manager. Based on the following farm status reports, make the final farming decision for the current day:

WEATHER REPORT:
{json.dumps(weather_report, indent=2)}

CROP STRATEGY REPORT:
{json.dumps(crop_report, indent=2)}

FINANCIAL REPORT:
{json.dumps(finance_report, indent=2)}

Make a decision that maximizes profit while staying within the financial boundaries (max_seed_budget and available_money) and mitigating weather risk.

Return ONLY a valid JSON object with the following fields:
- "action": a string describing the action to take (e.g., "buy_X_seed" where X is a crop from this list: {crops_list}, or "wait").
- "quantity": an integer representing the quantity of seeds or resources to buy/use (0 if action is "wait").
- "estimated_cost": an integer representing the total estimated cost in rupees.
- "expected_return": an integer representing the expected return/profit in rupees.
- "reasoning": a single sentence explaining the rationale behind this final decision.

Do not include any explanation, markdown formatting (like ```json), or extra text outside the JSON object.
"""
        try:
            # Request application/json structure to ensure format consistency
            generation_config = {
                "response_mime_type": "application/json"
            }
            
            response = self.model.generate_content(prompt, generation_config=generation_config)
            text = response.text.strip()
            
            # Parse the JSON response
            data = json.loads(text)
            
            # Simple validation to ensure fields are present
            required_keys = ["action", "quantity", "estimated_cost", "expected_return", "reasoning"]
            for key in required_keys:
                if key not in data:
                    raise ValueError(f"Missing required field: '{key}' in model output.")
            
            # Ensure types are correct
            data["quantity"] = int(data["quantity"])
            data["estimated_cost"] = int(data["estimated_cost"])
            data["expected_return"] = int(data["expected_return"])
            
            return data
            
        except Exception as e:
            print(f"  [Warning] Gemini API decision making failed: {e}. Using local fallback manager decision.")
            best_crop = crop_report.get("best_crop", "wheat")
            
            costs = {"rice": 5000, "wheat": 3000, "corn": 4000}
            cost_per_unit = costs.get(best_crop, 3000)
            
            available_money = finance_report.get("available_money", 50000)
            max_seed_budget = finance_report.get("max_seed_budget", 15000)
            
            max_qty_budget = max_seed_budget // cost_per_unit
            max_qty_money = available_money // cost_per_unit
            quantity = min(max_qty_budget, max_qty_money)
            if quantity < 1:
                quantity = 1 if available_money >= cost_per_unit else 0
            
            estimated_cost = quantity * cost_per_unit
            
            if quantity > 0:
                action = f"buy_{best_crop}_seed"
                expected_profit = crop_report.get("expected_profit", 40000)
                expected_return = int(expected_profit * (quantity / 3.0))
                reasoning = f"Locally decided to purchase {quantity} units of {best_crop} seed within budget."
            else:
                action = "wait"
                estimated_cost = 0
                expected_return = 0
                reasoning = "Not enough available money to buy seeds; waiting for next turn."
                
            fallback_data = {
                "action": action,
                "quantity": quantity,
                "estimated_cost": estimated_cost,
                "expected_return": expected_return,
                "reasoning": reasoning
            }
            return fallback_data

    def __call__(self, weather_report: dict, crop_report: dict, finance_report: dict, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Makes the FarmManagerAgent instance directly callable.
        
        Parameters:
            weather_report (dict): Weather conditions/predictions.
            crop_report (dict): Recommendations and suitability calculations.
            finance_report (dict): Available budget and seed affordabilities.
            crops_list (str): Comma separated list of crops to evaluate.
            
        Returns:
            dict: The final decision dictionary.
        """
        return self.make_decision(weather_report, crop_report, finance_report, crops_list)
