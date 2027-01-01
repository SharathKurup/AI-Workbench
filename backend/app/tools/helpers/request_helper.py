import requests
from constants import config
import certifi

class RequestTimeoutError(Exception):
    pass

class RequestConnectionError(Exception):
    pass

class RequestHTTPError(Exception):
    pass

class WeatherRequest:
    def __init__(self, city, days=1):
        self.city = city
        self.url = config.TOMORROW_BASE_URL
        self.params = {
            "location": self.city,
            "timesteps": "1h",
            "apikey": config.TOMORROW_API_KEY,
        }
        self.days = days

    def execute_request(self):
        try:
            headers = {
                "accept-encoding": "deflate, gzip, br",
                "accept": "application/json"
            }
            response = requests.get(self.url, params=self.params, headers=headers, verify=certifi.where())
            if response.status_code == 200:
                return response
            else:
                raise ValueError(f"Request failed with status code: {response.status_code}")
        except Exception as e:
            raise ValueError(f"Error executing request: {str(e)}")

class NewsRequest:
    def __init__(self, topic):
        self.topic = topic
        self.url = config.NEWS_API_BASE_URL
        self.params = {
            "qInTitle": self.topic,
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": 5,
            "apiKey": config.NEWS_API_KEY,
        }

    def execute_request(self):
        try:
            response = requests.get(self.url, params=self.params, timeout=10, verify=certifi.where())
            if response.status_code == 200:
                return response
            else:
                raise ValueError(f"Request failed with status code: {response.status_code}")
        except Exception as e:
            raise ValueError(f"Error executing request: {str(e)}")

class WebSearchRequest:
    def __init__(self, query, category="general", time_range=None):
        self.query = query
        self.url = config.SEARXNG
        self.params = {
            "q": self.query,
            "format": "json",
            "categories": category,
            "safesearch": 2,  # strict
        }
        if time_range:
            self.params["time_range"] = time_range  # day, month or year
        # News engines are slower to answer than general ones.
        self.timeout = 10 if category == "news" else 5

    def execute_request(self):
        try:
            response = requests.get(self.url, params=self.params, timeout=self.timeout, verify=certifi.where())
            response.raise_for_status()
            if response.status_code == 200:
                return response
            else:
                raise ValueError(f"Request failed with status code: {response.status_code}")
        except requests.exceptions.Timeout as e:
            raise RequestTimeoutError(f"Search timed out: {e}")
        except requests.exceptions.ConnectionError as e:
            raise RequestConnectionError(f"Connection failed: {e}")
        except requests.exceptions.HTTPError as e:
            raise RequestHTTPError(f"HTTP error: {e}")
        # except requests.exceptions.Timeout:
        #     # writelog(f"SearXNG request timed out for: {query}", "error")
        #     return "Search timed out. Please try again."
        # except requests.exceptions.ConnectionError:
        #     # writelog("SearXNG connection failed. Is it running?", "error")
        #     return "Search service unavailable."
        # except Exception as e:
        #     # writelog(f"Web search failed: {e}", "error")
        #     return f"Search error: {str(e)}"

class TTSRequest:
    def __init__(self, text):
        self.text = text
        self.url = config.TTS_URL

    def execute_request(self):
        try:
            timeout = max(30, len(self.text) // 20 * 4)
            response = requests.post(
                self.url,
                # json={"text": self.text, "voice": config.TTS_VOICE, "speed": 0.9},

                json = {
                    "text": self.text,
                    "voice": config.TTS_VOICE,
                    "output_format": "wav",
                    "split_text": True,
                    "chunk_size": 110,
                    "speed": 0.90,
                    "language": "en"
                },
                timeout=timeout,
                verify=certifi.where()
            )
            if response.status_code == 200 and response.headers.get("content-type") == "audio/wav":
                return response
            else:
                raise ValueError(f"TTS error: {response.status_code} - {response.text[:200]}")
        except Exception as e:
            raise ValueError(f"TTS request failed: {e}")