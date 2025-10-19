import logging
import os
import sys
import time
from datetime import datetime, date, timedelta, timezone
from rich.console import Console, Group
from rich.table import Table
from rich.live import Live
from rich.text import Text
from rich.panel import Panel
import config
from openalgo_api import OpenAlgoAPI
import pygame

# --- Global Initializations ---
pygame.mixer.init()

logging.basicConfig(
    level=getattr(logging, config.FILE_LOG_LEVEL.upper(), logging.INFO),
    format='%(asctime)s - %(levelname)s - %(module)s - %(message)s',
    filename=config.LOG_FILE_NAME,
    filemode='a'
)

console = Console()
openalgo = OpenAlgoAPI(config.OPENALGO_URL, config.API_KEY)

def get_atm_strike(underlying_sym, exch_for_ltp, strike_diff):
    ltp = openalgo.get_ltp(underlying_sym, exch_for_ltp)
    if ltp is None:
        return None
    atm_strike = round(ltp / strike_diff) * strike_diff
    logging.debug(f"LTP for {underlying_sym}: {ltp}, Calculated ATM strike: {atm_strike}")
    return atm_strike

def get_nearest_weekly_expiry():
    expiry_dates_str = openalgo.get_expiry_dates(config.UNDERLYING_SYMBOL, config.EXCHANGE_NFO_OPTIONS, "options")
    if not expiry_dates_str:
        return None

    today = date.today()
    future_expiries = []
    for expiry_str in expiry_dates_str:
        expiry_date = datetime.strptime(expiry_str, "%d-%b-%y").date()
        if expiry_date >= today:
            future_expiries.append(expiry_date)

    if not future_expiries:
        logging.error(f"No future expiries found for {config.UNDERLYING_SYMBOL}.")
        return None

    return sorted(future_expiries)[0]

def get_relevant_option_details(atm_strike_val, expiry_dt, strike_diff_val, opt_count, underlying_prefix_str):
    relevant_options = {}
    if not expiry_dt or atm_strike_val is None:
        logging.error("Expiry date or ATM strike is None, cannot fetch option details.")
        return relevant_options

    expiry_str_for_search = expiry_dt.strftime("%d%b%y").upper()

    for i in range(-opt_count, opt_count + 1):
        current_strike = atm_strike_val + (i * strike_diff_val)

        # Search for CE and PE symbols
        ce_query = f"{underlying_prefix_str} {current_strike} CE"
        pe_query = f"{underlying_prefix_str} {current_strike} PE"

        ce_results = openalgo.search_symbol(ce_query, config.EXCHANGE_NFO_OPTIONS)
        pe_results = openalgo.search_symbol(pe_query, config.EXCHANGE_NFO_OPTIONS)

        ce_symbol = next((s['symbol'] for s in ce_results if expiry_str_for_search in s['symbol']), None)
        pe_symbol = next((s['symbol'] for s in pe_results if expiry_str_for_search in s['symbol']), None)

        key_suffix = "atm" if i == 0 else f"itm{-i}" if i < 0 else f"otm{i}"

        if ce_symbol:
            relevant_options[f"{key_suffix}_ce"] = {'tradingsymbol': ce_symbol, 'strike': current_strike}
        else:
            logging.warning(f"CE option not found for strike {current_strike}")

        if pe_symbol:
            relevant_options[f"{key_suffix}_pe"] = {'tradingsymbol': pe_symbol, 'strike': current_strike}
        else:
            logging.warning(f"PE option not found for strike {current_strike}")

    return relevant_options

def fetch_historical_oi_data(option_details_dict, minutes_of_data):
    historical_oi_store = {}
    to_date = datetime.now()
    from_date = to_date - timedelta(minutes=minutes_of_data)
    from_date_str = from_date.strftime("%Y-%m-%d %H:%M:%S")
    to_date_str = to_date.strftime("%Y-%m-%d %H:%M:%S")

    for option_key, details in option_details_dict.items():
        tradingsymbol = details.get('tradingsymbol')
        data = openalgo.get_historical_data(tradingsymbol, config.EXCHANGE_NFO_OPTIONS, "1m", from_date_str, to_date_str)
        # Convert timestamp to datetime objects
        for candle in data:
            candle['date'] = datetime.fromtimestamp(candle['timestamp'], tz=timezone.utc)
        historical_oi_store[option_key] = data

    return historical_oi_store

