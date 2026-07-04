import os
import sys
import time
import json
import traceback
from dotenv import load_dotenv

# 1) Load .env using dotenv
load_dotenv()

# 2) Set GEMINI_API_KEY in os.environ explicitly (if found in .env)
api_key = os.getenv("GEMINI_API_KEY")
if api_key:
    os.environ["GEMINI_API_KEY"] = api_key
    print("[System] GEMINI_API_KEY has been set in os.environ.")
else:
    print("[System] Warning: GEMINI_API_KEY not found in .env file.")

# Imports from agents and memory
from agents.weather_agent import WeatherAgent
from agents.crop_agent import CropStrategyAgent
from agents.finance_agent import FinanceAgent
from agents.manager_agent import FarmManagerAgent
from memory.db_setup import save_turn, init_db

def run_simulation():
    print("=========================================")
    print("   STARTING 5-DAY FARMING SIMULATION     ")
    print("=========================================")
    
    # Initialize the database and table
    try:
        init_db()
    except Exception as e:
        print(f"[Database Initialization Error] {e}")
        traceback.print_exc()
        return

    # Initialize all agents
    try:
        weather_agent = WeatherAgent()
        crop_agent = CropStrategyAgent()
        finance_agent = FinanceAgent()
        manager_agent = FarmManagerAgent()
        print("[System] All agents initialized successfully.")
    except Exception as e:
        print(f"[Agent Initialization Error] {e}")
        traceback.print_exc()
        print("Please ensure GEMINI_API_KEY is correctly set in your environment.")
        return

    # Track summary stats
    total_spent = 0.0
    total_expected_return = 0.0
    actions_taken = []

    # 3) Run a for loop from day 1 to 5
    for turn in range(1, 6):
        print(f"\n--- Day {turn} ---")
        
        # 4) Inside each iteration wrap everything in try/except and PRINT any exceptions so we can see errors
        try:
            # 5) Call each agent and print results
            print("[WeatherAgent] Simulating weather conditions...")
            weather_report = weather_agent(turn)
            print(f"Weather Report: {json.dumps(weather_report, indent=2)}")
            
            print("[CropStrategyAgent] Analyzing crop profitability...")
            crop_report = crop_agent(weather_report)
            print(f"Crop Report: {json.dumps(crop_report, indent=2)}")
            
            print("[FinanceAgent] Checking financial status...")
            finance_report = finance_agent()
            print(f"Finance Report: {json.dumps(finance_report, indent=2)}")
            
            print("[FarmManagerAgent] Making final farming decision...")
            manager_decision = manager_agent(weather_report, crop_report, finance_report)
            print(f"Final Decision: {json.dumps(manager_decision, indent=2)}")
            
            # Save turn data to database
            print("[Database] Saving turn data...")
            save_turn(
                day=turn,
                weather=json.dumps(weather_report),
                crop=manager_decision.get("action", "wait"),
                money_spent=float(manager_decision.get("estimated_cost", 0.0)),
                profit=float(manager_decision.get("expected_return", 0.0)),
                decision=manager_decision.get("reasoning", "")
            )
            
            # Update summary stats
            total_spent += float(manager_decision.get("estimated_cost", 0.0))
            total_expected_return += float(manager_decision.get("expected_return", 0.0))
            actions_taken.append(manager_decision.get("action", "wait"))
            
        # 6) If any agent fails print the error and continue to next day
        except Exception as e:
            print(f"[Error on Day {turn}] An exception occurred: {e}")
            traceback.print_exc()
            continue
            
        # Print a separator line
        print("-" * 40)
        
        # Add 2 second delay between turns using time.sleep(2)
        if turn < 5:
            time.sleep(2)
            
    # Print a final summary at the end
    print("\n=========================================")
    print("           SIMULATION SUMMARY            ")
    print("=========================================")
    print(f"Total Days Simulated: {len(actions_taken)}")
    print(f"Total Money Spent: {total_spent} rupees")
    print(f"Total Expected Return: {total_expected_return} rupees")
    print(f"Net Profit Expected: {total_expected_return - total_spent} rupees")
    print(f"Decisions Made: {', '.join(actions_taken)}")
    print("=========================================")

if __name__ == "__main__":
    run_simulation()
