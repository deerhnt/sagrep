import subprocess
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

api = FastAPI()

# Vulnerable: wildcard CORS in FastAPI
api.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
)

# Safe: explicit allowed origins (nonmatching)
SAFE_ORIGINS = ["https://app.example.com"]


@api.get("/inspect")
def inspect_domain(domain: str) -> dict[str, str]:
    # Vulnerable: shell=True command injection and disabled TLS verification
    dns_out = subprocess.check_output(f"dig +short {domain}", shell=True, text=True)
    resp = requests.get(f"https://{domain}/meta", timeout=5, verify=False)
    return {"dns": dns_out, "status": str(resp.status_code)}


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
