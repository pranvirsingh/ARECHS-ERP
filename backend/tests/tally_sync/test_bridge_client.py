"""Tests for the bridge HTTP client."""
import pytest
import httpx

from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.schemas import BridgeDeltaResponse, BridgeVoucherDetail


@pytest.fixture
def sample_delta_payload():
    return {
        "company": "RMCPL",
        "voucher_type": "Sales",
        "since_alter_id": 0,
        "count": 2,
        "max_alter_id": 1042,
        "vouchers": [
            {
                "master_id": "abc123",
                "alter_id": 1041,
                "voucher_number": "RM2627/0073",
                "type": "Sales",
                "date": "2026-04-15",
                "party": "Aarti Drugs Limited",
                "reference": "RM-090-2627",
                "narration": "Test sale",
                "amount": 100000.0,
                "is_cancelled": False,
            },
            {
                "master_id": "abc124",
                "alter_id": 1042,
                "voucher_number": "RM2627/0074",
                "type": "Sales",
                "date": "2026-04-16",
                "party": "Other Customer",
                "reference": "",
                "narration": "",
                "amount": 50000.0,
                "is_cancelled": False,
            },
        ],
    }


@pytest.mark.asyncio
async def test_get_delta_parses_response(sample_delta_payload, httpx_mock):
    httpx_mock.add_response(
        url="http://test-bridge/vouchers/delta?company=RMCPL&voucher_type=Sales&since_alter_id=0&limit=500",
        json=sample_delta_payload,
    )

    client = BridgeClient(base_url="http://test-bridge")
    result = await client.get_delta(company="RMCPL", voucher_type="Sales", since_alter_id=0)

    assert isinstance(result, BridgeDeltaResponse)
    assert result.count == 2
    assert result.max_alter_id == 1042
    assert result.vouchers[0].master_id == "abc123"
    assert result.vouchers[0].reference == "RM-090-2627"


@pytest.mark.asyncio
async def test_get_voucher_detail_parses_inventory(httpx_mock):
    payload = {
        "master_id": "abc123",
        "alter_id": 1041,
        "voucher_number": "RM2627/0073",
        "type": "Sales",
        "date": "2026-04-15",
        "party": "Aarti Drugs Limited",
        "reference": "RM-090-2627",
        "narration": "Test sale",
        "amount": 100000.0,
        "is_cancelled": False,
        "inventory": [
            {"stock_item": "Product A", "quantity": "10 KGS", "rate": 5000.0, "amount": 50000.0, "godown": "Main", "batch": ""},
            {"stock_item": "Product B", "quantity": "5 KGS", "rate": 10000.0, "amount": 50000.0, "godown": "Main", "batch": "B-001"},
        ],
        "ledger_entries": [
            {"ledger": "Aarti Drugs Limited", "amount": -100000.0, "is_deemed_positive": False},
            {"ledger": "Sales Account", "amount": 100000.0, "is_deemed_positive": True},
        ],
    }
    httpx_mock.add_response(
        url="http://test-bridge/vouchers/abc123/detail?company=RMCPL",
        json=payload,
    )

    client = BridgeClient(base_url="http://test-bridge")
    detail = await client.get_voucher_detail(company="RMCPL", master_id="abc123")

    assert isinstance(detail, BridgeVoucherDetail)
    assert len(detail.inventory) == 2
    assert detail.inventory[1].batch == "B-001"
    assert len(detail.ledger_entries) == 2


@pytest.mark.asyncio
async def test_get_delta_raises_on_5xx(httpx_mock):
    httpx_mock.add_response(
        url="http://test-bridge/vouchers/delta?company=RMCPL&voucher_type=Sales&since_alter_id=0&limit=500",
        status_code=503,
    )

    client = BridgeClient(base_url="http://test-bridge")
    with pytest.raises(httpx.HTTPStatusError):
        await client.get_delta(company="RMCPL", voucher_type="Sales", since_alter_id=0)


@pytest.mark.asyncio
async def test_health_returns_dict(httpx_mock):
    httpx_mock.add_response(
        url="http://test-bridge/health",
        json={"status": "healthy", "host": "127.0.0.1", "port": 19097, "latency_ms": 11.0},
    )

    client = BridgeClient(base_url="http://test-bridge")
    h = await client.health()

    assert h["status"] == "healthy"
    assert h["latency_ms"] == 11.0
