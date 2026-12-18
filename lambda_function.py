"""DraftCheck Lambda Function URL handler."""

import base64
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import secrets
from statistics import median

TABLE_NAME = os.environ.get("TABLE_NAME")
REPORT_ID = re.compile(r"[A-Za-z0-9_-]{24}")
LOCAL_REPORTS = {}
HEADERS = {
    "cache-control": "no-store",
    "referrer-policy": "no-referrer",
    "x-content-type-options": "nosniff",
}


@lru_cache
def table():
    import boto3

    return boto3.resource("dynamodb").Table(TABLE_NAME)


def response(status, body, content_type="application/json"):
    return {
        "statusCode": status,
        "headers": {**HEADERS, "content-type": content_type},
        "body": json.dumps(body, allow_nan=False) if content_type == "application/json" else body,
    }


def motion_trace(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 40:
        raise ValueError("Expected up to 40 samples per capture.")
    if any(
        value is not None and (
            type(value) not in (int, float) or not 0 <= value <= 1
        )
        for value in values
    ):
        raise ValueError("Motion samples must be numbers from 0 to 1 or null.")
    return values


def compare(before, after):
    samples = [[value for value in trace if value is not None] for trace in (before, after)]
    if any(len(valid) < 20 or len(valid) / len(trace) < 0.8
           for valid, trace in zip(samples, (before, after))):
        return {"verdict": "Retake", "ratio": None}

    # A median of the upper half reflects intermittent flutter without letting
    # one bright or noisy frame dominate. These thresholds are heuristic.
    levels = [median(sorted(valid)[len(valid) // 2:]) for valid in samples]
    baseline, retest = levels
    ratio = round(retest / baseline, 3) if baseline > 0 else None
    verdict = "No clear change"
    if baseline >= 0.008 and retest <= 0.60 * baseline and baseline - retest >= 0.006:
        verdict = "Less tissue movement in this retest"
    return {"verdict": verdict, "ratio": ratio}


def read_input(event):
    raw = event.get("body") or ""
    if len(raw) > 8192:
        raise ValueError("Capture payload is too large.")
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw, validate=True)
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Expected a capture object.")
    return motion_trace(data.get("before")), motion_trace(data.get("after"))


def create_report(event):
    try:
        before, after = read_input(event)
    except (ValueError, UnicodeError):
        return response(400, {"error": "Invalid capture. Record both samples again."})

    report = {**compare(before, after), "before": before, "after": after}
    if report["verdict"] == "Retake":
        return response(200, report)

    report.update(
        id=secrets.token_urlsafe(18),
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    if TABLE_NAME:
        item = json.loads(json.dumps(report), parse_float=Decimal)
        table().put_item(Item=item, ConditionExpression="attribute_not_exists(id)")
    else:
        LOCAL_REPORTS[report["id"]] = report
    return response(201, report)


def get_report(report_id):
    if not REPORT_ID.fullmatch(report_id):
        return response(404, {"error": "Report not found."})
    if TABLE_NAME:
        report = table().get_item(Key={"id": report_id}, ConsistentRead=True).get("Item")
        if report:
            # DynamoDB represents numeric attributes as Decimal.
            report = json.loads(json.dumps(report, default=float))
    else:
        report = LOCAL_REPORTS.get(report_id)
    return response(200, report) if report else response(404, {"error": "Report not found."})


def handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "/")
    if method == "POST" and path == "/compare":
        return create_report(event)
    if method == "GET" and path.startswith("/api/report/"):
        return get_report(path.removeprefix("/api/report/"))
    if method == "GET" and (path == "/" or re.fullmatch(r"/report/[\w-]{24}", path, re.ASCII)):
        html = Path(__file__).with_name("index.html").read_text(encoding="utf-8")
        return response(200, html, "text/html; charset=utf-8")
    return response(404, {"error": "Not found."})
