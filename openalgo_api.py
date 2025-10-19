import requests
import logging
from datetime import datetime, timedelta

class OpenAlgoAPI:
    """
    A wrapper class for the OpenAlgo API.
    """

    def __init__(self, base_url, api_key):
        """
        Initializes the OpenAlgoAPI object.

        Args:
            base_url (str): The base URL of the OpenAlgo API.
            api_key (str): The API key for authentication.
        """
        self.base_url = base_url
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})

    def get_historical_data(self, symbol, exchange, interval, start_date, end_date):
        """
        Fetches historical data from the OpenAlgo API.

        Args:
            symbol (str): The trading symbol.
            exchange (str): The exchange code.
            interval (str): The candle interval.
            start_date (str): The start date in YYYY-MM-DD format.
            end_date (str): The end date in YYYY-MM-DD format.

        Returns:
            list: A list of historical data points, or an empty list if an error occurs.
        """
        url = f"{self.base_url}/api/v1/history"
        payload = {
            "apikey": self.api_key,
            "symbol": symbol,
            "exchange": exchange,
            "interval": interval,
            "start_date": start_date,
            "end_date": end_date,
        }
        try:
            response = self.session.post(url, json=payload)
            response.raise_for_status()  # Raise an exception for bad status codes
            data = response.json()
            if data.get("status") == "success":
                return data.get("data", [])
            else:
                logging.error(f"Error from OpenAlgo API: {data.get('message')}")
                return []
        except requests.exceptions.RequestException as e:
            logging.error(f"Error fetching historical data for {symbol}: {e}", exc_info=True)
            return []

    def get_ltp(self, symbol, exchange):
        """
        Fetches the Last Traded Price (LTP) for a given symbol.

        Args:
            symbol (str): The trading symbol.
            exchange (str): The exchange for the symbol.

        Returns:
            float: The last traded price, or None if an error occurs.
        """
        url = f"{self.base_url}/api/v1/quotes"
        payload = {
            "apikey": self.api_key,
            "symbol": symbol,
            "exchange": exchange
        }
        try:
            response = self.session.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            if data.get("status") == "success" and "data" in data and data["data"]:
                return data["data"][0].get("ltp")
            else:
                logging.error(f"LTP data not found or incomplete for {symbol}. Response: {data}")
                return None
        except requests.exceptions.RequestException as e:
            logging.error(f"Error fetching LTP for {symbol}: {e}", exc_info=True)
            return None

    def get_expiry_dates(self, symbol, exchange, instrument_type):
        """
        Fetches expiry dates for a given symbol.

        Args:
            symbol (str): The underlying symbol.
            exchange (str): The exchange code.
            instrument_type (str): "futures" or "options".

        Returns:
            list: A list of expiry dates, or an empty list if an error occurs.
        """
        url = f"{self.base_url}/api/v1/expiry"
        payload = {
            "apikey": self.api_key,
            "symbol": symbol,
            "exchange": exchange,
            "instrumenttype": instrument_type,
        }
        try:
            response = self.session.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            if data.get("status") == "success":
                return data.get("data", [])
            else:
                logging.error(f"Error from OpenAlgo API: {data.get('message')}")
                return []
        except requests.exceptions.RequestException as e:
            logging.error(f"Error fetching expiry dates for {symbol}: {e}", exc_info=True)
            return []

    def search_symbol(self, query, exchange):
        """
        Searches for a symbol using the OpenAlgo API.

        Args:
            query (str): The search query.
            exchange (str): The exchange to search in.

        Returns:
            list: A list of matching symbols, or an empty list if an error occurs.
        """
        url = f"{self.base_url}/api/v1/search"
        payload = {
            "apikey": self.api_key,
            "query": query,
            "exchange": exchange,
        }
        try:
            response = self.session.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            if data.get("status") == "success":
                return data.get("data", [])
            else:
                logging.error(f"Error from OpenAlgo API: {data.get('message')}")
                return []
        except requests.exceptions.RequestException as e:
            logging.error(f"Error searching for symbol {query}: {e}", exc_info=True)
            return []
