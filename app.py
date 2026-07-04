import os
import sys
import time
import json
import sqlite3
import traceback
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template_string, request

# Add project root directory to path to resolve absolute imports correctly
project_root = os.path.dirname(os.path.abspath(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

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
try:
    from agents.weather_agent import WeatherAgent
    from agents.crop_agent import CropStrategyAgent
    from agents.finance_agent import FinanceAgent
    from agents.manager_agent import FarmManagerAgent
    from agents.analyzer_agent import FarmAnalyzerAgent
    from memory.db_setup import save_turn, init_db, DB_PATH, save_analysis, get_analysis_history, delete_analysis
except ImportError as e:
    print(f"[Import Error] Failed to import agents or memory modules: {e}")
    sys.exit(1)

# Initialize Flask app
app = Flask(__name__)

# --- CORS Filter ---
@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
    return response

# --- Database helpers ---
def reset_db():
    """
    Clears the farm_log database table so that each simulation run starts with a clean slate
    (available money resets to the default 50,000 rupees budget).
    """
    init_db()  # Ensure database and table are initialized
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM farm_log")
    conn.commit()
    conn.close()
    print("[Database] farm_log table cleared successfully.")

def get_db_turns():
    """
    Retrieves all turn records stored in farm_log sorted by day in ascending order.
    """
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT day, weather_data, crop_chosen, money_spent, profit_earned, decision_made, timestamp
        FROM farm_log
        ORDER BY day ASC
    """)
    rows = cursor.fetchall()
    turns = [dict(row) for row in rows]
    conn.close()
    return turns

def parse_db_turn(turn):
    """
    Parses database columns into standard formats. Supports both raw values and serialized JSON
    to maintain compatibility with alternative run methods (like main.py).
    """
    # 1. Weather
    weather = {}
    weather_data_raw = turn.get("weather_data", "")
    try:
        weather = json.loads(weather_data_raw)
    except Exception:
        weather = {
            "rain_probability": "N/A",
            "temperature": "N/A",
            "risk": "unknown",
            "recommended_crop": weather_data_raw if weather_data_raw else "unknown"
        }
        
    # 2. Crop
    crop = {}
    crop_chosen_raw = turn.get("crop_chosen", "")
    try:
        crop = json.loads(crop_chosen_raw)
    except Exception:
        crop_name = crop_chosen_raw.replace("buy_", "").replace("_seed", "")
        crop = {
            "best_crop": crop_name if crop_name else "unknown",
            "expected_profit": int(turn.get("profit_earned", 0)),
            "confidence": "medium",
            "reasoning": f"Calculated planting suitability for crop type: {crop_name}."
        }
        
    # 3. Manager
    manager = {}
    decision_made_raw = turn.get("decision_made", "")
    try:
        manager = json.loads(decision_made_raw)
    except Exception:
        manager = {
            "action": turn.get("crop_chosen", "wait"),
            "quantity": 1 if turn.get("money_spent", 0) > 0 else 0,
            "estimated_cost": int(turn.get("money_spent", 0)),
            "expected_return": int(turn.get("profit_earned", 0)),
            "reasoning": decision_made_raw if decision_made_raw else "Farming manager action chosen based on conditions."
        }
        
    return {
        "day": turn.get("day"),
        "weather": weather,
        "crop": crop,
        "manager": manager
    }

def reconstruct_turns_data(db_turns):
    """
    Iterates through the DB turns list, parses records, and dynamically reconstructs the financial status
    reports for each day using the cumulative money spent.
    """
    reconstructed = []
    available_money = 50000
    for turn in db_turns:
        parsed = parse_db_turn(turn)
        
        # Calculate daily budgets
        max_seed_budget = int(0.30 * available_money)
        can_afford_rice = available_money >= 5000
        can_afford_wheat = available_money >= 3000
        can_afford_corn = available_money >= 4000
        
        finance = {
            "available_money": available_money,
            "max_seed_budget": max_seed_budget,
            "can_afford_rice": can_afford_rice,
            "can_afford_wheat": can_afford_wheat,
            "can_afford_corn": can_afford_corn
        }
        
        parsed["finance"] = finance
        
        # Update available budget for next turn simulation
        money_spent = float(turn.get("money_spent", 0.0))
        available_money = int(available_money - money_spent)
        
        reconstructed.append(parsed)
        
    return reconstructed

# --- Templates Architecture ---

def base_layout(title, content_html, active_tab):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title} - AgiAI</title>
    <!-- Google Fonts Poppins (headings) and Inter (body) -->
    <link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        :root {{
            --bg-color: #08120e;
            --primary-color: #1B4332;
            --accent-color: #52B788;
            --accent-hover: #40916C;
            --text-white: #ffffff;
            --text-muted: #D8F3DC;
            --profit-gold: #FFD700;
            --card-bg: rgba(27, 67, 50, 0.45);
            --border-color: rgba(82, 183, 136, 0.25);
        }}
        html, body {{
            overflow-x: hidden;
            width: 100%;
            position: relative;
        }}
        body {{
            font-family: 'Inter', sans-serif;
            background-color: var(--bg-color);
            background-image: 
                radial-gradient(at 0% 0%, rgba(27, 67, 50, 0.55) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(8, 28, 21, 0.55) 0px, transparent 50%);
            color: var(--text-white);
            min-height: 100vh;
            padding-top: 70px;
            display: flex;
            flex-direction: column;
        }}
        h1, h2, h3, h4, h5, h6 {{
            font-family: 'Poppins', sans-serif;
            font-weight: 700;
        }}
        
        /* Fixed Navigation */
        .navbar {{
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 70px;
            background: rgba(27, 67, 50, 0.92);
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
            border-bottom: 1px solid rgba(82, 183, 136, 0.25);
            z-index: 1000;
            transition: all 0.3s ease;
        }}
        .nav-container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 0 1.5rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            height: 100%;
        }}
        .logo {{
            font-family: 'Poppins', sans-serif;
            font-size: 1.6rem;
            font-weight: 800;
            color: #fff;
            text-decoration: none;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }}
        .hamburger {{
            display: none;
            flex-direction: column;
            justify-content: space-between;
            width: 26px;
            height: 18px;
            background: transparent;
            border: none;
            cursor: pointer;
            padding: 0;
            z-index: 1001;
        }}
        .hamburger .bar {{
            width: 100%;
            height: 3px;
            background-color: #fff;
            border-radius: 10px;
            transition: all 0.3s ease;
        }}
        .nav-menu {{
            display: flex;
            list-style: none;
            margin: 0;
            padding: 0;
            gap: 2rem;
        }}
        .nav-link {{
            color: rgba(255, 255, 255, 0.85);
            text-decoration: none;
            font-weight: 600;
            font-size: 1rem;
            transition: color 0.3s ease;
            padding: 0.5rem 0;
            position: relative;
        }}
        .nav-link:hover, .nav-link.active {{
            color: var(--accent-color);
        }}
        .nav-link::after {{
            content: '';
            position: absolute;
            width: 0%;
            height: 2px;
            bottom: 0;
            left: 0;
            background-color: var(--accent-color);
            transition: width 0.3s ease;
        }}
        .nav-link:hover::after, .nav-link.active::after {{
            width: 100%;
        }}
        
        /* Container */
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 2.5rem 1.5rem;
            width: 100%;
            flex-grow: 1;
        }}
        
        /* Glassmorphism Cards */
        .glass-card {{
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
            border-radius: 16px;
            padding: 2rem;
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4);
            transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1), border-color 0.3s ease, box-shadow 0.3s ease;
        }}
        .glass-card:hover {{
            transform: translateY(-5px);
            border-color: rgba(82, 183, 136, 0.45);
            box-shadow: 0 12px 40px rgba(82, 183, 136, 0.2);
        }}
        
        /* Buttons */
        .btn {{
            min-height: 48px;
            padding: 0.75rem 1.5rem;
            font-family: 'Poppins', sans-serif;
            font-weight: 700;
            font-size: 1rem;
            border-radius: 8px;
            border: none;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 0.5rem;
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            text-decoration: none;
        }}
        .btn-primary {{
            background: linear-gradient(135deg, var(--accent-color) 0%, #40916c 100%);
            color: #081c15;
            box-shadow: 0 4px 14px rgba(82, 183, 136, 0.4);
        }}
        .btn-primary:hover {{
            background: linear-gradient(135deg, #74c69d 0%, var(--accent-color) 100%);
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(82, 183, 136, 0.6);
        }}
        .btn-primary:active {{
            transform: translateY(0);
        }}
        .btn-primary:disabled {{
            background: #2d3748;
            color: #a0aec0;
            cursor: not-allowed;
            box-shadow: none;
            transform: none;
        }}
        
        footer {{
            text-align: center;
            padding: 2rem;
            color: rgba(216, 243, 220, 0.6);
            font-size: 0.9rem;
            border-top: 1px solid rgba(82, 183, 136, 0.1);
            margin-top: auto;
        }}
        
        /* Mobile Breakpoints & Responsive Design */
        @media (max-width: 768px) {{
            .navbar {{
                height: 60px;
            }}
            body {{
                padding-top: 60px;
            }}
            .hamburger {{
                display: flex;
            }}
            .nav-menu {{
                position: fixed;
                top: 60px;
                left: -100%;
                width: 100%;
                height: calc(100vh - 60px);
                background: rgba(8, 18, 14, 0.98);
                flex-direction: column;
                align-items: center;
                justify-content: center;
                gap: 2.5rem;
                transition: left 0.3s ease;
                border-top: 1px solid rgba(82, 183, 136, 0.15);
            }}
            .nav-menu.active {{
                left: 0;
            }}
            .nav-link {{
                font-size: 1.5rem;
            }}
            .hamburger.active .bar:nth-child(1) {{
                transform: translateY(7px) rotate(45deg);
            }}
            .hamburger.active .bar:nth-child(2) {{
                opacity: 0;
            }}
            .hamburger.active .bar:nth-child(3) {{
                transform: translateY(-7px) rotate(-45deg);
            }}
            .container {{
                padding: 1.5rem 1rem;
            }}
            .btn {{
                width: 100%;
            }}
        }}
    </style>
</head>
<body>
    <nav class="navbar">
        <div class="nav-container">
            <a href="/" class="logo">🌾 AgiAI</a>
            <button class="hamburger" id="hamburger-btn" aria-label="Toggle Navigation">
                <span class="bar"></span>
                <span class="bar"></span>
                <span class="bar"></span>
            </button>
            <ul class="nav-menu" id="nav-menu">
                <li><a href="/" class="nav-link {'active' if active_tab == 'home' else ''}">Home</a></li>
                <li><a href="/dashboard" class="nav-link {'active' if active_tab == 'dashboard' else ''}">Dashboard</a></li>
                <li><a href="/analyzer" class="nav-link {'active' if active_tab == 'analyzer' else ''}">Farm Analyzer</a></li>
                <li><a href="/about" class="nav-link {'active' if active_tab == 'about' else ''}">About</a></li>
            </ul>
        </div>
    </nav>
    
    <div class="container">
        {content_html}
    </div>
    
    <footer>
        &copy; 2026 AgiAI Multi-Agent Farming System • Built with Flask & Gemini AI
    </footer>
    
    <script>
        document.getElementById('hamburger-btn').addEventListener('click', function() {{
            this.classList.toggle('active');
            document.getElementById('nav-menu').classList.toggle('active');
        }});
    </script>
</body>
</html>
"""

# --- Page layouts ---

LANDING_HTML = """
<style>
    .hero {
        text-align: center;
        padding: 5rem 1rem 3rem 1rem;
        max-width: 800px;
        margin: 0 auto;
    }
    .hero h1 {
        font-size: 3rem;
        line-height: 1.2;
        margin-bottom: 1.5rem;
        background: linear-gradient(135deg, #ffffff 0%, var(--accent-color) 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .hero-subtitle {
        font-size: 1.2rem;
        color: var(--text-muted);
        line-height: 1.6;
        margin-bottom: 2rem;
    }
    
    /* Counters styling */
    .counters-section {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
        gap: 1.5rem;
        margin: 3rem 0;
    }
    .counter-card {
        text-align: center;
        padding: 2.5rem 1.5rem;
    }
    .counter-val {
        font-size: 3rem;
        font-weight: 800;
        color: var(--accent-color);
        margin-bottom: 0.5rem;
    }
    .counter-label {
        font-size: 1.1rem;
        font-weight: 500;
        color: var(--text-muted);
    }
    
    /* Feature cards */
    .features-section {
        margin: 5rem 0 3rem 0;
    }
    .section-header {
        text-align: center;
        margin-bottom: 3rem;
    }
    .section-header h2 {
        font-size: 2.2rem;
        margin-bottom: 1rem;
    }
    .section-header p {
        color: var(--text-muted);
        font-size: 1.1rem;
    }
    .features-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
        gap: 2rem;
    }
    .feature-card {
        padding: 2rem 1.5rem;
        display: flex;
        flex-direction: column;
        gap: 1rem;
    }
    .feature-icon {
        font-size: 2.5rem;
    }
    .feature-title {
        font-size: 1.25rem;
        font-weight: 700;
    }
    .feature-desc {
        font-size: 0.95rem;
        color: var(--text-muted);
        line-height: 1.5;
    }
    
    @media (max-width: 768px) {
        .hero h1 {
            font-size: 2rem;
        }
        .hero {
            padding: 3rem 0.5rem 2rem 0.5rem;
        }
        .features-grid, .counters-section {
            grid-template-columns: 1fr;
        }
    }
</style>

<div class="hero">
    <h1 id="typewriter-text" style="min-height: 7.5rem;"></h1>
    <p class="hero-subtitle">Optimize agricultural strategies, mitigate weather risks, and maximize profitability using cooperative AI agents, or upload data/images for custom farm diagnostics.</p>
    <div style="display: flex; gap: 1rem; justify-content: center; flex-wrap: wrap; margin-top: 1rem;">
        <a href="/dashboard" class="btn btn-primary" style="font-size: 1.1rem; padding: 0.9rem 2.2rem;">Launch Simulation &rarr;</a>
        <a href="/analyzer" class="btn" style="font-size: 1.1rem; padding: 0.9rem 2.2rem; background: rgba(82, 183, 136, 0.12); color: var(--accent-color); border: 1px solid rgba(82, 183, 136, 0.35);">Upload & Analyze Farm &rarr;</a>
    </div>
</div>

<section class="counters-section">
    <div class="counter-card glass-card">
        <div class="counter-val" data-target="4" id="counter-agents">0</div>
        <div class="counter-label">🤖 AI Agents Cooperating</div>
    </div>
    <div class="counter-card glass-card">
        <div class="counter-val" data-target="5" id="counter-days">0</div>
        <div class="counter-label">📅 Days Logged Simulation</div>
    </div>
    <div class="counter-card glass-card">
        <div class="counter-val" data-target="250000" data-prefix="₹" id="counter-profit">0</div>
        <div class="counter-label">💰 Maximum Profit Potential</div>
    </div>
</section>

<section class="features-section">
    <div class="section-header">
        <h2>Smart Farming Powered by Cooperating AI</h2>
        <p>A multi-agent farming simulation built to optimize daily farming strategies.</p>
    </div>
    <div class="features-grid">
        <div class="feature-card glass-card">
            <span class="feature-icon">🌦️</span>
            <h3 class="feature-title">Weather Intelligence</h3>
            <p class="feature-desc">WeatherAgent simulates temperature, rain probabilities, and crop risk factors using Gemini 2.0.</p>
        </div>
        <div class="feature-card glass-card">
            <span class="feature-icon">🌱</span>
            <h3 class="feature-title">Crop Analytics</h3>
            <p class="feature-desc">CropStrategyAgent checks crop profitability (Rice, Wheat, Corn) matching current weather.</p>
        </div>
        <div class="feature-card glass-card">
            <span class="feature-icon">💰</span>
            <h3 class="feature-title">Budget Control</h3>
            <p class="feature-desc">FinanceAgent ensures seed purchases are affordable by managing capital and tracking spent cash.</p>
        </div>
        <div class="feature-card glass-card">
            <span class="feature-icon">🧠</span>
            <h3 class="feature-title">AI Decisions</h3>
            <p class="feature-desc">FarmManagerAgent resolves final agricultural decisions to maximize return and minimize risk.</p>
        </div>
    </div>
</section>

<script>
    // JS Typewriter effect
    const text = "The Future of Smart Farming is Here";
    const el = document.getElementById("typewriter-text");
    if (el) {
        el.innerHTML = "";
        let i = 0;
        function type() {
            if (i < text.length) {
                el.innerHTML += text.charAt(i);
                i++;
                setTimeout(type, 80);
            }
        }
        type();
    }
    
    // JS Count Up Animation
    function animateCounters() {
        const counters = [
            { id: 'counter-agents', target: 4, speed: 25 },
            { id: 'counter-days', target: 5, speed: 20 },
            { id: 'counter-profit', target: 250000, speed: 1.5, prefix: '₹' }
        ];
        
        counters.forEach(c => {
            const el = document.getElementById(c.id);
            if (!el) return;
            const prefix = c.prefix || '';
            let count = 0;
            const step = c.target / 100;
            
            const update = () => {
                count += step;
                if (count < c.target) {
                    el.innerText = prefix + Math.floor(count).toLocaleString();
                    setTimeout(update, c.speed);
                } else {
                    el.innerText = prefix + c.target.toLocaleString();
                }
            };
            update();
        });
    }
    document.addEventListener("DOMContentLoaded", animateCounters);
</script>
"""

DASHBOARD_HTML = """
<style>
    /* Stats Bar */
    .stats-bar {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
        gap: 1.5rem;
        margin-bottom: 2.5rem;
    }
    .stat-card {
        display: flex;
        flex-direction: column;
        gap: 0.5rem;
        padding: 1.5rem;
    }
    .stat-label {
        font-size: 0.85rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: var(--text-muted);
        font-weight: 600;
    }
    .stat-val {
        font-size: 1.8rem;
        font-weight: 800;
    }
    
    /* Control box */
    .dashboard-controls {
        text-align: center;
        padding: 2.5rem 1.5rem;
        margin-bottom: 2.5rem;
    }
    .btn-run {
        font-size: 1.2rem;
        padding: 1rem 2.5rem;
        background: linear-gradient(135deg, var(--accent-color) 0%, var(--primary-color) 100%);
        color: #fff;
        box-shadow: 0 0 15px rgba(82, 183, 136, 0.4), inset 0 0 15px rgba(82, 183, 136, 0.1);
        animation: glow 2s ease-in-out infinite alternate;
        min-width: 250px;
    }
    @keyframes glow {
        from {
            box-shadow: 0 0 10px rgba(82, 183, 136, 0.4), inset 0 0 5px rgba(82, 183, 136, 0.1);
        }
        to {
            box-shadow: 0 0 25px rgba(82, 183, 136, 0.8), inset 0 0 15px rgba(82, 183, 136, 0.4);
        }
    }
    
    /* Progress logs */
    .progress-container {
        margin-top: 2rem;
        display: flex;
        flex-direction: column;
        gap: 1.25rem;
        text-align: left;
    }
    .progress-bar-outer {
        width: 100%;
        height: 10px;
        background: rgba(255, 255, 255, 0.1);
        border-radius: 9999px;
        overflow: hidden;
    }
    .progress-bar-inner {
        height: 100%;
        width: 0%;
        background: linear-gradient(to right, var(--accent-color), var(--profit-gold));
        transition: width 0.4s ease;
    }
    .progress-status-log {
        font-size: 1rem;
        font-weight: 600;
        text-align: center;
        color: var(--text-muted);
        animation: pulse 1.5s ease-in-out infinite;
    }
    @keyframes pulse {
        0%, 100% { opacity: 0.6; }
        50% { opacity: 1; }
    }
    .agent-steps {
        display: flex;
        justify-content: space-around;
        flex-wrap: wrap;
        gap: 0.75rem;
        margin-top: 0.5rem;
    }
    .agent-step {
        font-size: 0.85rem;
        padding: 0.5rem 1rem;
        border-radius: 9999px;
        background: rgba(255, 255, 255, 0.05);
        border: 1px solid var(--border-color);
        color: rgba(255, 255, 255, 0.5);
        transition: all 0.3s ease;
    }
    .agent-step.active {
        background: rgba(82, 183, 136, 0.2);
        border-color: var(--accent-color);
        color: #fff;
        box-shadow: 0 0 15px rgba(82, 183, 136, 0.3);
    }
    .agent-step.completed {
        background: rgba(82, 183, 136, 0.4);
        border-color: var(--accent-color);
        color: #fff;
    }
    
    /* Result grid */
    .results-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
        gap: 2rem;
        margin-bottom: 2.5rem;
    }
    .result-card {
        padding: 1.75rem;
        display: flex;
        flex-direction: column;
        gap: 1.25rem;
    }
    .card-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        border-bottom: 1px solid rgba(82, 183, 136, 0.15);
        padding-bottom: 0.75rem;
    }
    .day-badge {
        background: linear-gradient(135deg, var(--primary-color) 0%, #0c231a 100%);
        color: #fff;
        padding: 0.3rem 0.8rem;
        border-radius: 9999px;
        font-weight: 700;
        font-size: 0.85rem;
        border: 1px solid var(--border-color);
    }
    .profit-badge {
        color: var(--profit-gold);
        font-weight: 800;
        font-size: 1.2rem;
    }
    .card-section {
        display: flex;
        flex-direction: column;
        gap: 0.4rem;
    }
    .section-title {
        font-size: 0.85rem;
        text-transform: uppercase;
        color: var(--accent-color);
        font-weight: 700;
        border-left: 3px solid var(--accent-color);
        padding-left: 0.5rem;
        margin-bottom: 0.25rem;
    }
    .info-item {
        font-size: 0.95rem;
        line-height: 1.4;
    }
    .info-item strong {
        color: #fff;
    }
    .sub-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 0.5rem;
    }
    
    /* Chart Section */
    .chart-section {
        margin-bottom: 2.5rem;
    }
    .bar-chart {
        display: flex;
        justify-content: space-around;
        align-items: flex-end;
        height: 250px;
        padding: 1.5rem 0 0.5rem 0;
        border-left: 2px solid rgba(82, 183, 136, 0.4);
        border-bottom: 2px solid rgba(82, 183, 136, 0.4);
        position: relative;
    }
    .chart-bar-wrapper {
        display: flex;
        flex-direction: column;
        align-items: center;
        width: 15%;
        height: 100%;
        justify-content: flex-end;
    }
    .chart-bar {
        width: 100%;
        background: linear-gradient(to top, var(--primary-color), var(--accent-color));
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        height: 0%;
        transition: height 1.2s cubic-bezier(0.4, 0, 0.2, 1);
        box-shadow: 0 0 10px rgba(82, 183, 136, 0.2);
        position: relative;
    }
    .chart-bar:hover {
        background: linear-gradient(to top, var(--accent-hover), #74c69d);
    }
    .chart-bar-tooltip {
        position: absolute;
        top: -32px;
        left: 50%;
        transform: translateX(-50%);
        background: #08120e;
        color: var(--profit-gold);
        padding: 3px 7px;
        border-radius: 4px;
        font-size: 0.8rem;
        font-weight: 700;
        opacity: 0;
        transition: opacity 0.2s ease;
        white-space: nowrap;
        pointer-events: none;
        border: 1px solid var(--border-color);
    }
    .chart-bar:hover .chart-bar-tooltip {
        opacity: 1;
    }
    .chart-bar-label {
        margin-top: 0.5rem;
        font-size: 0.85rem;
        font-weight: 600;
        color: rgba(255, 255, 255, 0.8);
    }
    
    /* Summary details */
    .summary-details {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
        gap: 1.5rem;
        margin-top: 1.5rem;
    }
    .summary-item {
        font-size: 1.1rem;
        line-height: 1.6;
    }
    .summary-item strong {
        color: #fff;
    }
    
    /* Empty State */
    .empty-state {
        text-align: center;
        padding: 4rem 2rem;
        color: var(--text-muted);
        font-size: 1.1rem;
        grid-column: 1 / -1;
    }
    
    @media (max-width: 768px) {
        .stats-bar {
            grid-template-columns: 1fr;
        }
        .results-grid {
            grid-template-columns: 1fr;
        }
        .btn-run {
            width: 100%;
        }
        .agent-steps {
            flex-direction: column;
            align-items: stretch;
        }
        .agent-step {
            text-align: center;
        }
        .chart-bar-wrapper {
            width: 18%;
        }
    }
</style>

<div class="stats-bar">
    <div class="stat-card glass-card">
        <span class="stat-label">💵 Current Budget</span>
        <span class="stat-val" id="stat-budget">₹50,000</span>
    </div>
    <div class="stat-card glass-card">
        <span class="stat-label">📅 Days Run</span>
        <span class="stat-val" id="stat-days">0 / 5</span>
    </div>
    <div class="stat-card glass-card">
        <span class="stat-label">🌾 Best Crop</span>
        <span class="stat-val" id="stat-best-crop">N/A</span>
    </div>
    <div class="stat-card glass-card">
        <span class="stat-label">💰 Net Profit</span>
        <span class="stat-val" id="stat-profit" style="color: var(--profit-gold);">₹0</span>
    </div>
</div>

<div class="dashboard-controls glass-card" style="display: flex; flex-direction: column; gap: 1.5rem; align-items: center;">
    <div style="text-align: center; max-width: 700px;">
        <h3 style="margin-bottom: 0.5rem; font-size: 1.5rem;">🚜 Farm Simulation Dashboard</h3>
        <p style="color: var(--text-muted); font-size: 0.95rem;">Run a default 5-day AI weather simulation, or upload a custom weather log to analyze crop decisions over any period.</p>
    </div>
    
    <div style="display: flex; gap: 1.5rem; width: 100%; max-width: 600px; flex-wrap: wrap; justify-content: center; align-items: center; border-top: 1px solid rgba(82, 183, 136, 0.15); padding-top: 1.5rem;">
        <div style="flex: 1; min-width: 250px; text-align: left;" class="form-group">
            <label class="form-label" style="font-size: 0.85rem; font-weight: 700;">📁 Optional: Upload Custom Weather Log (CSV)</label>
            <input type="file" id="sim-file-uploader" accept=".csv" style="background: rgba(8, 18, 14, 0.7); border: 1px solid var(--border-color); color: #fff; padding: 0.5rem; border-radius: 6px; width: 100%; font-size: 0.9rem;">
            <p style="font-size: 0.75rem; color: rgba(255,255,255,0.4); margin-top: 0.25rem;">Headers: `day, rain_probability, temperature, risk, recommended_crop`</p>
        </div>
        
        <button class="btn btn-primary btn-run" id="run-btn" onclick="startSimulation()" style="flex-shrink: 0; min-width: 200px; height: 50px;">
            🚀 Run Simulation
        </button>
    </div>
    
    <div class="progress-container" id="progress-container" style="display: none; width: 100%;">
        <div class="progress-bar-outer">
            <div class="progress-bar-inner" id="progress-bar-inner"></div>
        </div>
        <div class="progress-status-log" id="progress-status-log">Spawning agents...</div>
        
        <div class="agent-steps" style="width: 100%;">
            <div class="agent-step" id="step-weather">🌦️ Weather Agent</div>
            <div class="agent-step" id="step-crop">🌱 Crop Agent</div>
            <div class="agent-step" id="step-finance">💰 Finance Agent</div>
            <div class="agent-step" id="step-manager">🚜 Manager Agent</div>
        </div>
    </div>
</div>

<div class="chart-section glass-card" id="chart-section" style="display: none;">
    <h3 id="chart-title-text-simulation" style="margin-bottom: 1.5rem; text-align: center;">📈 Expected Profit Trend (Day 1 - 5)</h3>
    <div class="bar-chart" id="profit-chart">
        <!-- Bars dynamically inserted -->
    </div>
</div>

<div class="results-grid" id="results-grid">
    <div class="empty-state" id="empty-state">
        🌾 No simulation has been run yet. Click 'Run Simulation' above to test the cooperative AI models!
    </div>
</div>

<div class="summary-section glass-card" id="summary-section" style="display: none;">
    <h3 style="border-bottom: 1px solid rgba(82,183,136,0.15); padding-bottom: 0.75rem; margin-bottom: 1.25rem;">📊 Simulation Summary</h3>
    <div class="summary-details">
        <div class="summary-item">Total Spent: <strong id="summary-spent">₹0</strong></div>
        <div class="summary-item">Total Expected Return: <strong id="summary-return">₹0</strong></div>
        <div class="summary-item">Net Profit: <strong id="summary-net" style="color: var(--profit-gold);">₹0</strong></div>
        <div class="summary-item" id="summary-decisions-wrapper" style="grid-column: 1 / -1;">
            Decisions Made: <strong id="summary-decisions" style="color: var(--accent-color);">None</strong>
        </div>
    </div>
</div>

<script>
    document.addEventListener("DOMContentLoaded", loadHistory);

    async function loadHistory() {
        try {
            const response = await fetch('/api/history');
            const data = await response.json();
            if (data.success && data.history && data.history.length > 0) {
                renderResults(data.history);
            }
        } catch (err) {
            console.error("Failed to load historical data:", err);
        }
    }

    async function startSimulation() {
        const btn = document.getElementById('run-btn');
        const progressContainer = document.getElementById('progress-container');
        const progressBar = document.getElementById('progress-bar-inner');
        const statusLog = document.getElementById('progress-status-log');
        
        const stepWeather = document.getElementById('step-weather');
        const stepCrop = document.getElementById('step-crop');
        const stepFinance = document.getElementById('step-finance');
        const stepManager = document.getElementById('step-manager');
        
        const grid = document.getElementById('results-grid');
        const chartSection = document.getElementById('chart-section');
        const summarySection = document.getElementById('summary-section');
        const emptyState = document.getElementById('empty-state');
        
        btn.disabled = true;
        progressContainer.style.display = 'flex';
        chartSection.style.display = 'none';
        summarySection.style.display = 'none';
        if (emptyState) emptyState.style.display = 'none';
        grid.innerHTML = '';
        
        let progress = 0;
        progressBar.style.width = '0%';
        
        const setStep = (activeStep, completedSteps = []) => {
            [stepWeather, stepCrop, stepFinance, stepManager].forEach(s => {
                s.className = 'agent-step';
            });
            completedSteps.forEach(s => s.classList.add('completed'));
            if (activeStep) activeStep.classList.add('active');
        };
        
        statusLog.innerText = "Initializing multi-agent pipeline...";
        setStep(null);
        
        const fileInput = document.getElementById('sim-file-uploader');
        const file = fileInput.files[0];
        const formData = new FormData();
        if (file) {
            formData.append('file', file);
        }
        
        const simulationPromise = fetch('/run-simulation', {
            method: 'POST',
            body: formData
        });
        
        const animationStages = [
            { t: 300,  p: 10,  log: "🌦️ WeatherAgent simulating conditions...", act: stepWeather, cmp: [] },
            { t: 800,  p: 20,  log: "🌱 CropStrategyAgent evaluating crop returns...", act: stepCrop, cmp: [stepWeather] },
            { t: 1400, p: 35,  log: "💰 FinanceAgent checking funds...", act: stepFinance, cmp: [stepWeather, stepCrop] },
            { t: 2000, p: 50,  log: "🚜 FarmManagerAgent planning purchases...", act: stepManager, cmp: [stepWeather, stepCrop, stepFinance] },
            { t: 2600, p: 65,  log: "🌦️ WeatherAgent predicting hazards...", act: stepWeather, cmp: [stepWeather, stepCrop, stepFinance, stepManager] },
            { t: 3300, p: 75,  log: "🌱 CropStrategyAgent recommending crop strategy...", act: stepCrop, cmp: [stepWeather, stepCrop, stepFinance] },
            { t: 4000, p: 85,  log: "🚜 FarmManagerAgent resolving final commands...", act: stepManager, cmp: [stepWeather, stepCrop, stepFinance] },
            { t: 4700, p: 95,  log: "Saving reports to SQLite farm log...", act: null, cmp: [stepWeather, stepCrop, stepFinance, stepManager] }
        ];
        
        animationStages.forEach(stage => {
            setTimeout(() => {
                if (progress < 100) {
                    progressBar.style.width = stage.p + '%';
                    statusLog.innerText = stage.log;
                    setStep(stage.act, stage.cmp);
                }
            }, stage.t);
        });
        
        try {
            const res = await simulationPromise;
            const data = await res.json();
            
            progress = 100;
            progressBar.style.width = '100%';
            statusLog.innerText = "Simulation runs finished!";
            setStep(null, [stepWeather, stepCrop, stepFinance, stepManager]);
            
            setTimeout(() => {
                progressContainer.style.display = 'none';
                btn.disabled = false;
                if (data.success) {
                    renderResults(data.results);
                } else {
                    alert('Simulation Error: ' + data.error);
                }
            }, 800);
            
        } catch (err) {
            progress = 100;
            progressContainer.style.display = 'none';
            btn.disabled = false;
            alert('Network Error: ' + err.message);
        }
    }

    function renderResults(results) {
        const grid = document.getElementById('results-grid');
        grid.innerHTML = '';
        
        let totalSpent = 0;
        let totalExpectedReturn = 0;
        let decisions = [];
        let cropCounts = {};
        
        // Clear chart
        const chart = document.getElementById('profit-chart');
        chart.innerHTML = '';
        
        const maxProfit = Math.max(...results.map(r => r.manager ? r.manager.expected_return : 0), 10000);
        
        results.forEach((dayData, idx) => {
            const dayNum = dayData.day;
            
            if (dayData.error) {
                const card = document.createElement('div');
                card.className = 'result-card glass-card';
                card.style.borderColor = '#ef4444';
                card.innerHTML = `
                    <div class="card-header">
                        <span class="day-badge" style="background: #ef4444;">📅 Day ${dayNum}</span>
                        <span class="profit-badge" style="color: #ef4444;">Error</span>
                    </div>
                    <div class="info-item" style="color: #fca5a5;">
                        Failed day run: ${dayData.error}
                    </div>
                `;
                grid.appendChild(card);
                return;
            }
            
            const w = dayData.weather;
            const c = dayData.crop;
            const f = dayData.finance;
            const m = dayData.manager;
            
            // Accumulate metrics
            totalSpent += m.estimated_cost;
            totalExpectedReturn += m.expected_return;
            decisions.push(m.action.replace('buy_', '').replace('_seed', ''));
            
            // Count crop choices for best crop metric
            const currentCrop = c.best_crop || 'none';
            cropCounts[currentCrop] = (cropCounts[currentCrop] || 0) + 1;
            
            // Render card
            const card = document.createElement('div');
            card.className = 'result-card glass-card';
            card.style.opacity = 0;
            card.style.transform = 'translateY(15px)';
            
            const riskEmoji = w.risk === 'high' ? '🔴' : (w.risk === 'medium' ? '🟡' : '🟢');
            
            card.innerHTML = `
                <div class="card-header">
                    <span class="day-badge">📅 Day ${dayNum}</span>
                    <span class="profit-badge">₹${m.expected_return.toLocaleString()}</span>
                </div>
                
                <div class="card-section">
                    <div class="section-title">🌤️ Weather Report</div>
                    <div class="sub-grid">
                        <div class="info-item">🌡️ Temp: <strong>${w.temperature}°C</strong></div>
                        <div class="info-item">🌧️ Rain: <strong>${w.rain_probability}%</strong></div>
                        <div class="info-item" style="grid-column: span 2;">⚠️ Risk: <strong>${riskEmoji} ${w.risk.toUpperCase()}</strong></div>
                    </div>
                </div>
                
                <div class="card-section">
                    <div class="section-title">🌱 Crop Analytics</div>
                    <div class="info-item">🌾 Best Choice: <strong>${c.best_crop.toUpperCase()}</strong> (Conf: ${c.confidence})</div>
                    <div class="info-item" style="color: var(--text-muted); font-size: 0.85rem; font-style: italic;">
                        "${c.reasoning}"
                    </div>
                </div>
                
                <div class="card-section">
                    <div class="section-title">💰 Finance Status</div>
                    <div class="sub-grid">
                        <div class="info-item">💵 Available: <strong>₹${f.available_money.toLocaleString()}</strong></div>
                        <div class="info-item">🌱 Seed Budget: <strong>₹${f.max_seed_budget.toLocaleString()}</strong></div>
                    </div>
                </div>
                
                <div class="card-section" style="border-top: 1px solid rgba(82,183,136,0.15); padding-top: 0.75rem;">
                    <div class="section-title">🚜 Manager Decision</div>
                    <div class="info-item">🎬 Action: <strong style="color: var(--accent-color);">${m.action.replace(/_/g, ' ').toUpperCase()}</strong></div>
                    <div class="info-item">📦 Quantity: <strong>${m.quantity} units</strong> (Cost: ₹${m.estimated_cost.toLocaleString()})</div>
                    <div class="info-item" style="color: var(--text-muted); font-size: 0.85rem; font-style: italic;">
                        "${m.reasoning}"
                    </div>
                </div>
            `;
            grid.appendChild(card);
            
            // Add CSS Bar Chart item
            const pct = (m.expected_return / maxProfit) * 100;
            const barWrapper = document.createElement('div');
            barWrapper.className = 'chart-bar-wrapper';
            const barWidth = Math.max(100 / results.length - 2, 2);
            barWrapper.style.width = barWidth + '%';
            barWrapper.innerHTML = `
                <div class="chart-bar" style="height: ${Math.max(pct, 5)}%">
                    <div class="chart-bar-tooltip">₹${m.expected_return.toLocaleString()}</div>
                </div>
                <div class="chart-bar-label">Day ${dayNum}</div>
            `;
            chart.appendChild(barWrapper);
            
            setTimeout(() => {
                card.style.transition = 'all 0.5s cubic-bezier(0.4, 0, 0.2, 1)';
                card.style.opacity = 1;
                card.style.transform = 'translateY(0)';
            }, idx * 120);
        });
        
        // Show chart section
        document.getElementById('chart-section').style.display = 'block';
        document.getElementById('chart-title-text-simulation').innerText = '📈 Expected Profit Trend (Day 1 - ' + results.length + ')';
        
        // Render Summary
        const netProfit = totalExpectedReturn - totalSpent;
        document.getElementById('summary-spent').innerText = '₹' + totalSpent.toLocaleString();
        document.getElementById('summary-return').innerText = '₹' + totalExpectedReturn.toLocaleString();
        
        const netEl = document.getElementById('summary-net');
        netEl.innerText = '₹' + netProfit.toLocaleString();
        netEl.style.color = netProfit >= 0 ? 'var(--profit-gold)' : '#ef4444';
        
        document.getElementById('summary-decisions').innerText = decisions.join(', ').toUpperCase();
        document.getElementById('summary-section').style.display = 'block';
        
        // Update Stats Bar
        document.getElementById('stat-budget').innerText = '₹' + (50000 - totalSpent).toLocaleString();
        document.getElementById('stat-days').innerText = results.length + ' Days';
        
        let bestCrop = 'N/A';
        let maxCount = 0;
        for (let crop in cropCounts) {
            if (cropCounts[crop] > maxCount) {
                maxCount = cropCounts[crop];
                bestCrop = crop;
            }
        }
        document.getElementById('stat-best-crop').innerText = bestCrop.toUpperCase();
        
        const statProfitEl = document.getElementById('stat-profit');
        statProfitEl.innerText = '₹' + netProfit.toLocaleString();
        statProfitEl.style.color = netProfit >= 0 ? 'var(--profit-gold)' : '#ef4444';
    }
</script>
"""

ANALYZER_HTML = """
<style>
    .analyzer-layout {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 2.5rem;
        align-items: start;
    }
    
    .upload-section {
        display: flex;
        flex-direction: column;
        gap: 1.5rem;
    }
    
    .upload-zone {
        border: 2px dashed rgba(82, 183, 136, 0.4);
        border-radius: 12px;
        padding: 3rem 1.5rem;
        text-align: center;
        background: rgba(27, 67, 50, 0.2);
        cursor: pointer;
        transition: all 0.3s ease;
        position: relative;
    }
    .upload-zone:hover, .upload-zone.dragover {
        border-color: var(--accent-color);
        background: rgba(82, 183, 136, 0.1);
        box-shadow: 0 0 20px rgba(82, 183, 136, 0.15);
    }
    .upload-icon {
        font-size: 3.5rem;
        margin-bottom: 1rem;
        display: block;
    }
    .file-input {
        position: absolute;
        width: 100%;
        height: 100%;
        top: 0;
        left: 0;
        opacity: 0;
        cursor: pointer;
        z-index: 5;
    }
    
    .form-group {
        display: flex;
        flex-direction: column;
        gap: 0.5rem;
    }
    
    .form-label {
        font-weight: 600;
        color: var(--text-muted);
        font-size: 0.95rem;
    }
    
    .form-select, .form-textarea {
        background: rgba(8, 18, 14, 0.7);
        border: 1px solid var(--border-color);
        color: #fff;
        border-radius: 8px;
        padding: 0.75rem;
        font-family: inherit;
        font-size: 1rem;
        outline: none;
        transition: border-color 0.3s ease;
    }
    
    .form-select:focus, .form-textarea:focus {
        border-color: var(--accent-color);
    }
    
    .form-textarea {
        resize: vertical;
        min-height: 100px;
    }
    
    /* Result Section */
    .report-card {
        padding: 2.5rem;
        display: flex;
        flex-direction: column;
        gap: 1.5rem;
        position: sticky;
        top: 90px;
    }
    
    .report-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        border-bottom: 1px solid rgba(82, 183, 136, 0.2);
        padding-bottom: 1rem;
    }
    
    .report-badge {
        padding: 0.4rem 1rem;
        border-radius: 9999px;
        font-weight: 700;
        font-size: 0.85rem;
        text-transform: uppercase;
        border: 1px solid transparent;
    }
    .badge-green {
        background: rgba(82, 183, 136, 0.2);
        color: #52B788;
        border-color: #52B788;
    }
    .badge-yellow {
        background: rgba(251, 188, 5, 0.15);
        color: #FBBC05;
        border-color: #FBBC05;
    }
    .badge-red {
        background: rgba(234, 67, 53, 0.15);
        color: #EA4335;
        border-color: #EA4335;
    }
    
    .report-body {
        font-size: 1rem;
        line-height: 1.6;
        color: rgba(255, 255, 255, 0.95);
    }
    
    .report-body h2 {
        font-size: 1.3rem;
        color: var(--accent-color);
        margin: 1.5rem 0 0.75rem 0;
        border-bottom: 1px solid rgba(82, 183, 136, 0.1);
        padding-bottom: 0.25rem;
    }
    .report-body h2:first-of-type {
        margin-top: 0;
    }
    
    .report-body p {
        margin-bottom: 1rem;
    }
    
    .report-body ul {
        margin-left: 1.5rem;
        margin-bottom: 1rem;
    }
    
    .report-body li {
        margin-bottom: 0.5rem;
    }
    
    .report-body table {
        width: 100%;
        border-collapse: collapse;
        margin: 1rem 0;
    }
    .report-body th, .report-body td {
        border: 1px solid var(--border-color);
        padding: 0.6rem;
        text-align: left;
    }
    .report-body th {
        background: rgba(82, 183, 136, 0.15);
    }
    
    /* Interactive checklist */
    .checklist-title {
        font-size: 1.1rem;
        font-weight: 700;
        color: var(--profit-gold);
        margin-bottom: 0.75rem;
    }
    .checklist-container {
        display: flex;
        flex-direction: column;
        gap: 0.5rem;
    }
    .checklist-item {
        display: flex;
        align-items: flex-start;
        gap: 0.75rem;
        padding: 0.6rem 0.8rem;
        border-radius: 6px;
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.05);
        cursor: pointer;
        transition: all 0.2s ease;
    }
    .checklist-item:hover {
        background: rgba(82, 183, 136, 0.08);
    }
    .checklist-item input[type="checkbox"] {
        margin-top: 0.25rem;
        accent-color: var(--accent-color);
        cursor: pointer;
        width: 18px;
        height: 18px;
    }
    .checklist-item.checked {
        color: rgba(255, 255, 255, 0.4);
        text-decoration: line-through;
        background: rgba(255, 255, 255, 0.01);
    }
    
    /* Progress state */
    .analyzer-progress {
        display: flex;
        flex-direction: column;
        gap: 1rem;
        align-items: center;
        text-align: center;
        padding: 3rem 1.5rem;
    }
    
    /* History List */
    .history-section {
        margin-top: 4rem;
    }
    .history-title {
        font-size: 1.8rem;
        margin-bottom: 1.5rem;
        text-align: center;
        border-bottom: 1px solid rgba(82, 183, 136, 0.15);
        padding-bottom: 0.75rem;
    }
    .history-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
        gap: 1.5rem;
    }
    .history-card {
        padding: 1.25rem;
        cursor: pointer;
        transition: all 0.3s ease;
        display: flex;
        flex-direction: column;
        gap: 0.75rem;
    }
    .history-card:hover {
        transform: translateY(-3px);
        border-color: var(--accent-color);
        box-shadow: 0 6px 20px rgba(82, 183, 136, 0.15);
    }
    .history-card-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 0.5rem;
    }
    .history-card-name {
        font-weight: 700;
        font-size: 1.05rem;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        max-width: 160px;
    }
    .history-card-date {
        font-size: 0.8rem;
        color: rgba(255, 255, 255, 0.4);
    }
    .history-card-btn-delete {
        background: transparent;
        border: none;
        color: #ef4444;
        cursor: pointer;
        padding: 0.3rem;
        border-radius: 4px;
        transition: all 0.2s ease;
        display: flex;
        align-items: center;
        justify-content: center;
    }
    .history-card-btn-delete:hover {
        background: rgba(239, 68, 68, 0.15);
        transform: scale(1.1);
    }
    
    /* Print report layout */
    @media print {
        body {
            background: #fff !important;
            color: #000 !important;
            padding: 0 !important;
        }
        .navbar, footer, .upload-section, .history-section, .btn-print, .history-card-btn-delete, #empty-state-report, #loading-state-report {
            display: none !important;
        }
        .container {
            max-width: 100% !important;
            padding: 0 !important;
        }
        .analyzer-layout {
            grid-template-columns: 1fr !important;
        }
        .report-card {
            border: none !important;
            box-shadow: none !important;
            background: transparent !important;
            position: relative !important;
            top: 0 !important;
            padding: 0 !important;
        }
        .report-badge {
            border: 1px solid #000 !important;
            color: #000 !important;
            background: #fff !important;
        }
        .report-body h2 {
            border-bottom: 2px solid #000 !important;
            color: #000 !important;
        }
        .report-body th, .report-body td {
            border-color: #000 !important;
            color: #000 !important;
        }
        .checklist-item {
            background: transparent !important;
            border: none !important;
            color: #000 !important;
            padding: 0.2rem 0 !important;
        }
        .checklist-item.checked {
            text-decoration: line-through !important;
            color: #888 !important;
        }
    }
    
    @media (max-width: 992px) {
        .analyzer-layout {
            grid-template-columns: 1fr;
        }
        .report-card {
            position: relative;
            top: 0;
        }
    }
</style>

<div class="analyzer-layout">
    <div class="upload-section glass-card">
        <h2 style="border-bottom: 1px solid rgba(82, 183, 136, 0.15); padding-bottom: 0.75rem; margin-bottom: 1.25rem;">📝 Request Diagnostics</h2>
        
        <form id="analyzer-form" onsubmit="submitAnalysis(event)">
            <div class="form-group" style="margin-bottom: 1.25rem;">
                <label class="form-label">📂 Upload File (Data or Image)</label>
                <div class="upload-zone" id="drop-zone">
                    <span class="upload-icon" id="upload-status-icon">📤</span>
                    <p style="font-weight: 600;" id="upload-status-text">Drag & drop your file here, or click to browse</p>
                    <p style="font-size: 0.8rem; color: rgba(255,255,255,0.4); margin-top: 0.5rem;">Supports CSV, TXT, JSON data or PNG, JPG, WEBP images</p>
                    <input type="file" class="file-input" id="file-uploader" name="file" onchange="fileSelected(this)" required>
                </div>
            </div>
            
            <div class="form-group" style="margin-bottom: 1.25rem;">
                <label class="form-label" for="analysis-type">🔬 Type of Analysis</label>
                <select class="form-select" id="analysis-type" name="analysis_type">
                    <option value="Soil Health & Nutrient Diagnosis">🌾 Soil Health & Nutrient Diagnosis</option>
                    <option value="Pest & Disease Detection">🐛 Pest & Disease Detection</option>
                    <option value="Crop Suitability & Yield Optimization">📈 Crop Suitability & Yield Optimization</option>
                    <option value="General Diagnostics & Recommendations">🔍 General Diagnostics & Recommendations</option>
                </select>
            </div>
            
            <div class="form-group" style="margin-bottom: 1.5rem;">
                <label class="form-label" for="notes">✍️ Optional Notes / Symptoms Observed</label>
                <textarea class="form-textarea" id="notes" name="notes" placeholder="E.g. Yellow leaves on tomatoes, soil smells sour, region location, details of watering..."></textarea>
            </div>
            
            <button type="submit" class="btn btn-primary" style="width: 100%; font-size: 1.1rem; padding: 0.9rem;" id="submit-btn">
                🔬 Analyze with Agricultural AI
            </button>
        </form>
    </div>
    
    <div class="report-card glass-card" id="analysis-report-card">
        <!-- Empty State -->
        <div class="empty-state" id="empty-state-report" style="padding: 4rem 1.5rem; text-align: center;">
            <span style="font-size: 3rem; display: block; margin-bottom: 1rem;">🔬</span>
            <p>Upload a file and request analysis on the left to generate agricultural recommendations.</p>
        </div>
        
        <!-- Loading State -->
        <div class="analyzer-progress" id="loading-state-report" style="display: none;">
            <div class="progress-bar-outer" style="width: 80%;">
                <div class="progress-bar-inner" id="analyzer-progress-bar" style="width: 0%;"></div>
            </div>
            <div class="progress-status-log" id="analyzer-status-text">Uploading file...</div>
            <p style="font-size: 0.85rem; color: rgba(255,255,255,0.4);">This takes about 10-15 seconds for deep analysis</p>
        </div>
        
        <!-- Report Content -->
        <div id="report-content" style="display: none;">
            <div class="report-header">
                <div>
                    <h3 style="font-size: 1.5rem;" id="report-title-text">Agricultural Diagnostics</h3>
                    <p style="font-size: 0.85rem; color: rgba(255,255,255,0.4);" id="report-file-info">File: test.csv</p>
                </div>
                <span class="report-badge badge-yellow" id="report-badge-status">Warning</span>
            </div>
            
            <div class="report-body" id="report-body-text">
                <!-- Main markdown report inserted here -->
            </div>
            
            <div id="report-checklist-wrapper" style="border-top: 1px solid rgba(82,183,136,0.15); padding-top: 1.5rem; margin-top: 1rem;">
                <h4 class="checklist-title">📋 Action Checklist for Farmers</h4>
                <div class="checklist-container" id="report-checklist">
                    <!-- Action checkboxes dynamically inserted -->
                </div>
            </div>
            
            <div style="display: flex; gap: 1rem; margin-top: 2rem;" class="btn-print">
                <button onclick="window.print()" class="btn" style="flex: 1; background: rgba(82, 183, 136, 0.15); color: var(--accent-color); border: 1px solid rgba(82,183,136,0.3); font-size: 0.95rem;">
                    🖨️ Print Report Sheet
                </button>
            </div>
        </div>
    </div>
</div>

<div class="history-section">
    <h3 class="history-title">📚 Previous Diagnostics & Analyses Logs</h3>
    <div class="history-grid" id="history-grid">
        <!-- History items dynamically inserted -->
        <div class="empty-state" style="grid-column: 1 / -1; text-align: center;">
            No historical reports found.
        </div>
    </div>
</div>

<script>
    document.addEventListener("DOMContentLoaded", loadAnalysisHistory);
    
    // Drag & Drop event bindings
    const dropZone = document.getElementById('drop-zone');
    ['dragenter', 'dragover'].forEach(eventName => {
        dropZone.addEventListener(eventName, e => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        }, false);
    });
    
    ['dragleave', 'drop'].forEach(eventName => {
        dropZone.addEventListener(eventName, e => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
        }, false);
    });
    
    dropZone.addEventListener('drop', e => {
        const dt = e.dataTransfer;
        const files = dt.files;
        if (files && files.length > 0) {
            const input = document.getElementById('file-uploader');
            input.files = files;
            fileSelected(input);
        }
    }, false);

    function fileSelected(input) {
        const file = input.files[0];
        const textEl = document.getElementById('upload-status-text');
        const iconEl = document.getElementById('upload-status-icon');
        
        if (file) {
            textEl.innerText = file.name + " (" + formatBytes(file.size) + ")";
            iconEl.innerText = "📄";
            if (file.type.startsWith('image/')) {
                iconEl.innerText = "🖼️";
            }
        } else {
            textEl.innerText = "Drag & drop your file here, or click to browse";
            iconEl.innerText = "📤";
        }
    }
    
    function formatBytes(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }
    
    async function loadAnalysisHistory() {
        try {
            const response = await fetch('/api/analysis/history');
            const data = await response.json();
            if (data.success && data.history) {
                renderHistoryGrid(data.history);
            }
        } catch (err) {
            console.error("Failed to load analysis history logs:", err);
        }
    }
    
    function renderHistoryGrid(history) {
        const grid = document.getElementById('history-grid');
        grid.innerHTML = '';
        
        if (history.length === 0) {
            grid.innerHTML = `
                <div class="empty-state" style="grid-column: 1 / -1; text-align: center; color: var(--text-muted); padding: 2rem 0;">
                    📂 No past analyses found. Perform one above to save it in memory.
                </div>
            `;
            return;
        }
        
        history.forEach(item => {
            const card = document.createElement('div');
            card.className = 'history-card glass-card';
            card.onclick = () => showReport(item);
            
            const date = new Date(item.timestamp).toLocaleDateString(undefined, {
                month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
            });
            
            // Icon according to type
            const icon = item.file_type.startsWith('image/') ? '🖼️' : '📄';
            
            card.innerHTML = `
                <div class="history-card-header">
                    <span class="history-card-name" title="${item.filename}">${icon} ${item.filename}</span>
                    <button class="history-card-btn-delete" onclick="deleteHistory(event, ${item.id})" title="Delete report">
                        🗑️
                    </button>
                </div>
                <div style="font-size: 0.9rem; color: var(--accent-color); font-weight: 600;">
                    ${item.analysis_type}
                </div>
                <div class="history-card-date">${date}</div>
            `;
            grid.appendChild(card);
        });
    }
    
    async function deleteHistory(e, id) {
        e.stopPropagation(); // Avoid triggering card selection click
        if (!confirm("Are you sure you want to delete this analysis report?")) return;
        
        try {
            const res = await fetch(`/api/analysis/${id}/delete`, { method: 'POST' });
            const data = await res.json();
            if (data.success) {
                // Clear active report display if it was deleted
                const reportContent = document.getElementById('report-content');
                const fileInfo = document.getElementById('report-file-info');
                if (reportContent.style.display !== 'none' && fileInfo.getAttribute('data-id') == id) {
                    reportContent.style.display = 'none';
                    document.getElementById('empty-state-report').style.display = 'block';
                }
                loadAnalysisHistory();
            } else {
                alert("Error deleting record: " + data.error);
            }
        } catch (err) {
            alert("Network error: " + err.message);
        }
    }
    
    function showReport(item) {
        document.getElementById('empty-state-report').style.display = 'none';
        document.getElementById('loading-state-report').style.display = 'none';
        
        const reportContent = document.getElementById('report-content');
        reportContent.style.display = 'block';
        
        const fileInfo = document.getElementById('report-file-info');
        fileInfo.innerText = "File: " + item.filename + " | Analysis: " + item.analysis_type;
        fileInfo.setAttribute('data-id', item.id);
        
        // Parse result JSON
        let result = {};
        try {
            result = JSON.parse(item.analysis_result);
        } catch (e) {
            result = {
                status_badge: "Analysis Logged",
                status_color: "yellow",
                summary: "Error parsing report content structure.",
                diagnostic_details: item.analysis_result,
                action_items: []
            };
        }
        
        document.getElementById('report-title-text').innerText = item.analysis_type;
        
        // Update badge
        const badge = document.getElementById('report-badge-status');
        badge.innerText = result.status_badge || "Analysis";
        badge.className = "report-badge badge-" + (result.status_color || "yellow");
        
        // Body text formatting (Simple markdown headings, paragraphs, lists & tables)
        const htmlBody = formatMarkdown(result.diagnostic_details);
        document.getElementById('report-body-text').innerHTML = htmlBody;
        
        // Checklist
        const checklist = document.getElementById('report-checklist');
        const checklistWrapper = document.getElementById('report-checklist-wrapper');
        checklist.innerHTML = '';
        
        if (result.action_items && result.action_items.length > 0) {
            checklistWrapper.style.display = 'block';
            result.action_items.forEach((item, index) => {
                const row = document.createElement('div');
                row.className = 'checklist-item';
                row.innerHTML = `
                    <input type="checkbox" id="check-${index}" onchange="toggleCheckItem(this)">
                    <label for="check-${index}" style="cursor: pointer; flex-grow: 1;">${item}</label>
                `;
                checklist.appendChild(row);
            });
        } else {
            checklistWrapper.style.display = 'none';
        }
        
        // Scroll report card into view on mobile
        if (window.innerWidth <= 992) {
            document.getElementById('analysis-report-card').scrollIntoView({ behavior: 'smooth' });
        }
    }
    
    function toggleCheckItem(checkbox) {
        const parent = checkbox.closest('.checklist-item');
        if (checkbox.checked) {
            parent.classList.add('checked');
        } else {
            parent.classList.remove('checked');
        }
    }
    
    // Very simple Markdown parser for beautiful client-side formatting
    function formatMarkdown(text) {
        if (!text) return '';
        
        let html = text;
        
        // Escape HTML tags to protect integrity
        html = html.replace(/</g, '&lt;').replace(/>/g, '&gt;');
        
        // Re-allow code blocks
        html = html.replace(/&lt;pre&gt;/g, '<pre>').replace(/&lt;\\/pre&gt;/g, '</pre>');
        
        // 1. Headers (##, ###)
        html = html.replace(/^### (.*?)$/gm, '<h3>$1</h3>');
        html = html.replace(/^## (.*?)$/gm, '<h2>$1</h2>');
        html = html.replace(/^# (.*?)$/gm, '<h1>$1</h1>');
        
        // 2. Bold (**text**)
        html = html.replace(/\\*\\*(.*?)\\*\\*/g, '<strong>$1</strong>');
        
        // 3. Lists (un-ordered)
        // Match lists spanning multiple lines
        html = html.replace(/^\\s*[\\-\\*]\\s+(.*?)$/gm, '<li>$1</li>');
        // Wrap adjacent li elements with ul
        html = html.replace(/(<li>.*?<\\/li>)+/gs, '<ul>$&</ul>');
        
        // 4. Paragraphs (split by double line breaks)
        // Skip block elements (h1, h2, h3, ul, li, table) when wrapping paragraphs
        let lines = html.split(/\n\n+/);
        html = lines.map(line => {
            let trimmed = line.trim();
            if (trimmed.startsWith('<h') || trimmed.startsWith('<ul') || trimmed.startsWith('<li') || trimmed.startsWith('<table') || trimmed.startsWith('<pre')) {
                return trimmed;
            }
            return '<p>' + trimmed.replace(/\n/g, '<br>') + '</p>';
        }).join('\\n');
        
        // 5. Tables
        // Parse simple markdown tables if present
        let tableRegex = /\\|(.+)\\|[\\r\\n]+\\|[\\s\\-\\|]+[\\r\\n]+((?:\\|.+|[\\r\\n]+)*)/g;
        html = html.replace(tableRegex, function(match, header, rows) {
            let headCols = header.split('|').map(c => c.trim()).filter(c => c);
            let th = '<tr>' + headCols.map(c => '<th>' + c + '</th>').join('') + '</tr>';
            
            let rowLines = rows.split('\\n').filter(r => r.trim());
            let trs = rowLines.map(r => {
                let cols = r.split('|').map(c => c.trim()).filter(c => c);
                if (cols.length === 0) return '';
                return '<tr>' + cols.map(c => '<td>' + c + '</td>').join('') + '</tr>';
            }).join('');
            
            return '<table><thead>' + th + '</thead><tbody>' + trs + '</tbody></table>';
        });
        
        return html;
    }
    
    async function submitAnalysis(event) {
        event.preventDefault();
        
        const form = document.getElementById('analyzer-form');
        const fileUploader = document.getElementById('file-uploader');
        const submitBtn = document.getElementById('submit-btn');
        
        if (!fileUploader.files || fileUploader.files.length === 0) {
            alert("Please select or drop a file first.");
            return;
        }
        
        const file = fileUploader.files[0];
        
        // States
        document.getElementById('empty-state-report').style.display = 'none';
        document.getElementById('report-content').style.display = 'none';
        
        const loadingState = document.getElementById('loading-state-report');
        loadingState.style.display = 'flex';
        
        const progressBar = document.getElementById('analyzer-progress-bar');
        const statusText = document.getElementById('analyzer-status-text');
        
        progressBar.style.width = '0%';
        submitBtn.disabled = true;
        
        // Fake status steps
        const steps = [
            { w: '20%', t: "Uploading " + file.name + "..." },
            { w: '40%', t: "Reading file byte signatures..." },
            { w: '65%', t: "Sending payloads to Agricultural AI Agent..." },
            { w: '85%', t: "Formulating pesticide & soil prescriptions..." }
        ];
        
        let stepIdx = 0;
        const interval = setInterval(() => {
            if (stepIdx < steps.length) {
                progressBar.style.width = steps[stepIdx].w;
                statusText.innerText = steps[stepIdx].t;
                stepIdx++;
            }
        }, 1500);
        
        // Prepare payload
        const formData = new FormData(form);
        
        try {
            const res = await fetch('/api/analyze', {
                method: 'POST',
                body: formData
            });
            const data = await res.json();
            
            clearInterval(interval);
            progressBar.style.width = '100%';
            statusText.innerText = "Analysis compiled successfully!";
            
            setTimeout(() => {
                loadingState.style.display = 'none';
                submitBtn.disabled = false;
                
                if (data.success && data.analysis) {
                    showReport(data.analysis);
                    loadAnalysisHistory();
                    
                    // Reset upload zone status
                    document.getElementById('upload-status-text').innerText = "Drag & drop your file here, or click to browse";
                    document.getElementById('upload-status-icon').innerText = "📤";
                    form.reset();
                } else {
                    alert("Analysis failed: " + data.error);
                    document.getElementById('empty-state-report').style.display = 'block';
                }
            }, 800);
            
        } catch (err) {
            clearInterval(interval);
            loadingState.style.display = 'none';
            submitBtn.disabled = false;
            alert("Network Error: " + err.message);
            document.getElementById('empty-state-report').style.display = 'block';
        }
    }
</script>
"""

ABOUT_HTML = """
<style>
    .about-container {
        max-width: 800px;
        margin: 0 auto;
        display: flex;
        flex-direction: column;
        gap: 3rem;
    }
    .about-header {
        text-align: center;
    }
    .about-header h2 {
        font-size: 2.2rem;
        margin-bottom: 1rem;
    }
    .about-desc {
        font-size: 1.1rem;
        line-height: 1.7;
        color: var(--text-muted);
    }
    
    /* Developer Profile Card */
    .profile-card {
        padding: 2.5rem;
        text-align: center;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 1.25rem;
    }
    .profile-avatar {
        font-size: 4rem;
        background: rgba(82, 183, 136, 0.1);
        width: 100px;
        height: 100px;
        display: flex;
        align-items: center;
        justify-content: center;
        border-radius: 50%;
        border: 2px solid var(--accent-color);
        box-shadow: 0 0 20px rgba(82, 183, 136, 0.2);
    }
    .profile-name {
        font-size: 1.8rem;
        font-weight: 700;
        margin-bottom: 0.25rem;
    }
    .profile-title {
        font-size: 1.1rem;
        color: var(--accent-color);
        font-weight: 600;
    }
    .profile-inst {
        font-size: 1rem;
        color: var(--text-muted);
    }
    
    /* Badge styling */
    .badge-capstone {
        background: linear-gradient(135deg, #4285F4 0%, #EA4335 30%, #FBBC05 60%, #34A853 100%);
        padding: 2px;
        border-radius: 9999px;
        display: inline-block;
        box-shadow: 0 4px 15px rgba(66, 133, 244, 0.3);
        margin: 0.5rem 0;
    }
    .badge-inner {
        background: #08120e;
        color: #fff;
        padding: 0.6rem 1.8rem;
        border-radius: 9999px;
        font-weight: 700;
        font-size: 1rem;
        font-family: 'Poppins', sans-serif;
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }
    
    /* Tech Stack */
    .tech-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
        gap: 1.5rem;
    }
    .tech-card {
        padding: 1.5rem;
        text-align: center;
        display: flex;
        flex-direction: column;
        gap: 0.5rem;
    }
    .tech-icon {
        font-size: 2rem;
    }
    .tech-title {
        font-size: 1.1rem;
        font-weight: 700;
    }
    
    /* GitHub button */
    .btn-github {
        background: #24292e;
        color: #fff;
        border: 1px solid rgba(255, 255, 255, 0.1);
        margin-top: 1rem;
        width: auto !important;
    }
    .btn-github:hover {
        background: #2f363d;
        transform: translateY(-2px);
    }
</style>

<div class="about-container">
    <div class="about-header">
        <h2>About the Project</h2>
        <p class="about-desc">
            Agi-AI-Agent is an intelligent cooperative multi-agent agricultural manager system designed to simulate, optimize, and log daily crop strategies under varying weather risks and financial constraints. Using advanced Large Language Models, the agents work in sequence to reach optimal solutions.
        </p>
    </div>
    
    <div class="profile-card glass-card">
        <div class="profile-avatar">👨‍💻</div>
        <div>
            <h3 class="profile-name">Divyanshi Dixit</h3>
            <div class="profile-title">B.Tech Bioinformatics</div>
            <div class="profile-inst">Jaypee University of Information Technology, 2026</div>
        </div>
        
        <div class="badge-capstone">
            <div class="badge-inner">
                <span>🏆</span> Google x Kaggle Capstone 2026
            </div>
        </div>
        
        <a href="https://github.com/Div1119/Agi-AI-Agent" target="_blank" class="btn btn-github">
            <svg height="24" viewBox="0 0 16 16" width="24" fill="#fff" style="margin-right: 0.5rem;">
                <path fill-rule="evenodd" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"></path>
            </svg>
            GitHub Repository &rarr;
        </a>
    </div>
    
    <div>
        <h3 style="text-align: center; margin-bottom: 2rem;">🛠️ Technology Stack</h3>
        <div class="tech-grid">
            <div class="tech-card glass-card">
                <span class="tech-icon">🐍</span>
                <span class="tech-title">Python / Flask</span>
            </div>
            <div class="tech-card glass-card">
                <span class="tech-icon">🧠</span>
                <span class="tech-title">Gemini 2.0 API</span>
            </div>
            <div class="tech-card glass-card">
                <span class="tech-icon">💾</span>
                <span class="tech-title">SQLite Database</span>
            </div>
            <div class="tech-card glass-card">
                <span class="tech-icon">🎨</span>
                <span class="tech-title">HTML & CSS Grid</span>
            </div>
        </div>
    </div>
</div>
"""

# --- Page routes ---

@app.route("/")
def landing_page():
    return base_layout("AgiAI - Smart Farming", LANDING_HTML, "home")

@app.route("/dashboard")
def dashboard_page():
    return base_layout("AgiAI - Dashboard", DASHBOARD_HTML, "dashboard")

@app.route("/about")
def about_page():
    return base_layout("AgiAI - About", ABOUT_HTML, "about")

@app.route("/api/history")
def api_history():
    """
    Returns the simulation log entries from SQLite database.
    """
    try:
        turns = get_db_turns()
        reconstructed = reconstruct_turns_data(turns)
        return jsonify({
            "success": True,
            "history": reconstructed
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({
            "success": False,
            "error": f"Failed to retrieve database logs: {str(e)}"
        }), 500

@app.route("/run-simulation", methods=["POST"])
def run_simulation():
    """
    Clears current logs, instantiates simulation agents, and executes the simulation loop.
    Supports uploading a weather CSV to run custom simulation.
    Returns results in a JSON format.
    """
    import csv
    import io

    custom_days = []
    if "file" in request.files:
        uploaded_file = request.files["file"]
        if uploaded_file and uploaded_file.filename != '':
            try:
                content = uploaded_file.read().decode("utf-8", errors="ignore")
                f = io.StringIO(content)
                reader = csv.DictReader(f)
                for row in reader:
                    clean_row = {k.strip().lower(): v.strip() for k, v in row.items() if k}
                    if not clean_row:
                        continue
                    
                    day_val = int(clean_row.get("day", len(custom_days) + 1))
                    rain_prob = int(clean_row.get("rain_probability", 20))
                    temp = float(clean_row.get("temperature", 25.0))
                    risk = clean_row.get("risk", "low").lower()
                    rec_crop = clean_row.get("recommended_crop", "wheat").lower()
                    
                    custom_days.append({
                        "day": day_val,
                        "rain_probability": rain_prob,
                        "temperature": temp,
                        "risk": risk,
                        "recommended_crop": rec_crop
                    })
            except Exception as e:
                print(f"[CSV Parsing Error] {e}")
                return jsonify({"success": False, "error": f"Failed to parse CSV file: {str(e)}"}), 400

    try:
        # Clear existing logs for a fresh simulation run
        reset_db()
        
        # Instantiate agents
        weather_agent = WeatherAgent()
        crop_agent = CropStrategyAgent()
        finance_agent = FinanceAgent()
        manager_agent = FarmManagerAgent()
        print("[System] Simulation agents instantiated successfully.")
    except Exception as e:
        error_msg = f"Failed to initialize simulation agents: {str(e)}"
        print(f"[Error] {error_msg}")
        traceback.print_exc()
        return jsonify({"success": False, "error": error_msg}), 500

    results = []
    simulation_days = custom_days if custom_days else None
    total_turns = len(simulation_days) if simulation_days else 5

    # Run the agent loop
    for idx in range(total_turns):
        if simulation_days:
            day_data = simulation_days[idx]
            turn = day_data["day"]
            weather_report = {
                "rain_probability": day_data["rain_probability"],
                "temperature": day_data["temperature"],
                "risk": day_data["risk"],
                "recommended_crop": day_data["recommended_crop"]
            }
            print(f"\n[Simulation] Custom Day {turn}/{total_turns}: {weather_report}")
        else:
            turn = idx + 1
            print(f"\n[Simulation] Simulating Turn {turn}/5...")
            try:
                weather_report = weather_agent(turn)
            except Exception as e:
                weather_report = {
                    "rain_probability": 30,
                    "temperature": 25.0,
                    "risk": "low",
                    "recommended_crop": "wheat"
                }
                print(f"[WeatherAgent Error on Day {turn}] {e}")
        
        try:
            # 2. Crop recommendation suitability checks
            crop_report = crop_agent(weather_report)
            
            # 3. Financial budget verification checks
            finance_report = finance_agent()
            
            # 4. Manager agricultural decision resolution
            manager_decision = manager_agent(weather_report, crop_report, finance_report)
            
            # Write turn metrics to sqlite logs database
            save_turn(
                day=turn,
                weather=json.dumps(weather_report),
                crop=json.dumps(crop_report),
                money_spent=float(manager_decision.get("estimated_cost", 0.0)),
                profit=float(manager_decision.get("expected_return", 0.0)),
                decision=json.dumps(manager_decision)
            )
            
            # Append turn results to list
            results.append({
                "day": turn,
                "weather": weather_report,
                "crop": crop_report,
                "finance": finance_report,
                "manager": manager_decision
            })
            
            # Brief sleep delay
            if idx < total_turns - 1:
                time.sleep(0.3)

        except Exception as e:
            error_details = f"Day {turn} failed: {str(e)}"
            print(f"[Simulation Error] {error_details}")
            traceback.print_exc()
            results.append({
                "day": turn,
                "error": error_details
            })

    return jsonify({
        "success": True,
        "results": results
    })

@app.route("/analyzer")
def analyzer_page():
    return base_layout("AgiAI - Farm Analyzer", ANALYZER_HTML, "analyzer")

@app.route("/api/analysis/history")
def api_analysis_history():
    try:
        history = get_analysis_history()
        return jsonify({"success": True, "history": history})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/analysis/<int:analysis_id>/delete", methods=["POST"])
def api_delete_analysis(analysis_id):
    try:
        delete_analysis(analysis_id)
        return jsonify({"success": True})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    try:
        if "file" not in request.files:
            return jsonify({"success": False, "error": "No file uploaded"}), 400
            
        file = request.files["file"]
        if file.filename == "":
            return jsonify({"success": False, "error": "No file selected"}), 400
            
        analysis_type = request.form.get("analysis_type", "General Diagnostics")
        notes = request.form.get("notes", "")
        
        filename = file.filename
        mime_type = file.mimetype
        file_bytes = file.read()
        
        # Instantiate and run analyzer agent
        analyzer = FarmAnalyzerAgent()
        report_data = analyzer.analyze_file(
            filename=filename,
            mime_type=mime_type,
            file_bytes=file_bytes,
            analysis_type=analysis_type,
            notes=notes
        )
        
        report_json = json.dumps(report_data)
        
        # Save analysis to database
        save_analysis(
            filename=filename,
            file_type=mime_type,
            analysis_type=analysis_type,
            notes=notes,
            analysis_result=report_json
        )
        
        # Get the saved log details
        history = get_analysis_history()
        newest = history[0] if history else {}
        
        return jsonify({
            "success": True,
            "analysis": newest
        })
        
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

if __name__ == "__main__":
    # Start Flask server listening on all network interfaces
    app.run(host="0.0.0.0", port=5000, debug=True)
