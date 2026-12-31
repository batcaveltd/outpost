"""The notification channel (R51): an HTTPS POST to the ntfy topic URL held in settings.

Chris installs the ntfy app and subscribes to the topic. `Notifier` is the seam tests stub:
they build an `NtfyNotifier` on an `httpx.Client` with a `MockTransport`.
"""

import base64
from typing import Protocol

import httpx

TIMEOUT_SECONDS = 10.0


class NotifierError(Exception):
    """The channel did not accept the notification."""


class NotifierUnreachable(NotifierError):
    """The channel gave no answer at all, so trying again later may work."""


class Notifier(Protocol):
    def post(self, topic_url: str, title: str, message: str) -> None:
        """Deliver one notification, or raise `NotifierError`."""
        ...


class NtfyNotifier:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=TIMEOUT_SECONDS)

    def post(self, topic_url: str, title: str, message: str) -> None:
        try:
            response = self.client.post(
                topic_url,
                content=message.encode(),
                # Header values must be Latin-1; ntfy reads RFC 2047 for anything else.
                headers={"Title": _header(title), "Tags": "outpost"},
            )
        except httpx.HTTPError as error:
            raise NotifierUnreachable(
                f"The notification channel could not be reached: {error}"
            ) from error
        if response.is_error:
            raise NotifierError(f"The notification channel answered {response.status_code}")


def _header(value: str) -> str:
    try:
        value.encode("latin-1")
    except UnicodeEncodeError:
        return f"=?UTF-8?B?{base64.b64encode(value.encode()).decode()}?="
    return value