def find_oi_at_timestamp(historical_candles, target_time, latest_oi_and_time):
    if not historical_candles:
        return None
    for candle in reversed(historical_candles):
        candle_time = candle['date']
        if candle_time <= target_time:
            if latest_oi_and_time and candle_time > latest_oi_and_time[1]:
                continue
            return candle.get('oi')
    return None

def calculate_oi_differences(raw_historical_data_store, intervals_min):
    oi_differences_report = {}
    current_processing_time = datetime.now(timezone.utc)

    for option_key, candles_list in raw_historical_data_store.items():
        oi_differences_report[option_key] = {}

        latest_oi, latest_oi_timestamp = None, None
        if candles_list:
            latest_candle = candles_list[-1]
            latest_oi = latest_candle.get('oi')
            latest_oi_timestamp = latest_candle.get('date')

        oi_differences_report[option_key]['latest_oi'] = latest_oi
        oi_differences_report[option_key]['latest_oi_timestamp'] = latest_oi_timestamp

        if latest_oi is None:
            for interval in intervals_min:
                oi_differences_report[option_key][f'pct_diff_{interval}m'] = None
            continue

        for interval in intervals_min:
            target_past_time = current_processing_time - timedelta(minutes=interval)
            past_oi = find_oi_at_timestamp(candles_list, target_past_time, (latest_oi, latest_oi_timestamp))

            pct_oi_change = None
            if past_oi is not None and past_oi != 0:
                abs_oi_diff = latest_oi - past_oi
                pct_oi_change = (abs_oi_diff / past_oi) * 100

            oi_differences_report[option_key][f'pct_diff_{interval}m'] = pct_oi_change

    return oi_differences_report

def _get_key_suffix(index_from_atm):
    if index_from_atm == 0:
        return "atm"
    elif index_from_atm < 0:
        return f"itm{-index_from_atm}"
    else:
        return f"otm{index_from_atm}"

def generate_options_tables(oi_report, contract_details, current_atm_strike, strike_step, num_strikes_each_side, change_intervals_list):
    if current_atm_strike is None:
        return Panel("[bold red]ATM Strike could not be determined.[/bold red]", title="Error", border_style="red")

    time_now_str = datetime.now().strftime('%H:%M:%S')

    call_table = Table(title=f"CALL Options OI ({config.UNDERLYING_SYMBOL} - ATM: {int(current_atm_strike)}) @ {time_now_str}", show_lines=True, expand=True)
    put_table = Table(title=f"PUT Options OI ({config.UNDERLYING_SYMBOL} - ATM: {int(current_atm_strike)}) @ {time_now_str}", show_lines=True, expand=True)

    cols = ["Strike", "Symbol", "Latest OI"] + [f"{interval}m %Chg" for interval in change_intervals_list]

    for col_name in cols:
        call_table.add_column(col_name, justify="right")
        put_table.add_column(col_name, justify="right")

    total_call_threshold_breached = 0
    total_put_threshold_breached = 0
    total_cells = len(change_intervals_list) * (2 * num_strikes_each_side + 1)

    for i in range(-num_strikes_each_side, num_strikes_each_side + 1):
        strike_val = current_atm_strike + (i * strike_step)
        key_suffix = _get_key_suffix(i)

        # Call Option Row
        option_key_ce = f"{key_suffix}_ce"
        ce_data = oi_report.get(option_key_ce, {})
        ce_contract = contract_details.get(option_key_ce, {})
        ce_latest_oi = ce_data.get('latest_oi')
        ce_row_data = [
            Text(str(int(strike_val)), style="cyan" if i == 0 else "green" if i < 0 else "red"),
            ce_contract.get('tradingsymbol', 'N/A'),
            f"{ce_latest_oi:,}" if ce_latest_oi is not None else "N/A",
        ]
        for interval in change_intervals_list:
            pct_oi_change = ce_data.get(f'pct_diff_{interval}m')
            formatted_pct_str = f"{pct_oi_change:+.2f}%" if pct_oi_change is not None else "N/A"
            cell_text = Text(formatted_pct_str)
            if pct_oi_change is not None and abs(pct_oi_change) > config.PCT_CHANGE_THRESHOLDS.get(interval, float('inf')):
                cell_text.stylize("bold red")
                total_call_threshold_breached += 1
            ce_row_data.append(cell_text)
        call_table.add_row(*ce_row_data)

        # Put Option Row
        option_key_pe = f"{key_suffix}_pe"
        pe_data = oi_report.get(option_key_pe, {})
        pe_contract = contract_details.get(option_key_pe, {})
        pe_latest_oi = pe_data.get('latest_oi')
        pe_row_data = [
            Text(str(int(strike_val)), style="cyan" if i == 0 else "red" if i < 0 else "green"),
            pe_contract.get('tradingsymbol', 'N/A'),
            f"{pe_latest_oi:,}" if pe_latest_oi is not None else "N/A",
        ]
        for interval in change_intervals_list:
            pct_oi_change = pe_data.get(f'pct_diff_{interval}m')
            formatted_pct_str = f"{pct_oi_change:+.2f}%" if pct_oi_change is not None else "N/A"
            cell_text = Text(formatted_pct_str)
            if pct_oi_change is not None and abs(pct_oi_change) > config.PCT_CHANGE_THRESHOLDS.get(interval, float('inf')):
                cell_text.stylize("bold red")
                total_put_threshold_breached += 1
            pe_row_data.append(cell_text)
        put_table.add_row(*pe_row_data)

    if (total_call_threshold_breached + total_put_threshold_breached) / (2 * total_cells) > config.ALERT_THRESHOLD:
        play_alert_sound()
        logging.info("Alert condition met.")

    return Group(call_table, put_table)

