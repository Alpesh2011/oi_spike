# Script to track option OI changes
# This script connects to the OpenAlgo API, fetches NFO option chain data for a specified underlying,
# calculates Open Interest (OI) changes over various intervals, and displays this information
# in live-updating tables in the console.

# --- API Credentials ---
API_KEY = "YOUR_API_KEY"  # Default placeholder if env var not found
API_SECRET = "YOUR_API_SECRET"  # Default placeholder if env var not found
OPENALGO_URL = "http://127.0.0.1:5000"  # Replace with your OpenAlgo API URL

# --- Trading Parameters ---
# -- NIFTY Parameters --
UNDERLYING_SYMBOL = "NIFTY"  # Underlying instrument (e.g., "NIFTY", "BANKNIFTY")
STRIKE_DIFFERENCE = 50  # Difference between consecutive strikes (50 for NIFTY, 100 for BANKNIFTY)
OPTIONS_COUNT = 2  # Number of ITM/OTM strikes to fetch on each side of ATM (e.g., 2 means 2 ITM, 1 ATM, 2 OTM = 5 levels total)
EXCHANGE_NFO_OPTIONS = "NFO"  # Exchange for NFO options contracts
EXCHANGE_LTP = "NSE"  # Exchange for fetching LTP of the underlying (e.g., NSE for NIFTY 50)

# --- Data Fetching Parameters ---
HISTORICAL_DATA_MINUTES = 40  # How many minutes of historical data to fetch for OI calculation
OI_CHANGE_INTERVALS_MIN = (10, 15, 30)  # Past intervals (in minutes) to calculate OI change from latest OI

# --- Display and Logging ---
REFRESH_INTERVAL_SECONDS = 60  # How often to refresh the data and tables (in seconds)
LOG_FILE_NAME = "oi_tracker.log"  # Name of the log file
FILE_LOG_LEVEL = "INFO"  # Logging level for the log file (DEBUG, INFO, WARNING, ERROR, CRITICAL)
PCT_CHANGE_THRESHOLDS = {  # Thresholds for highlighting OI % change (interval_in_min: percentage)
    10: 10.0,  # Highlight if 10-min % change > 10%
    15: 15.0,  # Highlight if 15-min % change > 15%
    30: 25.0  # Highlight if 30-min % change > 25%
}

# --- Alerting ---
SOUND_FILE_PATH = "path/to/your/alert/sound.wav"  # Path to the alert sound file
ALERT_THRESHOLD = 0.5 # 50% of cells color coded
