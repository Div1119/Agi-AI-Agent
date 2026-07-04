<?php
/**
 * AgiAI Multi-Agent Farming System & Farm Analyzer
 * Built in PHP for universal hosting deployment (cPanel, standard Apache, etc.)
 */

// Enable error reporting for debugging
error_reporting(E_ALL);
ini_set('display_errors', 1);

// Ensure the memory directory exists
$dbDir = __DIR__ . '/memory';
if (!file_exists($dbDir)) {
    @mkdir($dbDir, 0777, true);
}

$dbPath = $dbDir . '/farm.db';

// Initialize SQLite Database
function getDB() {
    global $dbPath;
    $db = new SQLite3($dbPath);
    
    // Create farm_log table
    $db->exec("CREATE TABLE IF NOT EXISTS farm_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        day INTEGER,
        weather_data TEXT,
        crop_chosen TEXT,
        money_spent REAL,
        profit_earned REAL,
        decision_made TEXT,
        timestamp TEXT
    )");
    
    // Create farm_analysis_log table
    $db->exec("CREATE TABLE IF NOT EXISTS farm_analysis_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        filename TEXT,
        file_type TEXT,
        analysis_type TEXT,
        notes TEXT,
        analysis_result TEXT,
        timestamp TEXT
    )");
    
    return $db;
}

// Env parsing utility
function getGeminiApiKey() {
    $key = getenv('GEMINI_API_KEY');
    if ($key) return $key;
    
    $envPath = __DIR__ . '/.env';
    if (file_exists($envPath)) {
        $lines = file($envPath, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
        foreach ($lines as $line) {
            $line = trim($line);
            if (strpos($line, '#') === 0) continue;
            if (strpos($line, '=') !== false) {
                list($name, $value) = explode('=', $line, 2);
                if (trim($name) === 'GEMINI_API_KEY') {
                    // Strip optional quotes
                    return trim($value, "\"' ");
                }
            }
        }
    }
    return null;
}

// Gemini API Call helper
function callGeminiAPI($prompt, $imageMime = null, $imageBase64 = null) {
    $apiKey = getGeminiApiKey();
    if (!$apiKey) {
        throw new Exception("GEMINI_API_KEY is not configured. Please define it in your .env file.");
    }
    
    $url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=" . urlencode($apiKey);
    
    $parts = [];
    $parts[] = ["text" => $prompt];
    if ($imageMime && $imageBase64) {
        $parts[] = [
            "inlineData" => [
                "mimeType" => $imageMime,
                "data" => $imageBase64
            ]
        ];
    }
    
    $payload = [
        "contents" => [
            [
                "parts" => $parts
            ]
        ],
        "generationConfig" => [
            "responseMimeType" => "application/json"
        ]
    ];
    
    $ch = curl_init($url);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_POST, true);
    curl_setopt($ch, CURLOPT_HTTPHEADER, ['Content-Type: application/json']);
    curl_setopt($ch, CURLOPT_POSTFIELDS, json_encode($payload));
    curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false); // For local system compatibility
    
    $response = curl_exec($ch);
    if (curl_errno($ch)) {
        $error_msg = curl_error($ch);
        curl_close($ch);
        throw new Exception("cURL Error: " . $error_msg);
    }
    
    $statusCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    
    if ($statusCode !== 200) {
        throw new Exception("Gemini API returned code " . $statusCode . ": " . $response);
    }
    
    $data = json_decode($response, true);
    if (isset($data['candidates'][0]['content']['parts'][0]['text'])) {
        return $data['candidates'][0]['content']['parts'][0]['text'];
    }
    
    throw new Exception("Empty or invalid response from Gemini API: " . $response);
}

// Route handling
$action = $_GET['action'] ?? null;
$page = $_GET['page'] ?? 'home';

// API: get turns logs history
if ($action === 'history') {
    header('Content-Type: application/json');
    try {
        $db = getDB();
        $res = $db->query("SELECT * FROM farm_log ORDER BY day ASC");
        
        $turns = [];
        while ($row = $res->fetchArray(SQLITE3_ASSOC)) {
            $turns[] = $row;
        }
        
        // Reconstruct financial parameters dynamically
        $reconstructed = [];
        $available_money = 50000;
        
        foreach ($turns as $turn) {
            $weather = json_decode($turn['weather_data'], true) ?: [
                "rain_probability" => "N/A", "temperature" => "N/A", "risk" => "unknown", "recommended_crop" => "unknown"
            ];
            $crop = json_decode($turn['crop_chosen'], true) ?: [
                "best_crop" => "wheat", "expected_profit" => intval($turn['profit_earned']), "confidence" => "medium", "reasoning" => "N/A"
            ];
            $manager = json_decode($turn['decision_made'], true) ?: [
                "action" => "wait", "quantity" => 0, "estimated_cost" => intval($turn['money_spent']), "expected_return" => intval($turn['profit_earned']), "reasoning" => "N/A"
            ];
            
            $max_seed_budget = intval(0.30 * $available_money);
            $finance = [
                "available_money" => $available_money,
                "max_seed_budget" => $max_seed_budget,
                "can_afford_rice" => $available_money >= 5000,
                "can_afford_wheat" => $available_money >= 3000,
                "can_afford_corn" => $available_money >= 4000
            ];
            
            $reconstructed[] = [
                "day" => $turn['day'],
                "weather" => $weather,
                "crop" => $crop,
                "finance" => $finance,
                "manager" => $manager
            ];
            
            $available_money -= floatval($turn['money_spent']);
        }
        
        echo json_encode(["success" => true, "history" => $reconstructed]);
    } catch (Exception $e) {
        echo json_encode(["success" => false, "error" => $e->getMessage()]);
    }
    exit;
}

// API: get analysis history logs
if ($action === 'analysis_history') {
    header('Content-Type: application/json');
    try {
        $db = getDB();
        $res = $db->query("SELECT * FROM farm_analysis_log ORDER BY id DESC");
        
        $history = [];
        while ($row = $res->fetchArray(SQLITE3_ASSOC)) {
            $history[] = $row;
        }
        
        echo json_encode(["success" => true, "history" => $history]);
    } catch (Exception $e) {
        echo json_encode(["success" => false, "error" => $e->getMessage()]);
    }
    exit;
}

