"""Check the approved LiteLLM route with invalid dummy keys. Never print replies."""

import http.client
import json
import os
import secrets
import sys
from urllib.parse import urlsplit

LIMIT = 16384


def verify(base, model, message):
    url = urlsplit(base)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or not model.strip()
        or not message.strip()
    ):
        raise ValueError
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": "Synthetic admission check"}],
            "max_tokens": 1,
        }
    )
    for path, body in (("/chat/completions", payload), ("/models", None)):
        # Use a new invalid bearer for each route. Do not follow redirects or
        # accept a response containing eight consecutive key characters.
        token = "sk-" + secrets.token_hex(24)
        conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=10)
        try:
            conn.request(
                "POST" if body else "GET",
                url.path.rstrip("/") + path,
                body,
                {
                    "Authorization": "Bearer " + token,
                    "Content-Type": "application/json",
                },
            )
            response = conn.getresponse()
            raw = response.read(LIMIT + 1)
            if response.status != 401 or len(raw) > LIMIT:
                return False
            data = json.loads(raw)
            if data["error"]["message"] != message:
                return False
            fields = str(response.getheaders()) + response.reason + str(data) + str(raw)
            if any(
                token[i : i + 8] in fields.lower() for i in range(3, len(token) - 7)
            ):
                return False
        finally:
            conn.close()
    return True


if __name__ == "__main__":
    try:
        passed = verify(
            os.environ["SYSOPS_TEST_BASE"],
            os.environ["SYSOPS_TEST_MODEL"],
            os.environ.get("SYSOPS_TEST_ERROR", "Invalid API key"),
        )
    except (OSError, http.client.HTTPException, KeyError, TypeError, ValueError):
        passed = False
    if not passed:
        sys.exit("LiteLLM rejection check failed. Keep the gateway disabled.")
    print("Both LiteLLM routes rejected dummy keys with the reviewed message.")
