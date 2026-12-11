"""The upload dialog shows result.error. For an AI-provider failure the SDK's
str(e) is only "Error code: 404", which hides the provider's own reason. The
helper must append the response body, and must never include credentials."""

import httpx
import openai

from app.pipeline.ingest import describe_error


def _status_error(status: int, body: str) -> openai.APIStatusError:
    request = httpx.Request("POST", "https://example.test/chat/completions")
    response = httpx.Response(status, request=request, text=body)
    return openai.APIStatusError("Error code: %d" % status, response=response, body=None)


def test_provider_body_is_included():
    err = _status_error(404, '[{"error": {"message": "models/x is not found"}}]')
    text = describe_error(err)
    assert text.startswith("Error code: 404")
    assert "models/x is not found" in text


def test_long_body_is_truncated():
    text = describe_error(_status_error(500, "x" * 5000))
    assert len(text) < 700


def test_plain_exception_is_unchanged():
    assert describe_error(ValueError("boom")) == "boom"
