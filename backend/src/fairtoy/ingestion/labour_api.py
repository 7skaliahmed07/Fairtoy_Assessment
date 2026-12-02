import time
from pathlib import Path
from typing import Any

import httpx


def lookup_factory(
    address: str,
    api_url: str,
    timeout: float = 10.0,
    max_attempts: int = 3,
) -> dict[str, Any] | None:
    """Look up one factory without saving the response."""
    url = f"{api_url.rstrip('/')}/lookup"

    for attempt in range(max_attempts):
        try:
            response = httpx.get(
                url,
                params={"address": address},
                timeout=timeout,
            )

            if response.status_code == 404:
                return None

            if response.status_code == 429 or response.status_code >= 500:
                response.raise_for_status()

            response.raise_for_status()
            return response.json()

        except (httpx.TimeoutException, httpx.ConnectError):
            if attempt == max_attempts - 1:
                raise

        except httpx.HTTPStatusError as error:
            status = error.response.status_code

            if status != 429 and status < 500:
                raise

            if attempt == max_attempts - 1:
                raise

        time.sleep(min(2**attempt, 4))

    return None