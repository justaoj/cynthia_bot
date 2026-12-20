import pytest
from cynthia.client.main import check_identity


def test_prohibited_account(monkeypatch):
    monkeypatch.setenv("CYNTHIA_PS_PROHIBITED_USERID","blocked_account")
    with pytest.raises(ValueError):check_identity("ws://127.0.0.1:8000/showdown/websocket","Blocked_Account")


def test_public_credentials_required(monkeypatch):
    monkeypatch.delenv("CYNTHIA_PS_USERNAME",raising=False)
    monkeypatch.delenv("CYNTHIA_PS_PASSWORD",raising=False)
    with pytest.raises(ValueError):check_identity("wss://sim3.psim.us/showdown/websocket","test")
    assert check_identity("ws://localhost:8000/showdown/websocket","cynthia_local")