// API: delete analysis record
if ($action === 'delete_analysis') {
    header('Content-Type: application/json');
    try {
        $id = intval($_GET['id'] ?? 0);
        if ($id > 0) {
            $db = getDB();
            $db->exec("DELETE FROM farm_analysis_log WHERE id = $id");
            echo json_encode(["success" => true]);
        } else {
            echo json_encode(["success" => false, "error" => "Invalid ID specified"]);
        }
    } catch (Exception $e) {
        echo json_encode(["success" => false, "error" => $e->getMessage()]);
    }
    exit;
}

// API: run agents simulation
if ($action === 'run_simulation') {
    header('Content-Type: application/json');
    try {
        $db = getDB();
        $db->exec("DELETE FROM farm_log"); // Clear database
        
        // Parse uploaded simulation CSV file (if available)
        $custom_days = [];
        if (isset($_FILES['file']) && $_FILES['file']['error'] === UPLOAD_ERR_OK) {
            $handle = fopen($_FILES['file']['tmp_name'], 'r');
            if ($handle !== false) {
                // Read header row
                $headers = fgetcsv($handle);
                $headers = array_map(function($h) { return trim(strtolower($h)); }, $headers);
                
                while (($data = fgetcsv($handle)) !== false) {
                    $row = array_combine($headers, $data);
                    if (!$row) continue;
                    
                    $day_val = intval($row['day'] ?? count($custom_days) + 1);
                    $rain_prob = intval($row['rain_probability'] ?? $row['rain_prob'] ?? 20);
                    $temp = floatval($row['temperature'] ?? $row['temp'] ?? 25.0);
                    $risk = trim(strtolower($row['risk'] ?? 'low'));
                    $rec_crop = trim(strtolower($row['recommended_crop'] ?? $row['crop'] ?? 'wheat'));
                    
                    $custom_days[] = [
                        "day" => $day_val,
                        "rain_probability" => $rain_prob,
                        "temperature" => $temp,
                        "risk" => $risk,
                        "recommended_crop" => $rec_crop
                    ];
                }
                fclose($handle);
            }
        }
        
        $simulation_days = count($custom_days) > 0 ? $custom_days : null;
        if ($simulation_days) {
            $total_turns = count($simulation_days);
        } else {
            $total_turns = isset($_POST['days']) ? intval($_POST['days']) : 5;
            $total_turns = max(1, min($total_turns, 100));
        }
        
        $results = [];
        $available_money = 50000;
        $crops_list = isset($_POST['crops']) ? trim($_POST['crops']) : "rice, wheat, corn";
        
        for ($idx = 0; $idx < $total_turns; $idx++) {
            $turn = $idx + 1;
            
            // 1. Simulate weather
            if ($simulation_days) {
                $day_data = $simulation_days[$idx];
                $turn = $day_data['day'];
                $weather = [
                    "rain_probability" => $day_data['rain_probability'],
                    "temperature" => $day_data['temperature'],
                    "risk" => $day_data['risk'],
                    "recommended_crop" => $day_data['recommended_crop']
                ];
            } else {
                $weatherPrompt = "Simulate weather conditions for a farm on day $turn. Return ONLY a valid JSON object with fields: 'rain_probability' (0-100), 'temperature' (in Celsius), 'risk' ('low', 'medium', or 'high'), 'recommended_crop' (must be chosen from this list: $crops_list).";
                try {
                    $weatherJson = callGeminiAPI($weatherPrompt);
                    $weather = json_decode($weatherJson, true);
                } catch (Exception $e) {
                    $cropsArray = array_map('trim', explode(',', $crops_list));
                    $fallbackCrop = $cropsArray[0] ?: "wheat";
                    $weather = [
                        "rain_probability" => intval(($turn * 17) % 100),
                        "temperature" => round(20.0 + ($turn * 2.5) % 15, 1),
                        "risk" => $turn % 2 === 0 ? "medium" : "low",
                        "recommended_crop" => $fallbackCrop
                    ];
                }
            }
            
            // 2. Crop Strategy recommendation
            $cropPrompt = "Analyze weather conditions and compare profitability of planting these crops: $crops_list. Weather: " . json_encode($weather) . ". Return ONLY a valid JSON object with: 'best_crop' (must be chosen from list: $crops_list), 'expected_profit' (int), 'confidence', 'reasoning'.";
            try {
                $cropJson = callGeminiAPI($cropPrompt);
                $crop = json_decode($cropJson, true);
            } catch (Exception $e) {
                $crop = [
                    "best_crop" => $weather['recommended_crop'],
                    "expected_profit" => 35000,
                    "confidence" => "medium",
                    "reasoning" => "Fallback crop recommendation."
                ];
            }
            
            // 3. Finance checks
            $max_seed_budget = intval(0.30 * $available_money);
            $finance = [
                "available_money" => $available_money,
                "max_seed_budget" => $max_seed_budget
            ];
            foreach (explode(',', $crops_list) as $cropItem) {
                $c_name = trim(strtolower($cropItem));
                if ($c_name === '') continue;
                $cost = ($c_name === 'wheat') ? 3000 : (($c_name === 'rice') ? 5000 : 4000);
                $finance["can_afford_" . $c_name] = ($available_money >= $cost);
            }
            
            // 4. Farm Manager decisions
            $managerPrompt = "You are an expert farm manager. Based on these reports, make the final farming decision: WEATHER: " . json_encode($weather) . ", CROP: " . json_encode($crop) . ", FINANCE: " . json_encode($finance) . ". Return ONLY a JSON object with: 'action' (buy_{X}_seed where X is a crop from this list: $crops_list, or wait), 'quantity' (int), 'estimated_cost' (int), 'expected_return' (int), 'reasoning'.";
            try {
                $managerJson = callGeminiAPI($managerPrompt);
                $manager = json_decode($managerJson, true);
            } catch (Exception $e) {
                $cropName = $crop['best_crop'];
                $cost = ($cropName === 'wheat') ? 3000 : (($cropName === 'rice') ? 5000 : 4000);
                $qty = min(floor($max_seed_budget / $cost), floor($available_money / $cost));
                $qty = max($qty, 1);
                
                $manager = [
                    "action" => "buy_" . $cropName . "_seed",
                    "quantity" => intval($qty),
                    "estimated_cost" => intval($qty * $cost),
                    "expected_return" => intval($crop['expected_profit'] * ($qty / 3)),
                    "reasoning" => "Fallback manager decision."
                ];
            }
            
            // Save to database
            $stmt = $db->prepare("INSERT INTO farm_log (day, weather_data, crop_chosen, money_spent, profit_earned, decision_made, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)");
            $stmt->bindValue(1, $turn, SQLITE3_INTEGER);
            $stmt->bindValue(2, json_encode($weather), SQLITE3_TEXT);
            $stmt->bindValue(3, json_encode($crop), SQLITE3_TEXT);
            $stmt->bindValue(4, floatval($manager['estimated_cost']), SQLITE3_FLOAT);
            $stmt->bindValue(5, floatval($manager['expected_return']), SQLITE3_FLOAT);
            $stmt->bindValue(6, json_encode($manager), SQLITE3_TEXT);
            $stmt->bindValue(7, date('c'), SQLITE3_TEXT);
            $stmt->execute();
            
            $results[] = [
                "day" => $turn,
                "weather" => $weather,
                "crop" => $crop,
                "finance" => $finance,
                "manager" => $manager
            ];
            
            $available_money -= floatval($manager['estimated_cost']);
            
            if ($idx < $total_turns - 1) {
                usleep(300000); // 0.3s delay
            }
        }
        
        echo json_encode(["success" => true, "results" => $results]);
    } catch (Exception $e) {
        echo json_encode(["success" => false, "error" => $e->getMessage()]);
    }
    exit;
}

