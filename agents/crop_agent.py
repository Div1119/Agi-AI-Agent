import os
import json
import google.generativeai as genai

class CropStrategyAgent:
    def __init__(self):
        # Load GEMINI_API_KEY from environment variables
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set.")
        
        # Configure the generative AI library
        genai.configure(api_key=self.api_key)
        
        # Initialize the model (using gemini-2.0-flash as requested)
        self.model = genai.GenerativeModel("gemini-2.0-flash")

    def recommend_crop(self, weather_data: dict, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Analyzes weather conditions and compares suitability/profitability of specified crops.
        
        Parameters:
            weather_data (dict): Weather conditions/predictions.
            crops_list (str): Comma separated list of crops to evaluate.
                
        Returns:
            dict: A dictionary containing:
                - best_crop (str)
                - expected_profit (int)
                - confidence (str)
                - reasoning (str)
        """
        prompt = f"""
Analyze the following weather conditions for a farm and compare the profitability of planting these crops: {crops_list}
- Rain Probability: {weather_data.get('rain_probability')}%
- Temperature: {weather_data.get('temperature')}°C
- Risk Level: {weather_data.get('risk')}
- Preliminary Recommended Crop: {weather_data.get('recommended_crop')}

Return ONLY a valid JSON object with the following fields:
- "best_crop": a string representing the final crop choice (must be chosen from this list: {crops_list}).
- "expected_profit": an integer representing the expected profit in rupees.
- "confidence": a string representing the confidence level ("low", "medium", or "high").
- "reasoning": a single sentence explaining why this crop is the best choice under these weather conditions.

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
            required_keys = ["best_crop", "expected_profit", "confidence", "reasoning"]
            for key in required_keys:
                if key not in data:
                    raise ValueError(f"Missing required field: '{key}' in model output.")
            
            # Ensure expected_profit is formatted as integer
            data["expected_profit"] = int(data["expected_profit"])
            
            return data
            
        except Exception as e:
            print(f"  [Warning] Gemini API crop strategy failed: {e}. Using local fallback crop strategy.")
            best_crop = weather_data.get("recommended_crop", "wheat")
            expected_profit = 35000 if best_crop == "wheat" else (45000 if best_crop == "corn" else 55000)
            fallback_data = {
                "best_crop": best_crop,
                "expected_profit": expected_profit,
                "confidence": "medium",
                "reasoning": f"Locally selected {best_crop} because it matches the weather recommendation and offers stable profits."
            }
            return fallback_data

    def __call__(self, weather_data: dict, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Makes the CropStrategyAgent instance directly callable.
        
        Parameters:
            weather_data (dict): The input weather data.
            crops_list (str): Comma separated list of crops to evaluate.
            
        Returns:
            dict: The crop strategy recommendation dictionary.
        """
        return self.recommend_crop(weather_data, crops_list)
