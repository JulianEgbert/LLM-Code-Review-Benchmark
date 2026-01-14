import json
import logging
from typing import Any, Dict, List, Optional

import requests
from requests.exceptions import ConnectionError, RequestException, Timeout


DEFAULT_MODEL = "gpt-4o-mini"


class LLMClient:
    """
    A utility client for sending requests to an LLM via an AI proxy.

    This client handles communication with a local AI proxy running at http://localhost:3030
    and provides methods for sending chat completion requests and managing responses.
    """

    def __init__(self, base_url: str = "http://localhost:3030", timeout: int = 60):
        """
        Initialize the LLM client.

        Args:
            base_url: The base URL of the AI proxy (default: http://localhost:3030)
            timeout: Request timeout in seconds (default: 60)
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.logger = logging.getLogger(__name__)

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: str = DEFAULT_MODEL,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> Optional[str]:
        """
        Send a chat completion request to the LLM via the AI proxy.

        Args:
            messages: List of message objects with 'role' and 'content' keys
            model: The model to use
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate (optional)
            **kwargs: Additional parameters to pass to the API

        Returns:
            The response content from the LLM, or None if the request failed
        """
        endpoint = f"{self.base_url}/v1/chat/completions"

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            **kwargs,
        }

        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        try:
            response = self._make_request("POST", endpoint, json_data=payload)
            # An error occurred during the request
            if response is None:
                self.logger.error(f"Error for model '{model}'.")
                return None

            if response and "choices" in response and len(response["choices"]) > 0:
                return response["choices"][0]["message"]["content"]
            else:
                self.logger.error("Invalid response format from LLM API")
                self.logger.error(f"Response content: {response}")
                return None

        except Exception as e:
            self.logger.error(f"Error in chat completion: {str(e)}")
            return None

    def simple_completion(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        system_message: Optional[str] = None,
    ) -> Optional[str]:
        """
        Send a simple text completion request to the LLM.

        Args:
            prompt: The user prompt
            model: The model to use
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate (optional)
            system_message: Optional system message to set context

        Returns:
            The response content from the LLM, or None if the request failed
        """
        messages = []

        if system_message:
            messages.append({"role": "system", "content": system_message})

        messages.append({"role": "user", "content": prompt})

        return self.chat_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def compare_texts(
        self,
        text1: str,
        text2: str,
        context: Optional[str] = None,
        model: str = DEFAULT_MODEL,
    ) -> bool:
        """
        Use the LLM to semantically compare two texts.

        Args:
            text1: First text to compare
            text2: Second text to compare
            context: Optional context for the comparison
            model: The model to use for comparison

        Returns:
            True if the texts are semantically similar, False otherwise
        """
        system_message = (
            "You are a text comparison expert. Compare the meaning of two different review comments "
            "and determine if they convey the same information or intent about and identified issue in the code. "
            "Respond with only 'true' if they are related about the same issue, or 'false' if they are not."
        )

        prompt = f"Text 1: {text1}\n\nText 2: {text2}"

        if context:
            prompt = f"Context: {context}\n\n{prompt}"

        response = self.simple_completion(
            prompt=prompt,
            system_message=system_message,
            model=model,
            temperature=0.1,  # Low temperature for consistent comparison
        )

        if response:
            if response.strip().lower() in ["true", "false"]:
                return response.strip().lower() == "true"
            self.logger.error(f"Unexpected response for text comparison: {response}")
            return False

        return False

    def _make_request(
        self,
        method: str,
        url: str,
        json_data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Make an HTTP request to the AI proxy.

        Args:
            method: HTTP method (GET, POST, etc.)
            url: Request URL
            json_data: JSON data for POST requests
            params: Query parameters

        Returns:
            Parsed JSON response or None if request failed
        """
        headers = {"Content-Type": "application/json", "Accept": "application/json"}

        try:
            self.logger.debug(f"Making {method} request to {url}")

            response = requests.request(
                method=method,
                url=url,
                json=json_data,
                params=params,
                headers=headers,
                timeout=self.timeout,
            )

            response.raise_for_status()

            try:
                return response.json()
            except json.JSONDecodeError as e:
                self.logger.error(f"Failed to parse JSON response: {str(e)}")
                return None

        except Timeout:
            self.logger.error(f"Request timeout after {self.timeout} seconds")
        except ConnectionError:
            self.logger.error(f"Failed to connect to AI proxy at {self.base_url}")
        except RequestException as e:
            self.logger.error(f"HTTP request failed: {str(e)}")
        except Exception as e:
            self.logger.error(f"Unexpected error: {str(e)}")

        return None

    def health_check(self, model: str = DEFAULT_MODEL) -> bool:
        """
        Check if the AI proxy is available and responding.

        Returns:
            True if the proxy is healthy, False otherwise
        """
        try:
            # Try a simple request to check connectivity
            test_response = self.simple_completion(prompt="Hello, what is 5+5?", max_tokens=15, temperature=0.1, model=model)
            print("Health check response:", test_response)
            return test_response is not None
        except Exception:
            return False


def main():
    llm_client = LLMClient()

    for model in ["gpt-4o-mini", "claude-sonnet-4-20250514", "gemini-2.5-flash"]:
        if llm_client.health_check(model=model):
            print(f"LLM Client is healthy and connected to the AI proxy for model {model}.")
        else:
            print(f"LLM Client failed to connect to the AI proxy for model {model}.")

if __name__ == "__main__":
    main()
