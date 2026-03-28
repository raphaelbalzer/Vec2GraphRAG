from typing import List, Set
import requests
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import threading

class ArticleFinder:
    """Class to find articles from Wikimedia Enterprise API based on search terms."""
    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self._access_token = None
        self._token_expires_at = 0
        self._lock = threading.Lock()
        retry_strategy = Retry(
            total=5, # total number of retries for each article
            backoff_factor=1, # waits 1s, 2s, 4s, etc. between retries
            status_forcelist=[429, 500, 502, 503, 504], # Retry on these errors
            allowed_methods=["POST"]
        )
        self.session = requests.Session()
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("https://", adapter)

    def find_articles(self, article_names: Set[str]) -> List[str]:
        """
        Finds articles from Wikimedia Enterprise API based on the provided article names.

        Args:
            article_names (Set[str]): A set of article names to search for.
        
        Returns:
            List[Dict]: A list of articles retrieved from the API.
        """
        articles = []
        max_workers = 8
        print(f"Starte Download von {len(article_names)} Artikeln mit {max_workers} Threads...")

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
                # create a mapping of future to article name
                future_to_article = {executor.submit(self._download_single_article, name): name for name in article_names}
                for i, future in enumerate(as_completed(future_to_article)):
                    article_name = future_to_article[future]
                    try:
                        result = future.result()
                        if result:
                            articles.append(result)
                        if (i + 1) % 5 == 0 or (i + 1) == len(article_names):
                            print(f"Fortschritt: {i+1}/{len(article_names)} fertig.")
                    except Exception as e:
                        print(f"Fehler bei Artikel '{article_name}': {e}")

        return articles
    
    def _download_single_article(self, article_name):
        """Helper function to download a single article from the Wikimedia Enterprise API."""
        api_url = f"https://api.enterprise.wikimedia.com/v2/articles/{article_name}"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json"
        }
        payload = {
            "filters": [{"field": "is_part_of.identifier", "value": "dewiki"}],
            "fields": ["name", "url", "article_body"]
        }
        
        response = self.session.post(api_url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        data = response.json()

        return data[0] if data else None

    def authenticate(self):
        """Authenticates with the Wikimedia Enterprise API and retrieves an access token."""
        auth_url = "https://auth.enterprise.wikimedia.com/v1/login"

        payload = {
            "username": self.username,
            "password": self.password
        }
        headers = {
            "Content-Type": "application/json"
        }

        try:
            response = self.session.post(auth_url, headers=headers, json=payload)
            response.raise_for_status()
            auth_data = response.json()

            if 'access_token' in auth_data:
                print("\nSUCCESS: Access Token wurde erfolgreich empfangen.")
                # access token will expire in 24h (86400 seconds)
                # we deduct 5 minutes (300 seconds) to be safe
                self._token_expires_at = time.time() + 86400 - 300
                self._access_token = auth_data['access_token']
            
        except requests.exceptions.HTTPError as errh:
            print(f"\nHTTP Error: {errh}")
            try:
                print(f"API Fehlerdetails: {response.json()}")
            except:
                pass
        except requests.exceptions.RequestException as err:
            print(f"\nEin unerwarteter Fehler ist aufgetreten: {err}")
            self._access_token = None

    @property
    def access_token(self):
        """
        Returns the access token, authenticating if necessary.
        
        Returns:
            str: The access token.
        """
        if self._access_token is None or time.time() > self._token_expires_at:
            with self._lock:
                if self._access_token is None or time.time() > self._token_expires_at:
                    self.authenticate()
        return self._access_token
