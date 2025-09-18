import os
import time
from dataclasses import dataclass
from typing import Optional
from kiteconnect import KiteConnect
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

@dataclass
class KiteCredentials:
    api_key: str
    api_secret: str
    access_token: Optional[str] = None
    request_token: Optional[str] = None

class KiteSessionManager:
    """Manages Kite session lifecycle.
    First run: put API key/secret and REQUEST_TOKEN (after manual login) then it fetches ACCESS_TOKEN.
    Later runs: store ACCESS_TOKEN in .env or sidecar file to skip manual step.
    """
    def __init__(self):
        self.creds = KiteCredentials(
            api_key=os.getenv('KITE_API_KEY',''),
            api_secret=os.getenv('KITE_API_SECRET',''),
            access_token=os.getenv('KITE_ACCESS_TOKEN') or None,
            request_token=os.getenv('KITE_REQUEST_TOKEN') or None,
        )
        if not self.creds.api_key or not self.creds.api_secret:
            raise RuntimeError("Missing KITE_API_KEY or KITE_API_SECRET in environment.")
        self.kite: Optional[KiteConnect] = None

    def connect(self):
        self.kite = KiteConnect(api_key=self.creds.api_key)
        if self.creds.access_token:
            self.kite.set_access_token(self.creds.access_token)
            logger.info("Using existing access token.")
            return self.kite
        if not self.creds.request_token:
            raise RuntimeError("No ACCESS_TOKEN set and no REQUEST_TOKEN provided. Do manual login to obtain request token.")
        logger.info("Generating new access token from request token...")
        data = self.kite.generate_session(self.creds.request_token, api_secret=self.creds.api_secret)
        self.creds.access_token = data['access_token']
        self.kite.set_access_token(self.creds.access_token)
        # Persist token for subsequent runs
        with open('.kite_access_token','w') as f:
            f.write(self.creds.access_token)
        logger.info("Access token acquired and stored in .kite_access_token (add to .env optionally).")
        return self.kite

    def ensure_connection(self):
        if self.kite is None:
            return self.connect()
        # (Optional) Add heartbeat or profile check
        return self.kite

    def load_saved_token(self):
        if self.creds.access_token:
            return
        if os.path.isfile('.kite_access_token'):
            token = open('.kite_access_token').read().strip()
            if token:
                self.creds.access_token = token
                logger.info("Loaded saved access token from file.")

__all__ = ["KiteSessionManager"]
