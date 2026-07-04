import os
import sys

# Add the workspace root to sys.path to enable absolute imports
workspace_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if workspace_root not in sys.path:
    sys.path.insert(0, workspace_root)

from memory.db_setup import get_last_5_turns

class FinanceAgent:
    def __init__(self, default_budget: int = 50000):
        self.default_budget = default_budget

    def get_financial_status(self, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Calculates the financial status of the farm based on previous turns.
        
        Returns:
            dict: Financial status containing available money, max seed budget and affordability indicators for crops.
        """
        try:
            # Read previous turns from the SQLite database
            turns = get_last_5_turns()
            
            # Sum up money_spent from the retrieved turns
            total_spent = sum(turn.get("money_spent", 0.0) for turn in turns)
            
            # Calculate available money by subtracting spent money from default budget
            available_money = int(self.default_budget - total_spent)
            
            # Calculate max seed budget (30% of available_money as int)
            max_seed_budget = int(0.30 * available_money)
            
            # Dynamic affordability checks
            status = {
                "available_money": available_money,
                "max_seed_budget": max_seed_budget
            }
            for crop in crops_list.split(','):
                c_name = crop.strip().lower()
                cost = 3000 if c_name == 'wheat' else (5000 if c_name == 'rice' else 4000)
                status[f"can_afford_{c_name}"] = available_money >= cost
            
            return status
            
        except Exception as e:
            raise RuntimeError(f"Error calculating financial status: {str(e)}") from e

    def __call__(self, crops_list: str = "rice, wheat, corn") -> dict:
        """
        Makes the FinanceAgent instance directly callable.
        
        Returns:
            dict: The financial status dictionary.
        """
        return self.get_financial_status(crops_list)

if __name__ == "__main__":
    agent = FinanceAgent()
    try:
        status = agent()
        print("Financial Status calculated successfully:")
        for k, v in status.items():
            print(f"  {k}: {v}")
    except Exception as e:
        print(f"Error: {e}")
