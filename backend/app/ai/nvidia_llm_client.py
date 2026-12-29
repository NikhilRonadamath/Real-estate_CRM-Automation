"""NVIDIA Nemotron API client for buyer conversations.

Uses NVIDIA's OpenAI-compatible chat completions API at
https://integrate.api.nvidia.com/v1/chat/completions

Implements:
- Request timeouts
- Error handling
- Rate-limit handling (HTTP 429)
- Retry with exponential backoff for transient errors
- Safe logging without exposing API keys
"""

import json
import logging
import os
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import settings

logger = logging.getLogger(__name__)

# Transient HTTP status codes that warrant a retry.
RETRYABLE_STATUS_CODES = {429, 502, 503, 504}

# Maximum number of retry attempts for transient failures.
MAX_RETRIES = 3

# Base delay in seconds for exponential backoff.
BASE_BACKOFF_DELAY = 1.0

# Request timeout in seconds.
REQUEST_TIMEOUT = 30.0


def _mask_api_key(api_key: str) -> str:
    """Return a masked version of the API key for safe logging."""
    if not api_key or len(api_key) <= 8:
        return "****"
    return f"****{api_key[-4:]}"


T = TypeVar("T", bound=BaseModel)


def _call_nvidia_api(
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    response_format: dict | None = None,
) -> str:
    """Internal helper to call the NVIDIA Nemotron API.

    Implements retries with exponential backoff, timeout handling,
    and safe logging. Returns the raw response content string.
    """
    api_key = settings.NVIDIA_API_KEY
    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY is not configured.")

    base_url = settings.NVIDIA_API_BASE_URL.rstrip("/")
    model = settings.NVIDIA_CHAT_MODEL

    url = f"{base_url}/chat/completions"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload: dict = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }

    if response_format is not None:
        payload["response_format"] = response_format

    logger.info(
        "Calling NVIDIA Nemotron API (model=%s, base_url=%s, api_key=%s)",
        model,
        base_url,
        _mask_api_key(api_key),
    )

    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
                response = client.post(url, headers=headers, json=payload)

            if response.status_code == 200:
                data = response.json()
                choices = data.get("choices", [])
                if not choices:
                    raise RuntimeError("NVIDIA returned an empty response.")

                content = choices[0].get("message", {}).get("content", "")
                if not content:
                    raise RuntimeError("NVIDIA returned an empty message content.")

                return content.strip()

            # Retryable status codes: rate limit or server errors.
            if response.status_code in RETRYABLE_STATUS_CODES:
                if attempt < MAX_RETRIES:
                    delay = BASE_BACKOFF_DELAY * (2 ** attempt)
                    logger.warning(
                        "NVIDIA API returned %s. Retrying in %.1fs "
                        "(attempt %d/%d)...",
                        response.status_code,
                        delay,
                        attempt + 1,
                        MAX_RETRIES,
                    )
                    time.sleep(delay)
                    continue

                raise RuntimeError(
                    f"NVIDIA API failed after {MAX_RETRIES} retries "
                    f"(status {response.status_code})."
                )

            # Non-retryable client errors.
            error_body = ""
            try:
                error_body = response.json().get("error", {}).get("message", "")
            except (ValueError, AttributeError):
                pass

            raise RuntimeError(
                f"NVIDIA API request failed (status {response.status_code})"
                f"{': ' + error_body if error_body else ''}"
            )

        except httpx.TimeoutException as error:
            last_error = error
            if attempt < MAX_RETRIES:
                delay = BASE_BACKOFF_DELAY * (2 ** attempt)
                logger.warning(
                    "NVIDIA API request timed out. Retrying in %.1fs "
                    "(attempt %d/%d)...",
                    delay,
                    attempt + 1,
                    MAX_RETRIES,
                )
                time.sleep(delay)
                continue
            raise RuntimeError(
                f"NVIDIA API request timed out after {MAX_RETRIES} retries."
            ) from error

        except httpx.RequestException as error:
            last_error = error
            if attempt < MAX_RETRIES:
                delay = BASE_BACKOFF_DELAY * (2 ** attempt)
                logger.warning(
                    "NVIDIA API request error. Retrying in %.1fs "
                    "(attempt %d/%d)...",
                    delay,
                    attempt + 1,
                    MAX_RETRIES,
                )
                time.sleep(delay)
                continue
            raise RuntimeError(
                f"NVIDIA API request failed after {MAX_RETRIES} retries: {error}"
            ) from error

    raise RuntimeError(
        f"NVIDIA API request failed after {MAX_RETRIES} retries: {last_error}"
    )


def generate_nvidia_text_response(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.4,
    max_tokens: int = 500,
) -> str:
    """Generate a conversational response using NVIDIA Nemotron.

    Uses NVIDIA's OpenAI-compatible chat completions API with
    automatic retries and exponential backoff for transient errors.

    Args:
        system_prompt: System instructions for the model.
        user_prompt: User message / conversation context.
        temperature: Sampling temperature (0.0 to 1.0).
        max_tokens: Maximum tokens in the response.

    Returns:
        The assistant's response text.

    Raises:
        RuntimeError: If the NVIDIA API key is missing or all retries fail.
    """
    return _call_nvidia_api(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def generate_nvidia_structured_response(
    system_prompt: str,
    user_prompt: str,
    response_schema: type[T],
    temperature: float = 0.2,
    max_tokens: int = 800,
) -> T:
    """Generate and validate a structured response using NVIDIA Nemotron.

    Requests JSON output from the model, parses it, and validates
    against the provided Pydantic model. Handles malformed JSON
    by attempting JSON extraction from markdown code blocks.

    Args:
        system_prompt: System instructions for the model.
        user_prompt: User message / conversation context.
        response_schema: Pydantic model class for validation.
        temperature: Sampling temperature (0.0 to 1.0).
        max_tokens: Maximum tokens in the response.

    Returns:
        A validated instance of response_schema.

    Raises:
        RuntimeError: If the NVIDIA API key is missing, all retries fail,
            or the response cannot be parsed/validated.
    """
    response_format = {"type": "json_object"}

    raw_content = _call_nvidia_api(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        response_format=response_format,
    )

    # Parse JSON, handling potential markdown code fences.
    content_stripped = raw_content.strip()
    if content_stripped.startswith("```"):
        lines = content_stripped.split("\n")
        json_lines = []
        in_code = False
        for line in lines:
            if line.strip().startswith("```"):
                in_code = not in_code
                continue
            if in_code:
                json_lines.append(line)
        content_stripped = "\n".join(json_lines).strip()

    try:
        parsed_data = json.loads(content_stripped)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"NVIDIA returned invalid JSON: {error}"
        ) from error

    if not isinstance(parsed_data, dict):
        raise RuntimeError(
            "NVIDIA returned a non-object JSON response"
        )

    try:
        return response_schema.model_validate(parsed_data)
    except Exception as error:
        raise RuntimeError(
            f"NVIDIA response failed Pydantic validation: {error}"
        ) from error
