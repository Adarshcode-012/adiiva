"""Short-lived bearer capabilities scoped to a single random reader ID."""

import hashlib
import hmac
import time
from collections import OrderedDict
from threading import Lock
from uuid import UUID, uuid4

from fastapi import HTTPException


class Access:
    def __init__(self, secret):
        self.key = secret.encode()
        self.windows = OrderedDict()
        self.lock = Lock()

    def limit(self, key, maximum):
        bucket = int(time.monotonic() // 60)
        with self.lock:
            last, n = self.windows.pop(key, (bucket, 0))
            n = n + 1 if last == bucket else 1
            self.windows[key] = (bucket, n)
            if len(self.windows) > 20000:
                self.windows.popitem(last=False)
        if n > maximum:
            raise HTTPException(429, "Slow down", headers={"Retry-After": "60"})

    def sign(self, text):
        return hmac.new(self.key, ("reader:" + text).encode(), hashlib.sha256).hexdigest()

    def issue(self):
        reader = uuid4()
        body = f"{reader}.{int(time.time()) + 86400}"
        return {"reader_id": reader, "token": body + "." + self.sign(body)}

    def verify(self, value, reader=None):
        try:
            body, mac = (value or "").rsplit(".", 1)
            handle, expiry = body.split(".")
            if (
                not hmac.compare_digest(mac.encode(), self.sign(body).encode())
                or int(expiry) <= time.time()
            ):
                raise ValueError
            key = UUID(handle)
        except ValueError:
            raise HTTPException(401, "Reader session required") from None
        if reader and key != reader:
            raise HTTPException(403, "Wrong reader")
        self.limit(key, 240)
        return key
