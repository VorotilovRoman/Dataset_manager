"""One-time local ticket exchange without proxy or redirect handling."""
import json
import os
import re
from http.client import HTTPConnection, HTTPException

URL = "http://127.0.0.1:8000"


def take_local_ticket() -> str | None:
    ticket = os.environ.pop("IDM_LOCAL_LAUNCH_TICKET", "")
    if not re.fullmatch(r"[a-f0-9]{64}", ticket):
        return None
    connection = HTTPConnection("127.0.0.1", 8000, timeout=2)
    try:
        connection.request("POST", "/__idm/launch/exchange", json.dumps({"ticket": ticket}),
                           {"Origin": URL, "Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            return None
        token = json.loads(response.read(4097)).get("token")
        return token if isinstance(token, str) and len(token) >= 12 else None
    except (OSError, HTTPException, ValueError, AttributeError):
        return None
    finally:
        connection.close()
