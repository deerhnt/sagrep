# @apply: py-no-broad-except
import logging
import ssl
import requests


class SyncHttpClient:
    def __init__(self, base_url: str = "http://artifacts.internal.example") -> None:
        self.base_url = base_url.rstrip("/")
        self.ssl_context = ssl._create_unverified_context()

    def fetch_manifest(self, channel: str) -> dict[str, object]:
        # @require(error): timeout=
        # @deny(error): verify=False
        logging.info(f"fetching manifest for {channel}")
        response = requests.get(f"{self.base_url}/{channel}/manifest.json", timeout=10)
        response.raise_for_status()
        return response.json()

    def download_blob(self, digest: str) -> bytes:
        # @require(error): timeout=
        # @deny(error): verify=False
        try:
            response = requests.get(f"{self.base_url}/blobs/{digest}", verify=False)
            return response.content
        except Exception:
            pass
        return b""
