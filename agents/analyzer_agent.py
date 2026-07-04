import os
import json
import google.generativeai as genai

class FarmAnalyzerAgent:
    def __init__(self):
        # Load GEMINI_API_KEY from environment variables
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set.")
        
        # Configure the generative AI library
        genai.configure(api_key=self.api_key)
        
        # Initialize the model (using gemini-2.0-flash as it is multimodal and fast)
        self.model = genai.GenerativeModel("gemini-2.0-flash")

    def analyze_file(self, filename: str, mime_type: str, file_bytes: bytes, analysis_type: str, notes: str) -> dict:
        """
        Analyzes farmer-uploaded data or images and outputs structured findings.
        
        Parameters:
            filename (str): Name of the file.
            mime_type (str): MIME type of the file.
            file_bytes (bytes): Binary content of the uploaded file.
            analysis_type (str): The type of analysis requested by the farmer.
            notes (str): Optional comments/observations provided by the farmer.
            
        Returns:
            dict: Structured report containing status_badge, status_color, summary, diagnostic_details, action_items.
        """
        # Determine if the file is an image or text data
        is_image = mime_type.startswith("image/")
        
        text_content = ""
        if not is_image:
            # Attempt to decode text content from files like CSV, TXT, JSON
            try:
                text_content = file_bytes.decode("utf-8", errors="ignore")
            except Exception as e:
                text_content = f"[Binary or unreadable text content: {str(e)}]"

        prompt = f"""
You are an expert agricultural scientist, plant pathologist, and soil agronomy advisor.
Analyze the following uploaded file from a farmer.

File Details:
- Filename: {filename}
- File Type: {mime_type}
- Selected Analysis: {analysis_type}
- Farmer's Notes/Observations: {notes if notes else 'None provided.'}

Your task is to review the file.
- If it is an image, inspect it carefully (e.g. leaves for pests/diseases, soil for quality, crop growth state).
- If it is a data file, read the values (e.g. soil pH, moisture, N-P-K levels, sensor logs) and cross-reference with standard agricultural safety thresholds.

Return ONLY a valid JSON object with the following fields:
- "status_badge": A brief status phrase (e.g., "Healthy Soil", "Blight Disease Detected", "Nitrogen Deficiency", "Optimal Growth"). Max 4 words.
- "status_color": Visual status indicator. Must be exactly one of: "green" (excellent/normal conditions), "yellow" (mild warnings or deficiencies), "red" (disease detected or severe deficiency).
- "summary": A concise 1-2 sentence overview of the primary diagnosis.
- "diagnostic_details": A comprehensive report formatted in clean Markdown. Start directly with headers like '## 🔍 Diagnosis & Analysis' or '## 📊 Nutrient Breakdown' and detail what you see, what it means, and standard expectations.
- "action_items": A JSON list of 3 to 5 clear, concrete, actionable steps the farmer can take immediately (e.g., "Spray copper-based organic fungicide", "Add 2kg/acre of Nitrogen-rich fertilizer", "Increase irrigation frequency to twice daily").

Do not include any explanation, markdown formatting (like ```json), or extra text outside the JSON object.
"""

        try:
            generation_config = {
                "response_mime_type": "application/json"
            }
            
            if is_image:
                # Multimodal request: prompt + image part
                image_part = {
                    "mime_type": mime_type,
                    "data": file_bytes
                }
                response = self.model.generate_content(
                    contents=[prompt, image_part],
                    generation_config=generation_config
                )
            else:
                # Text-only request including data file contents
                full_prompt = f"{prompt}\n\nDATA FILE CONTENT:\n```\n{text_content}\n```"
                response = self.model.generate_content(
                    contents=full_prompt,
                    generation_config=generation_config
                )
                
            text = response.text.strip()
            data = json.loads(text)
            
            # Basic validation
            required = ["status_badge", "status_color", "summary", "diagnostic_details", "action_items"]
            for key in required:
                if key not in data:
                    data[key] = "N/A" if key != "action_items" else []
            
            # Clamp status color
            if data["status_color"] not in ["green", "yellow", "red"]:
                data["status_color"] = "yellow"
                
            return data
            
        except Exception as e:
            # Fallback report in case of API or parsing issues
            print(f"[Warning] Gemini API analysis failed: {str(e)}")
            import traceback
            traceback.print_exc()
            
            # Simple local fallback based on file type
            if is_image:
                badge = "Image Analysis Failed"
                color = "yellow"
                summary = "Failed to communicate with the Gemini API to analyze the image."
                details = f"### ⚠️ Service Connection Issue\nAn error occurred while uploading/analyzing the file: `{str(e)}`.\n\nPlease check that your GEMINI_API_KEY is active and valid, then try again."
                actions = ["Verify API Key in .env", "Check file size and format (JPEG/PNG/WEBP)", "Retry upload"]
            else:
                badge = "Data Analysis Failed"
                color = "yellow"
                summary = "Failed to communicate with the Gemini API to parse the data file."
                details = f"### ⚠️ Service Connection Issue\nAn error occurred while analyzing the data file: `{str(e)}`.\n\n**File Name:** {filename}\n**Preview:**\n```\n{text_content[:400]}...\n```"
                actions = ["Verify API Key in .env", "Ensure file is formatted correctly as CSV or text", "Retry upload"]
                
            return {
                "status_badge": badge,
                "status_color": color,
                "summary": summary,
                "diagnostic_details": details,
                "action_items": actions
            }
