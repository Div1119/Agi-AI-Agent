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

    def get_financial_status(self) -> dict:
        """
        Calculates the financial status of the farm based on previous turns.
        
        Returns:
            dict: Financial status containing:
                - available_money (int)
                - max_seed_budget (int)
                - can_afford_rice (bool)
                - can_afford_wheat (bool)
                - can_afford_corn (bool)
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
            
            # Affordability checks
            can_afford_rice = available_money >= 5000
            can_afford_wheat = available_money >= 3000
            can_afford_corn = available_money >= 4000
            
            return {
                "available_money": available_money,
                "max_seed_budget": max_seed_budget,
                "can_afford_rice": can_afford_rice,
                "can_afford_wheat": can_afford_wheat,
                "can_afford_corn": can_afford_corn
            }
            
        except Exception as e:
            raise RuntimeError(f"Error calculating financial status: {str(e)}") from e

    def __call__(self) -> dict:
        """
        Makes the FinanceAgent instance directly callable.
        
        Returns:
            dict: The financial status dictionary.
        """
        return self.get_financial_status()

if __name__ == "__main__":
    agent = FinanceAgent()
    try:
        status = agent()
        print("Financial Status calculated successfully:")
        for k, v in status.items():
            print(f"  {k}: {v}")
    except Exception as e:
        print(f"Error: {e}")
