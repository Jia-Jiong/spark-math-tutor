"""OpenAI-compatible model endpoint client."""
import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class Endpoint:
    def __init__(self, url, model, token=None):
        self.url, self.model, self.token = url.rstrip("/"), model, token

    def call(self, messages, **settings):
        body = dict(model=self.model, messages=messages, **settings)
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = Request(
            self.url + "/chat/completions", json.dumps(body).encode(), headers
        )
        for attempt in range(5):
            try:
                with urlopen(request, timeout=600) as f:
                    response = json.load(f)
                break
            except (HTTPError, URLError, TimeoutError, ConnectionError) as error:
                if isinstance(error, HTTPError) and error.code not in (
                    408,
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    raise
                if attempt == 4:
                    raise
                retry = (
                    error.headers.get("Retry-After", "")
                    if isinstance(error, HTTPError)
                    else ""
                )
                time.sleep(float(retry) if retry.isdigit() else 2**attempt)
        choices = sorted(response["choices"], key=lambda v: v["index"])
        if [c["index"] for c in choices] != list(range(settings.get("n", 1))):
            raise ValueError("Incomplete model response")
        outputs = []
        for c in choices:
            value = c["message"]["content"]
            if not isinstance(value, str) or c["finish_reason"] not in (
                "stop",
                "length",
            ):
                raise ValueError("Missing generation or unexpected stop reason")
            outputs.append({"text": value, "finish": c["finish_reason"]})
        return outputs, response["model"]
