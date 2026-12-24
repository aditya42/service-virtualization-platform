"""Single-threaded checkout probe for the disposable virtual processor."""
import time

import httpx


class PaymentProbe:
    def __init__(self, client, api, clock=time.monotonic, sleep=time.sleep):
        self.client = client
        self.url = api + "/virtual/payment/authorize"
        self.clock = clock
        self.sleep = sleep
        self.open_until = None
        self.receipts = {}
        self.history = []

    def authorize(self, key):
        # A key represents one fixed checkout payload in this lab.
        if key in self.receipts:
            return self.receipts[key]
        probing = self.open_until is not None
        if probing and self.clock() < self.open_until:
            return "PENDING"

        limit = 1 if probing else 3
        for attempt in range(limit):
            delay = .1 * 2**attempt
            try:
                response = self.client.post(
                    self.url, params={"currency": "USD"}, json={"amount": 49.99},
                    headers={"X-Channel": "web", "X-SVP-Session": key, "Idempotency-Key": key},
                    timeout=httpx.Timeout(2, read=.5),
                )
            except httpx.TimeoutException:
                self.history.append("timeout")
            else:
                self.history.append(response.status_code)
                if response.status_code in (200, 402):
                    body = response.json()
                    status = "APPROVED" if response.status_code == 200 else "DECLINED"
                    if body.get("status") != status or (status == "APPROVED" and not body.get("authorizationCode")):
                        raise ValueError("Invalid processor decision")
                    self.open_until = None
                    self.receipts[key] = status
                    return status
                if response.status_code not in (502, 503, 504):
                    response.raise_for_status()
                    raise ValueError("Unexpected processor status")
                if response.headers.get("Retry-After") == "1":
                    delay = 1
            if attempt + 1 < limit:
                self.sleep(delay)
        self.open_until = self.clock() + 2
        return "PENDING"