def play_alert_sound():
    try:
        if os.path.exists(config.SOUND_FILE_PATH):
            pygame.mixer.music.load(config.SOUND_FILE_PATH)
            pygame.mixer.music.play()
        else:
            print("\a")
            logging.warning(f"Sound file not found at {config.SOUND_FILE_PATH}. Using ASCII bell.")
    except Exception as e:
        print("\a")
        logging.error(f"Error playing sound: {e}. Using ASCII bell.", exc_info=True)

def run_analysis_iteration(nearest_exp_date):
    try:
        current_atm_strike = get_atm_strike(config.UNDERLYING_SYMBOL, config.EXCHANGE_LTP, config.STRIKE_DIFFERENCE)
        if not current_atm_strike:
            return Panel("[bold red]Error: Could not determine ATM strike.[/bold red]", title="Update Error")

        option_contract_details = get_relevant_option_details(
            current_atm_strike, nearest_exp_date, config.STRIKE_DIFFERENCE, config.OPTIONS_COUNT, config.UNDERLYING_SYMBOL
        )

        raw_historical_oi_data = fetch_historical_oi_data(option_contract_details, config.HISTORICAL_DATA_MINUTES)

        oi_change_data = calculate_oi_differences(raw_historical_oi_data, config.OI_CHANGE_INTERVALS_MIN)

        table_group = generate_options_tables(
            oi_change_data, option_contract_details, current_atm_strike,
            config.STRIKE_DIFFERENCE, config.OPTIONS_COUNT, config.OI_CHANGE_INTERVALS_MIN
        )
        return table_group

    except Exception as e:
        logging.error(f"Exception during analysis iteration: {e}", exc_info=True)
        return Panel(f"[bold red]An error occurred: {e}. Check logs.[/bold red]", title="Update Error")

def main():
    console.print("[bold blue]Starting OI Tracker Script[/bold blue]")

    nearest_exp_date = get_nearest_weekly_expiry()
    if not nearest_exp_date:
        console.print("[bold red]Could not determine nearest weekly expiry. Exiting.[/bold red]")
        sys.exit(1)

    console.print(f"Tracking options for expiry: [bold magenta]{nearest_exp_date.strftime('%d-%b-%Y')}[/bold magenta]")

    with Live(console=console, refresh_per_second=10, auto_refresh=False) as live:
        while True:
            display_content = run_analysis_iteration(nearest_exp_date)
            live.update(display_content, refresh=True)
            time.sleep(config.REFRESH_INTERVAL_SECONDS)