// API: analyze file upload diagnostics
if ($action === 'analyze') {
    header('Content-Type: application/json');
    try {
        if (!isset($_FILES['file']) || $_FILES['file']['error'] !== UPLOAD_ERR_OK) {
            throw new Exception("File upload failed or was empty.");
        }
        
        $file = $_FILES['file'];
        $filename = $file['name'];
        $mimeType = $file['type'];
        $filePath = $file['tmp_name'];
        $fileBytes = file_get_contents($filePath);
        
        $analysisType = $_POST['analysis_type'] ?? 'General Diagnostics';
        $notes = $_POST['notes'] ?? '';
        
        $isImage = strpos($mimeType, 'image/') === 0;
        
        $prompt = "You are an expert agricultural scientist, plant pathologist, and soil agronomy advisor.
Analyze the following uploaded file from a farmer.
File Details:
- Filename: $filename
- File Type: $mimeType
- Selected Analysis: $analysisType
- Farmer's Notes/Observations: " . ($notes ? $notes : 'None') . "

Review the file. If it is an image, inspect the crop leaves or soil color. If it is a data file, read the nutrient parameters.
Return ONLY a valid JSON object with the following fields:
- 'status_badge': status phrase (e.g. 'Healthy Soil', 'Pest Spotted', 'Nitrogen Low'). Max 4 words.
- 'status_color': Must be exactly one of: 'green', 'yellow', 'red'.
- 'summary': concise 1-2 sentence overview of diagnosis.
- 'diagnostic_details': detailed diagnostic report formatted in Markdown (headings, bullet points, parameter tables).
- 'action_items': A JSON list of 3-5 concrete actionable steps the farmer can take immediately.

Do not include any explanation, markdown formatting (like ```json), or extra text outside the JSON object.";

        $imageBase64 = null;
        if ($isImage) {
            $imageBase64 = base64_encode($fileBytes);
        } else {
            $textContent = mb_convert_encoding($fileBytes, 'UTF-8', 'UTF-8,ASCII,ISO-8859-1,UTF-16');
            $prompt .= "\n\nDATA FILE CONTENT:\n```\n" . substr($textContent, 0, 5000) . "\n```";
        }
        
        $aiJson = callGeminiAPI($prompt, $isImage ? $mimeType : null, $imageBase64);
        
        // Save to SQLite
        $db = getDB();
        $stmt = $db->prepare("INSERT INTO farm_analysis_log (filename, file_type, analysis_type, notes, analysis_result, timestamp) VALUES (?, ?, ?, ?, ?, ?)");
        $stmt->bindValue(1, $filename, SQLITE3_TEXT);
        $stmt->bindValue(2, $mimeType, SQLITE3_TEXT);
        $stmt->bindValue(3, $analysisType, SQLITE3_TEXT);
        $stmt->bindValue(4, $notes, SQLITE3_TEXT);
        $stmt->bindValue(5, $aiJson, SQLITE3_TEXT);
        $stmt->bindValue(6, date('c'), SQLITE3_TEXT);
        $stmt->execute();
        
        $newId = $db->lastInsertRowID();
        $newReport = [
            "id" => $newId,
            "filename" => $filename,
            "file_type" => $mimeType,
            "analysis_type" => $analysisType,
            "notes" => $notes,
            "analysis_result" => $aiJson,
            "timestamp" => date('c')
        ];
        
        echo json_encode(["success" => true, "analysis" => $newReport]);
    } catch (Exception $e) {
        echo json_encode(["success" => false, "error" => $e->getMessage()]);
    }
    exit;
}

// RENDER HTML PAGES
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AgiAI - Smart Farming Platform</title>
    <link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }
        :root {
            --bg-color: #08120e;
            --primary-color: #1B4332;
            --accent-color: #52B788;
            --accent-hover: #40916C;
            --text-white: #ffffff;
            --text-muted: #D8F3DC;
            --profit-gold: #FFD700;
            --card-bg: rgba(27, 67, 50, 0.45);
            --border-color: rgba(82, 183, 136, 0.25);
        }
        html, body {
            overflow-x: hidden;
            width: 100%;
            position: relative;
        }
        body {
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
        }
        h1, h2, h3, h4, h5, h6 {
            font-family: 'Poppins', sans-serif;
            font-weight: 700;
        }
        
        .navbar {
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
        }
        .nav-container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 0 1.5rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            height: 100%;
        }
        .logo {
            font-family: 'Poppins', sans-serif;
            font-size: 1.6rem;
            font-weight: 800;
            color: #fff;
            text-decoration: none;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        .hamburger {
            display: none;
            flex-direction: column;
            justify-content: space-between;
            width: 26px;
            height: 18px;
            background: transparent;
            border: none;
            cursor: pointer;
            z-index: 1001;
        }
        .hamburger .bar {
            width: 100%;
            height: 3px;
            background-color: #fff;
            border-radius: 10px;
            transition: all 0.3s ease;
        }
        .nav-menu {
            display: flex;
            list-style: none;
            gap: 2rem;
        }
        .nav-link {
            color: rgba(255, 255, 255, 0.85);
            text-decoration: none;
            font-weight: 600;
            font-size: 1rem;
            transition: color 0.3s ease;
            padding: 0.5rem 0;
            position: relative;
        }
        .nav-link:hover, .nav-link.active {
            color: var(--accent-color);
        }
        .nav-link::after {
            content: '';
            position: absolute;
            width: 0%;
            height: 2px;
            bottom: 0;
            left: 0;
            background-color: var(--accent-color);
            transition: width 0.3s ease;
        }
        .nav-link:hover::after, .nav-link.active::after {
            width: 100%;
        }
        
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 2.5rem 1.5rem;
            width: 100%;
            flex-grow: 1;
        }
        
        .glass-card {
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
            border-radius: 16px;
            padding: 2rem;
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4);
            transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1), border-color 0.3s ease, box-shadow 0.3s ease;
        }
        .glass-card:hover {
            transform: translateY(-5px);
            border-color: rgba(82, 183, 136, 0.45);
            box-shadow: 0 12px 40px rgba(82, 183, 136, 0.2);
        }
        
        .btn {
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
        }
        .btn-primary {
            background: linear-gradient(135deg, var(--accent-color) 0%, #40916c 100%);
            color: #081c15;
            box-shadow: 0 4px 14px rgba(82, 183, 136, 0.4);
        }
        .btn-primary:hover {
            background: linear-gradient(135deg, #74c69d 0%, var(--accent-color) 100%);
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(82, 183, 136, 0.6);
        }
        .btn-primary:disabled {
            background: #2d3748;
            color: #a0aec0;
            cursor: not-allowed;
            box-shadow: none;
            transform: none;
        }
        
        footer {
            text-align: center;
            padding: 2rem;
            color: rgba(216, 243, 220, 0.6);
            font-size: 0.9rem;
            border-top: 1px solid rgba(82, 183, 136, 0.1);
            margin-top: auto;
        }
        
        @media (max-width: 768px) {
            .hamburger { display: flex; }
            .nav-menu {
                position: fixed;
                top: 70px;
                left: -100%;
                width: 100%;
                height: calc(100vh - 70px);
                background: rgba(8, 18, 14, 0.98);
                flex-direction: column;
                align-items: center;
                justify-content: center;
                gap: 2.5rem;
                transition: left 0.3s ease;
                border-top: 1px solid rgba(82, 183, 136, 0.15);
            }
            .nav-menu.active { left: 0; }
            .nav-link { font-size: 1.5rem; }
        }
    </style>
</head>
<body>
    <nav class="navbar">
        <div class="nav-container">
            <a href="?page=home" class="logo">🌾 AgiAI</a>
            <button class="hamburger" id="hamburger-btn" aria-label="Toggle Navigation">
                <span class="bar"></span>
                <span class="bar"></span>
                <span class="bar"></span>
            </button>
            <ul class="nav-menu" id="nav-menu">
                <li><a href="?page=home" class="nav-link <?php echo $page === 'home' ? 'active' : ''; ?>">Home</a></li>
                <li><a href="?page=dashboard" class="nav-link <?php echo $page === 'dashboard' ? 'active' : ''; ?>">Dashboard</a></li>
                <li><a href="?page=analyzer" class="nav-link <?php echo $page === 'analyzer' ? 'active' : ''; ?>">Farm Analyzer</a></li>
                <li><a href="?page=about" class="nav-link <?php echo $page === 'about' ? 'active' : ''; ?>">About</a></li>
            </ul>
        </div>
    </nav>
    
    <div class="container">
        <?php
        if ($page === 'dashboard') {
            // Dashboard page
            ?>
            <style>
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
                    color: var(--text-muted);
                    font-weight: 600;
                }
                .stat-val { font-size: 1.8rem; font-weight: 800; }
                
                .dashboard-controls {
                    display: flex;
                    flex-direction: column;
                    gap: 1.5rem;
                    align-items: center;
                }
                .btn-run {
                    min-width: 200px;
                    height: 50px;
                }
                
                .progress-container {
                    margin-top: 2rem;
                    display: flex;
                    flex-direction: column;
                    gap: 1.25rem;
                    text-align: left;
                    width: 100%;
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
                }
                .agent-steps {
                    display: flex;
                    justify-content: space-around;
                    flex-wrap: wrap;
                    gap: 0.75rem;
                    margin-top: 0.5rem;
                    width: 100%;
                }
                .agent-step {
                    font-size: 0.85rem;
                    padding: 0.5rem 1rem;
                    border-radius: 9999px;
                    background: rgba(255, 255, 255, 0.05);
                    border: 1px solid var(--border-color);
                    color: rgba(255, 255, 255, 0.5);
                }
                .agent-step.active {
                    background: rgba(82, 183, 136, 0.2);
                    border-color: var(--accent-color);
                    color: #fff;
                }
                .agent-step.completed {
                    background: rgba(82, 183, 136, 0.4);
                    border-color: var(--accent-color);
                    color: #fff;
                }
                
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
                .profit-badge { color: var(--profit-gold); font-weight: 800; font-size: 1.2rem; }
                .card-section { display: flex; flex-direction: column; gap: 0.4rem; }
                .section-title {
                    font-size: 0.85rem;
                    text-transform: uppercase;
                    color: var(--accent-color);
                    font-weight: 700;
                    border-left: 3px solid var(--accent-color);
                    padding-left: 0.5rem;
                    margin-bottom: 0.25rem;
                }
                .info-item { font-size: 0.95rem; line-height: 1.4; }
                .info-item strong { color: #fff; }
                .sub-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; }
                
                .chart-section { margin-bottom: 2.5rem; }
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
                    justify-content: flex-end;
                    height: 100%;
                }
                .chart-bar {
                    width: 100%;
                    background: linear-gradient(to top, var(--primary-color), var(--accent-color));
                    border-top-left-radius: 6px;
                    border-top-right-radius: 6px;
                    height: 0%;
                    transition: height 1.2s cubic-bezier(0.4, 0, 0.2, 1);
                    position: relative;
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
                .chart-bar:hover .chart-bar-tooltip { opacity: 1; }
                .chart-bar-label { margin-top: 0.5rem; font-size: 0.85rem; font-weight: 600; }
                
                .summary-details {
                    display: grid;
                    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
                    gap: 1.5rem;
                    margin-top: 1.5rem;
                }
                .summary-item { font-size: 1.1rem; line-height: 1.6; }
                .summary-item strong { color: #fff; }
                
                .empty-state {
                    text-align: center;
                    padding: 4rem 2rem;
                    color: var(--text-muted);
                    font-size: 1.1rem;
                    grid-column: 1 / -1;
                }
            </style>
            
            <div class="stats-bar">
                <div class="stat-card glass-card">
                    <span class="stat-label">💵 Current Budget</span>
                    <span class="stat-val" id="stat-budget">₹50,000</span>
                </div>
                <div class="stat-card glass-card">
                    <span class="stat-label">📅 Days Run</span>
                    <span class="stat-val" id="stat-days">0 Days</span>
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
            
            <div class="dashboard-controls glass-card">
                <div style="text-align: center; max-width: 700px;">
                    <h3 style="margin-bottom: 0.5rem; font-size: 1.5rem;">🚜 Farm Simulation Dashboard</h3>
                    <p style="color: var(--text-muted); font-size: 0.95rem;">Run a default 5-day AI weather simulation, or upload a custom weather log to analyze crop decisions over any period.</p>
                </div>
                
                <div style="display: flex; gap: 1.5rem; width: 100%; max-width: 800px; flex-wrap: wrap; justify-content: center; align-items: flex-start; border-top: 1px solid rgba(82, 183, 136, 0.15); padding-top: 1.5rem;">
                    <div style="flex: 1; min-width: 100px; text-align: left;">
                        <label style="font-size: 0.85rem; font-weight: 700; display: block; margin-bottom: 0.5rem; color: var(--text-muted);">📅 Days</label>
                        <input type="number" id="sim-days-input" min="1" max="100" value="5" style="background: rgba(8, 18, 14, 0.7); border: 1px solid var(--border-color); color: #fff; padding: 0.5rem; border-radius: 6px; width: 100%; font-size: 0.9rem;">
                        <p style="font-size: 0.75rem; color: rgba(255,255,255,0.4); margin-top: 0.25rem;">Simulation length</p>
                    </div>

                    <div style="flex: 2; min-width: 180px; text-align: left;">
                        <label style="font-size: 0.85rem; font-weight: 700; display: block; margin-bottom: 0.5rem; color: var(--text-muted);">🌾 Crops to Optimize</label>
                        <input type="text" id="sim-crops-input" value="rice, wheat, corn" style="background: rgba(8, 18, 14, 0.7); border: 1px solid var(--border-color); color: #fff; padding: 0.5rem; border-radius: 6px; width: 100%; font-size: 0.9rem;">
                        <p style="font-size: 0.75rem; color: rgba(255,255,255,0.4); margin-top: 0.25rem;">Comma-separated list</p>
                    </div>

                    <div style="flex: 2; min-width: 200px; text-align: left;">
                        <label style="font-size: 0.85rem; font-weight: 700; display: block; margin-bottom: 0.5rem; color: var(--text-muted);">📁 Upload Weather Log (CSV)</label>
                        <input type="file" id="sim-file-uploader" accept=".csv" style="background: rgba(8, 18, 14, 0.7); border: 1px solid var(--border-color); color: #fff; padding: 0.5rem; border-radius: 6px; width: 100%; font-size: 0.9rem;">
                        <p style="font-size: 0.75rem; color: rgba(255,255,255,0.4); margin-top: 0.25rem;">Overrides days. Headers: `day, rain_prob...`</p>
                    </div>
                    
                    <button class="btn btn-primary btn-run" id="run-btn" onclick="startSimulation()" style="flex-shrink: 0; min-width: 160px; height: 50px; margin-top: 1.5rem;">
                        🚀 Run Simulation
                    </button>
                </div>
                
                <div class="progress-container" id="progress-container" style="display: none;">
                    <div class="progress-bar-outer">
                        <div class="progress-bar-inner" id="progress-bar-inner"></div>
                    </div>
                    <div class="progress-status-log" id="progress-status-log">Spawning agents...</div>
                    
                    <div class="agent-steps">
                        <div class="agent-step" id="step-weather">🌦️ Weather Agent</div>
                        <div class="agent-step" id="step-crop">🌱 Crop Agent</div>
                        <div class="agent-step" id="step-finance">💰 Finance Agent</div>
                        <div class="agent-step" id="step-manager">🚜 Manager Agent</div>
                    </div>
                </div>
            </div>
            
            <div class="chart-section glass-card" id="chart-section" style="display: none;">
                <h3 id="chart-title-text-simulation" style="margin-bottom: 1.5rem; text-align: center;">📈 Expected Profit Trend (Day 1 - 5)</h3>
                <div class="bar-chart" id="profit-chart"></div>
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
                        const response = await fetch('?action=history');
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
                    const daysInput = document.getElementById('sim-days-input');
                    const cropsInput = document.getElementById('sim-crops-input');
                    const file = fileInput.files[0];
                    const formData = new FormData();
                    if (file) {
                        formData.append('file', file);
                    }
                    if (daysInput) {
                        formData.append('days', daysInput.value);
                    }
                    if (cropsInput) {
                        formData.append('crops', cropsInput.value);
                    }
                    
                    const simulationPromise = fetch('?action=run_simulation', {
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
                                <div class="info-item" style="color: #fca5a5;">Failed day run: ${dayData.error}</div>
                            `;
                            grid.appendChild(card);
                            return;
                        }
                        
                        const w = dayData.weather;
                        const c = dayData.crop;
                        const f = dayData.finance;
                        const m = dayData.manager;
                        
                        totalSpent += m.estimated_cost;
                        totalExpectedReturn += m.expected_return;
                        decisions.push(m.action.replace('buy_', '').replace('_seed', ''));
                        
                        const currentCrop = c.best_crop || 'none';
                        cropCounts[currentCrop] = (cropCounts[currentCrop] || 0) + 1;
                        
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
                                <div class="info-item" style="color: var(--text-muted); font-size: 0.85rem; font-style: italic;">"${c.reasoning}"</div>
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
                                <div class="info-item" style="color: var(--text-muted); font-size: 0.85rem; font-style: italic;">"${m.reasoning}"</div>
                            </div>
                        `;
                        grid.appendChild(card);
                        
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
                    
                    document.getElementById('chart-section').style.display = 'block';
                    document.getElementById('chart-title-text-simulation').innerText = '📈 Expected Profit Trend (Day 1 - ' + results.length + ')';
                    
                    const netProfit = totalExpectedReturn - totalSpent;
                    document.getElementById('summary-spent').innerText = '₹' + totalSpent.toLocaleString();
                    document.getElementById('summary-return').innerText = '₹' + totalExpectedReturn.toLocaleString();
                    
                    const netEl = document.getElementById('summary-net');
                    netEl.innerText = '₹' + netProfit.toLocaleString();
                    netEl.style.color = netProfit >= 0 ? 'var(--profit-gold)' : '#ef4444';
                    
                    document.getElementById('summary-decisions').innerText = decisions.join(', ').toUpperCase();
                    document.getElementById('summary-section').style.display = 'block';
                    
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
            <?php
        } elseif ($page === 'analyzer') {
            // Farm Analyzer page
            ?>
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
                .form-select:focus, .form-textarea:focus { border-color: var(--accent-color); }
                .form-textarea { resize: vertical; min-height: 100px; }
                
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
                .badge-green { background: rgba(82, 183, 136, 0.2); color: #52B788; border-color: #52B788; }
                .badge-yellow { background: rgba(251, 188, 5, 0.15); color: #FBBC05; border-color: #FBBC05; }
                .badge-red { background: rgba(234, 67, 53, 0.15); color: #EA4335; border-color: #EA4335; }
                
                .report-body { font-size: 1rem; line-height: 1.6; color: rgba(255, 255, 255, 0.95); }
                .report-body h2 {
                    font-size: 1.3rem;
                    color: var(--accent-color);
                    margin: 1.5rem 0 0.75rem 0;
                    border-bottom: 1px solid rgba(82, 183, 136, 0.1);
                    padding-bottom: 0.25rem;
                }
                .report-body h2:first-of-type { margin-top: 0; }
                .report-body p { margin-bottom: 1rem; }
                .report-body ul { margin-left: 1.5rem; margin-bottom: 1rem; }
                .report-body li { margin-bottom: 0.5rem; }
                .report-body table { width: 100%; border-collapse: collapse; margin: 1rem 0; }
                .report-body th, .report-body td { border: 1px solid var(--border-color); padding: 0.6rem; text-align: left; }
                .report-body th { background: rgba(82, 183, 136, 0.15); }
                
                .checklist-title { font-size: 1.1rem; font-weight: 700; color: var(--profit-gold); margin-bottom: 0.75rem; }
                .checklist-container { display: flex; flex-direction: column; gap: 0.5rem; }
                .checklist-item {
                    display: flex;
                    align-items: flex-start;
                    gap: 0.75rem;
                    padding: 0.6rem 0.8rem;
                    border-radius: 6px;
                    background: rgba(255, 255, 255, 0.03);
                    border: 1px solid rgba(255, 255, 255, 0.05);
                    cursor: pointer;
                }
                .checklist-item input[type="checkbox"] { margin-top: 0.25rem; accent-color: var(--accent-color); width: 18px; height: 18px; }
                .checklist-item.checked { color: rgba(255, 255, 255, 0.4); text-decoration: line-through; background: rgba(255, 255, 255, 0.01); }
                
                .analyzer-progress { display: flex; flex-direction: column; gap: 1rem; align-items: center; text-align: center; padding: 3rem 1.5rem; }
                .history-section { margin-top: 4rem; }
                .history-title { font-size: 1.8rem; margin-bottom: 1.5rem; text-align: center; border-bottom: 1px solid rgba(82, 183, 136, 0.15); padding-bottom: 0.75rem; }
                .history-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 1.5rem; }
                .history-card { padding: 1.25rem; cursor: pointer; transition: all 0.3s ease; display: flex; flex-direction: column; gap: 0.75rem; }
                .history-card:hover { transform: translateY(-3px); border-color: var(--accent-color); box-shadow: 0 6px 20px rgba(82, 183, 136, 0.15); }
                .history-card-header { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; }
                .history-card-name { font-weight: 700; font-size: 1.05rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 160px; }
                .history-card-date { font-size: 0.8rem; color: rgba(255, 255, 255, 0.4); }
                .history-card-btn-delete { background: transparent; border: none; color: #ef4444; cursor: pointer; padding: 0.3rem; }
                
                @media print {
                    .navbar, footer, .upload-section, .history-section, .btn-print, .history-card-btn-delete, #empty-state-report, #loading-state-report { display: none !important; }
                    .report-card { border: none !important; box-shadow: none !important; background: transparent !important; position: relative !important; padding: 0 !important; }
                    .report-badge { border: 1px solid #000 !important; color: #000 !important; background: #fff !important; }
                    .report-body h2 { border-bottom: 2px solid #000 !important; color: #000 !important; }
                }
                
                @media (max-width: 992px) {
                    .analyzer-layout { grid-template-columns: 1fr; }
                    .report-card { position: relative; top: 0; }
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
                            <textarea class="form-textarea" id="notes" name="notes" placeholder="E.g. Yellow leaves on tomatoes, soil smells sour..."></textarea>
                        </div>
                        
                        <button type="submit" class="btn btn-primary" style="width: 100%; font-size: 1.1rem; padding: 0.9rem;" id="submit-btn">
                            🔬 Analyze with Agricultural AI
                        </button>
                    </form>
                </div>
                
                <div class="report-card glass-card" id="analysis-report-card">
                    <div class="empty-state" id="empty-state-report" style="padding: 4rem 1.5rem; text-align: center;">
                        <span style="font-size: 3rem; display: block; margin-bottom: 1rem;">🔬</span>
                        <p>Upload a file and request analysis on the left to generate agricultural recommendations.</p>
                    </div>
                    
                    <div class="analyzer-progress" id="loading-state-report" style="display: none;">
                        <div class="progress-bar-outer" style="width: 80%;">
                            <div class="progress-bar-inner" id="analyzer-progress-bar" style="width: 0%;"></div>
                        </div>
                        <div class="progress-status-log" id="analyzer-status-text">Uploading file...</div>
                    </div>
                    
                    <div id="report-content" style="display: none;">
                        <div class="report-header">
                            <div>
                                <h3 style="font-size: 1.5rem;" id="report-title-text">Agricultural Diagnostics</h3>
                                <p style="font-size: 0.85rem; color: rgba(255,255,255,0.4);" id="report-file-info">File: test.csv</p>
                            </div>
                            <span class="report-badge badge-yellow" id="report-badge-status">Warning</span>
                        </div>
                        
                        <div class="report-body" id="report-body-text"></div>
                        
                        <div id="report-checklist-wrapper" style="border-top: 1px solid rgba(82,183,136,0.15); padding-top: 1.5rem; margin-top: 1rem;">
                            <h4 class="checklist-title">📋 Action Checklist for Farmers</h4>
                            <div class="checklist-container" id="report-checklist"></div>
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
                <div class="history-grid" id="history-grid"></div>
            </div>
            
            <script>
                document.addEventListener("DOMContentLoaded", loadAnalysisHistory);
                
                const dropZone = document.getElementById('drop-zone');
                ['dragenter', 'dragover'].forEach(name => {
                    dropZone.addEventListener(name, e => {
                        e.preventDefault();
                        dropZone.classList.add('dragover');
                    });
                });
                ['dragleave', 'drop'].forEach(name => {
                    dropZone.addEventListener(name, e => {
                        e.preventDefault();
                        dropZone.classList.remove('dragover');
                    });
                });
                dropZone.addEventListener('drop', e => {
                    const input = document.getElementById('file-uploader');
                    input.files = e.dataTransfer.files;
                    fileSelected(input);
                });
                
                function fileSelected(input) {
                    const file = input.files[0];
                    const text = document.getElementById('upload-status-text');
                    const icon = document.getElementById('upload-status-icon');
                    if (file) {
                        text.innerText = file.name;
                        icon.innerText = file.type.startsWith('image/') ? "🖼️" : "📄";
                    }
                }
                
                async function loadAnalysisHistory() {
                    try {
                        const response = await fetch('?action=analysis_history');
                        const data = await response.json();
                        if (data.success && data.history) {
                            renderHistory(data.history);
                        }
                    } catch (err) {
                        console.error(err);
                    }
                }
                
                function renderHistory(history) {
                    const grid = document.getElementById('history-grid');
                    grid.innerHTML = '';
                    if (history.length === 0) {
                        grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;padding:2rem 0;">📂 No past analyses found.</div>';
                        return;
                    }
                    history.forEach(item => {
                        const card = document.createElement('div');
                        card.className = 'history-card glass-card';
                        card.onclick = () => showReport(item);
                        const date = new Date(item.timestamp).toLocaleDateString();
                        const icon = item.file_type.startsWith('image/') ? '🖼️' : '📄';
                        
                        card.innerHTML = `
                            <div class="history-card-header">
                                <span class="history-card-name">${icon} ${item.filename}</span>
                                <button class="history-card-btn-delete" onclick="deleteHistory(event, ${item.id})">🗑️</button>
                            </div>
                            <div style="font-size:0.9rem;color:var(--accent-color);font-weight:600;">${item.analysis_type}</div>
                            <div class="history-card-date">${date}</div>
                        `;
                        grid.appendChild(card);
                    });
                }
                
                async function deleteHistory(e, id) {
                    e.stopPropagation();
                    if (!confirm("Delete report?")) return;
                    try {
                        const res = await fetch(`?action=delete_analysis&id=${id}`);
                        const data = await res.json();
                        if (data.success) {
                            loadAnalysisHistory();
                        }
                    } catch (err) {
                        alert(err.message);
                    }
                }
                
                function showReport(item) {
                    document.getElementById('empty-state-report').style.display = 'none';
                    const content = document.getElementById('report-content');
                    content.style.display = 'block';
                    document.getElementById('report-file-info').innerText = item.filename;
                    document.getElementById('report-file-info').setAttribute('data-id', item.id);
                    
                    let result = {};
                    try {
                        result = JSON.parse(item.analysis_result);
                    } catch (e) {
                        result = { status_badge: "Report", status_color: "yellow", diagnostic_details: item.analysis_result, action_items: [] };
                    }
                    
                    document.getElementById('report-title-text').innerText = item.analysis_type;
                    const badge = document.getElementById('report-badge-status');
                    badge.innerText = result.status_badge;
                    badge.className = "report-badge badge-" + result.status_color;
                    
                    document.getElementById('report-body-text').innerHTML = formatMarkdown(result.diagnostic_details);
                    
                    const checklist = document.getElementById('report-checklist');
                    checklist.innerHTML = '';
                    if (result.action_items && result.action_items.length > 0) {
                        result.action_items.forEach((act, idx) => {
                            const div = document.createElement('div');
                            div.className = 'checklist-item';
                            div.innerHTML = `<input type="checkbox" id="c-${idx}" onchange="toggleCheck(this)"><label for="c-${idx}" style="cursor:pointer;flex-grow:1;">${act}</label>`;
                            checklist.appendChild(div);
                        });
                    }
                }
                
                function toggleCheck(cb) {
                    cb.closest('.checklist-item').classList.toggle('checked', cb.checked);
                }
                
                function formatMarkdown(text) {
                    if (!text) return '';
                    let html = text.replace(/</g, '&lt;').replace(/>/g, '&gt;');
                    html = html.replace(/&lt;pre&gt;/g, '<pre>').replace(/&lt;\\/pre&gt;/g, '</pre>');
                    html = html.replace(/^### (.*?)$/gm, '<h3>$1</h3>');
                    html = html.replace(/^## (.*?)$/gm, '<h2>$1</h2>');
                    html = html.replace(/^# (.*?)$/gm, '<h1>$1</h1>');
                    html = html.replace(/\\*\\*(.*?)\\*\\*/g, '<strong>$1</strong>');
                    html = html.replace(/^\\s*[\\-\\*]\\s+(.*?)$/gm, '<li>$1</li>');
                    html = html.replace(/(<li>.*?<\\/li>)+/gs, '<ul>$&</ul>');
                    
                    let lines = html.split(/\n\n+/);
                    html = lines.map(line => {
                        let trimmed = line.trim();
                        if (trimmed.startsWith('<h') || trimmed.startsWith('<ul') || trimmed.startsWith('<li') || trimmed.startsWith('<table')) return trimmed;
                        return '<p>' + trimmed.replace(/\n/g, '<br>') + '</p>';
                    }).join('\n');
                    
                    let tableRegex = /\\|(.+)\\|[\\r\\n]+\\|[\\s\\-\\|]+[\\r\\n]+((?:\\|.+|[\\r\\n]+)*)/g;
                    html = html.replace(tableRegex, function(match, header, rows) {
                        let head = header.split('|').map(c => c.trim()).filter(c => c);
                        let th = '<tr>' + head.map(c => '<th>' + c + '</th>').join('') + '</tr>';
                        let rLines = rows.split('\n').filter(r => r.trim());
                        let trs = rLines.map(r => {
                            let cols = r.split('|').map(c => c.trim()).filter(c => c);
                            if (cols.length === 0) return '';
                            return '<tr>' + cols.map(c => '<td>' + c + '</td>').join('') + '</tr>';
                        }).join('');
                        return '<table><thead>' + th + '</thead><tbody>' + trs + '</tbody></table>';
                    });
                    
                    return html;
                }
                
                async function submitAnalysis(e) {
                    e.preventDefault();
                    const form = document.getElementById('analyzer-form');
                    const uploader = document.getElementById('file-uploader');
                    if (!uploader.files[0]) return;
                    
                    document.getElementById('empty-state-report').style.display = 'none';
                    document.getElementById('report-content').style.display = 'none';
                    document.getElementById('loading-state-report').style.display = 'flex';
                    
                    const pBar = document.getElementById('analyzer-progress-bar');
                    pBar.style.width = '0%';
                    
                    let prog = 0;
                    const interval = setInterval(() => {
                        prog = Math.min(prog + 15, 90);
                        pBar.style.width = prog + '%';
                    }, 800);
                    
                    const fd = new FormData(form);
                    try {
                        const res = await fetch('?action=analyze', { method: 'POST', body: fd });
                        const data = await res.json();
                        clearInterval(interval);
                        pBar.style.width = '100%';
                        setTimeout(() => {
                            document.getElementById('loading-state-report').style.display = 'none';
                            if (data.success) {
                                showReport(data.analysis);
                                loadAnalysisHistory();
                                form.reset();
                            } else {
                                alert("Failed: " + data.error);
                            }
                        }, 500);
                    } catch (err) {
                        clearInterval(interval);
                        document.getElementById('loading-state-report').style.display = 'none';
                        alert(err.message);
                    }
                }
            </script>
            <?php
        } elseif ($page === 'about') {
            // About page
            ?>
            <style>
                .about-container { max-width: 800px; margin: 0 auto; display: flex; flex-direction: column; gap: 2.5rem; }
                .profile-card { padding: 2.5rem; text-align: center; display: flex; flex-direction: column; align-items: center; gap: 1.25rem; }
                .profile-avatar { font-size: 4rem; background: rgba(82, 183, 136, 0.1); width: 100px; height: 100px; display: flex; align-items: center; justify-content: center; border-radius: 50%; border: 2px solid var(--accent-color); }
                .profile-name { font-size: 1.8rem; font-weight: 700; }
            </style>
            <div class="about-container">
                <div class="profile-card glass-card">
                    <div class="profile-avatar">👨‍💻</div>
                    <div>
                        <h3 class="profile-name">Divyanshi Dixit</h3>
                    </div>
                </div>
                
                <div class="glass-card" style="display: flex; flex-direction: column; gap: 1.25rem;">
                    <h3 style="color: var(--accent-color); border-bottom: 1px solid rgba(82, 183, 136, 0.15); padding-bottom: 0.5rem; display: flex; align-items: center; gap: 0.5rem;">
                        ❔ Help Center
                    </h3>
                    <p style="color: var(--text-muted); font-size: 0.95rem; line-height: 1.6; margin: 0;">
                        Welcome to the AgiAI Help Center. For support, system administration questions, or inquiries, please contact the administrator.
                    </p>
                    <div style="margin-top: 0.5rem; display: flex; flex-direction: column; gap: 0.6rem; font-size: 0.95rem;">
                        <div>📧 Support Email: <strong style="color: #fff;">support@agiaifarm.com</strong></div>
                        <div>⏱️ Response Time: <strong style="color: #fff;">Within 24 Hours</strong></div>
                    </div>
                </div>
            </div>
            <?php
        } else {
            // Home page (Landing page)
            ?>
            <style>
                .hero { text-align: center; padding: 5rem 1rem 3rem 1rem; max-width: 800px; margin: 0 auto; }
                .hero h1 { font-size: 3rem; line-height: 1.2; margin-bottom: 1.5rem; background: linear-gradient(135deg, #ffffff 0%, var(--accent-color) 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
                .hero-subtitle { font-size: 1.2rem; color: var(--text-muted); line-height: 1.6; margin-bottom: 2rem; }
                
                .counters-section { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1.5rem; margin: 3rem 0; }
                .counter-card { text-align: center; padding: 2.5rem 1.5rem; }
                .counter-val { font-size: 3rem; font-weight: 800; color: var(--accent-color); margin-bottom: 0.5rem; }
                .counter-label { font-size: 1.1rem; font-weight: 500; color: var(--text-muted); }
                
                .features-section { margin: 5rem 0 3rem 0; }
                .section-header { text-align: center; margin-bottom: 3rem; }
                .section-header h2 { font-size: 2.2rem; margin-bottom: 1rem; }
                .section-header p { color: var(--text-muted); font-size: 1.1rem; }
                .features-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 2rem; }
                .feature-card { padding: 2rem 1.5rem; display: flex; flex-direction: column; gap: 1rem; }
                .feature-icon { font-size: 2.5rem; }
                .feature-title { font-size: 1.25rem; font-weight: 700; }
                .feature-desc { font-size: 0.95rem; color: var(--text-muted); line-height: 1.5; }
            </style>
            
            <div class="hero">
                <h1 id="typewriter-text" style="min-height: 7.5rem;"></h1>
                <p class="hero-subtitle">Optimize agricultural strategies, mitigate weather risks, and maximize profitability using cooperative AI agents, or upload data/images for custom farm diagnostics.</p>
                <div style="display: flex; gap: 1rem; justify-content: center; flex-wrap: wrap; margin-top: 1rem;">
                    <a href="?page=dashboard" class="btn btn-primary" style="font-size: 1.1rem; padding: 0.9rem 2.2rem;">Launch Simulation &rarr;</a>
                    <a href="?page=analyzer" class="btn" style="font-size: 1.1rem; padding: 0.9rem 2.2rem; background: rgba(82, 183, 136, 0.12); color: var(--accent-color); border: 1px solid rgba(82, 183, 136, 0.35);">Upload & Analyze Farm &rarr;</a>
                </div>
            </div>
            
            <section class="counters-section">
                <div class="counter-card glass-card">
                    <div class="counter-val" id="counter-agents">4</div>
                    <div class="counter-label">🤖 AI Agents Cooperating</div>
                </div>
                <div class="counter-card glass-card">
                    <div class="counter-val" id="counter-days">5</div>
                    <div class="counter-label">📅 Days Logged Simulation</div>
                </div>
                <div class="counter-card glass-card">
                    <div class="counter-val" id="counter-profit">₹250,000</div>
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
            </script>
            <?php
        }
        ?>
    </div>
    
    <footer>
        &copy; 2026 AgiAI Multi-Agent Farming System • Built with PHP & Gemini AI
    </footer>
    
    <script>
        document.getElementById('hamburger-btn').addEventListener('click', function() {
            this.classList.toggle('active');
            document.getElementById('nav-menu').classList.toggle('active');
        });
    </script>
</body>
</html>
