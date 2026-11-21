"""Notion API calls shared by nutrition-sync and car-log-sync. Plain stdlib, no retries except one wait on 429"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

NOTION_VERSION = "2025-09-03"


class HttpError(Exception):
    def __init__(self, status, body, headers=None):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.body = body
        self.headers = headers or {}

    @property
    def reason(self):
        """A short code for /status, never the whole answer"""
        error = self.body.get("error") if isinstance(self.body, dict) else None
        if isinstance(error, str):
            return error
        if isinstance(error, dict) and error.get("status"):
            return error["status"]
        return f"HTTP {self.status}"


def request_json(method, url, headers=None, body=None, form=None, timeout=30):
    headers = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            answer = json.loads(error.read() or b"{}")
        except ValueError:
            answer = {}
        raise HttpError(error.code, answer, dict(error.headers)) from None


def notion_query(base, token, source_id):
    headers = {"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION}
    url = f"{base}/v1/data_sources/{source_id}/query"
    results, cursor = [], None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        try:
            answer = request_json("POST", url, headers, body=body)
        except HttpError as error:
            if error.status != 429:
                raise
            # Notion allows about 3 requests a second; one wait is enough at 5 minutes between reads
            time.sleep(min(float(error.headers.get("Retry-After") or 1), 60))
            answer = request_json("POST", url, headers, body=body)
        if not isinstance(answer, dict) or not isinstance(answer.get("results", []), list):
            raise ValueError("Notion query answer is not a page list")
        results.extend(answer.get("results", []))
        if not answer.get("has_more"):
            return results
        cursor = answer.get("next_cursor")


class NotionWriter:
    """Writes pages to one data source"""

    def __init__(self, base, token, source_id):
        self.base = base
        self.headers = {"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION}
        self.source_id = source_id

    # Short and no retry, so HA's 30 s timeout never cuts off a write that still goes through
    def _send(self, method, path, body):
        return request_json(method, self.base + path, self.headers, body=body, timeout=10)

    def create(self, properties):
        body = {"parent": {"type": "data_source_id", "data_source_id": self.source_id}, "properties": properties}
        return self._send("POST", "/v1/pages", body)["id"]

    def update(self, page_id, properties):
        self._send("PATCH", f"/v1/pages/{urllib.parse.quote(page_id)}", {"properties": properties})

    def trash(self, page_id):
        self._send("PATCH", f"/v1/pages/{urllib.parse.quote(page_id)}", {"in_trash": True})
