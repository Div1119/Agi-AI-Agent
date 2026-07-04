import os
import json
import google.generativeai as genai

class WeatherAgent:
    def __init__(self):
        # Load GEMINI_API_KEY from environment variables
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set.")
        
        # Configure the generative AI library
        genai.configure(api_key=self.api_key)
        
        # Initialize the model (using gemini-2.0-flash as requested)
        self.model = genai.GenerativeModel("gemini-2.0-flash")

    def simulate_weather(self, day: int, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Simulates the weather for the farm on a given day.
        
        Parameters:
            day (int): The day number.
            crops_list (str): Comma separated list of crops to evaluate.
            
        Returns:
            dict: A dictionary containing:
                - rain_probability (int, 0-100)
                - temperature (float, in Celsius)
                - risk (str, 'low', 'medium', or 'high')
                - recommended_crop (str, recommended crop from crops_list)
        """
        prompt = f"""
Simulate weather conditions for a farm on day {day}.
Return ONLY a valid JSON object with the following fields:
- "rain_probability": an integer between 0 and 100 representing the probability of rain.
- "temperature": a number representing the temperature in Celsius.
- "risk": a string representing the risk level ("low", "medium", or "high").
- "recommended_crop": a string representing the recommended crop (must be chosen from this list: {crops_list}).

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
            required_keys = ["rain_probability", "temperature", "risk", "recommended_crop"]
            for key in required_keys:
                if key not in data:
                    raise ValueError(f"Missing required field: '{key}' in model output.")
            
            return data
            
        except Exception as e:
            # Local fallback simulation in case of API failure (e.g. Quota Exceeded)
            print(f"  [Warning] Gemini API simulation failed: {e}. Using local fallback weather simulation.")
            crops = ["rice", "wheat", "corn"]
            risks = ["low", "medium", "high"]
            fallback_data = {
                "rain_probability": int((day * 17) % 100),
                "temperature": round(20.0 + (day * 2.5) % 15, 1),
                "risk": risks[day % len(risks)],
                "recommended_crop": crops[day % len(crops)]
            }
            return fallback_data

    def __call__(self, day: int, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Makes the WeatherAgent instance directly callable.
        
        Parameters:
            day (int): The day number.
            crops_list (str): Comma separated list of crops to evaluate.
            
        Returns:
            dict: The weather simulation dictionary.
        """
        return self.simulate_weather(day, crops_list)

