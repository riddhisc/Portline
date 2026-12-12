import time

import pytest

from app.core.errors import AppError
from app.services.security_hmac import (
    compute_signature,
    compute_signature_v2,
    url_target,
    verify_hmac_signature,
)

SECRET = "pl_sec_test"
BODY = b'{"a":1}'


def _header(method: str, target: str, body: bytes = BODY, v1: bool = True) -> str:
    t = int(time.time())
    parts = [f"t={t}"]
    if v1:
        parts.append(f"v1={compute_signature(SECRET, t, body)}")
    parts.append(f"v2={compute_signature_v2(SECRET, t, method, target, body)}")
    return ",".join(parts)


def test_v2_accepts_matching_method_and_path():
    verify_hmac_signature(SECRET, _header("POST", "/api/jobs?x=1"), BODY, method="POST", target="/api/jobs?x=1")


def test_v2_rejects_replay_on_another_path_or_method():
    header = _header("POST", "/api/jobs")
    with pytest.raises(AppError):
        verify_hmac_signature(SECRET, header, BODY, method="POST", target="/api/pickup-requests")
    with pytest.raises(AppError):
        verify_hmac_signature(SECRET, header, BODY, method="PUT", target="/api/jobs")


def test_legacy_v1_only_still_accepted_unless_v2_is_required(monkeypatch):
    t = int(time.time())
    legacy = f"t={t},v1={compute_signature(SECRET, t, BODY)}"
    verify_hmac_signature(SECRET, legacy, BODY, method="POST", target="/api/jobs")
    monkeypatch.setenv("HMAC_REQUIRE_V2", "true")
    with pytest.raises(AppError):
        verify_hmac_signature(SECRET, legacy, BODY, method="POST", target="/api/jobs")


def test_url_target_keeps_path_and_query():
    assert url_target("https://fortline.example/api/v1/integrations/portline/events?a=1") == "/api/v1/integrations/portline/events?a=1"
    assert url_target("https://fortline.example") == "/"
