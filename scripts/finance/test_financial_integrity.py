#!/usr/bin/env python3
"""
Deterministic unit test suite for Project Sovereign Financial Integrity.

Verifies:
  1. Decimal precision on multi-currency aggregation (USD -> AUD exact rounding).
  2. Refund & fee deduction math (gross - fees - refunds == net).
  3. Duplicate external_tx_id ingestion idempotency & API failure preservation.
  4. Separation of unpaid gross revenue vs available_deployable_cash_aud.
  5. Asset economic classification (PRODUCTIVE vs ATTENTION_NO_CONVERSION, etc.).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reconcile_revenue as rr  # noqa: E402

AEDT = timezone(timedelta(hours=11), name="AEDT")


class FakeGumroadClient(rr.GumroadClient):
    """Offline mock GumroadClient for deterministic integration tests."""

    def __init__(
        self,
        sales: list[dict] | None = None,
        products: list[dict] | None = None,
        payouts: list[dict] | None = None,
        sales_error: dict | None = None,
        payouts_error: dict | None = None,
    ) -> None:
        super().__init__(access_token="mock_token_never_logged")
        self._sales = sales or []
        self._products = products or []
        self._payouts = payouts or []
        self._sales_error = sales_error
        self._payouts_error = payouts_error

    def fetch_sales(self):
        if self._sales_error:
            return [], self._sales_error
        return list(self._sales), {
            "status": "OK",
            "http_status": 200,
            "message": "OK",
            "records_fetched": len(self._sales),
        }

    def fetch_products(self):
        return list(self._products), {
            "status": "OK",
            "http_status": 200,
            "message": "OK",
            "records_fetched": len(self._products),
        }

    def fetch_payouts(self):
        if self._payouts_error:
            return [], self._payouts_error
        return list(self._payouts), {
            "status": "OK",
            "http_status": 200,
            "message": "OK",
            "records_fetched": len(self._payouts),
        }


class TestFinancialIntegrity(unittest.TestCase):
    def setUp(self) -> None:
        self.fx_rates = {
            "AUD": (Decimal("1.0000"), "NATIVE_AUD"),
            "USD": (Decimal("1.5450"), "TEST_FIXED_RATE"),
            "EUR": (Decimal("1.6650"), "TEST_FIXED_RATE"),
        }
        self.ref_now = datetime(2026, 12, 14, 10, 0, 0, tzinfo=AEDT)

    def test_decimal_multicurrency_precision(self) -> None:
        """Decimal arithmetic avoids float drift on USD/EUR -> AUD conversions."""
        resolve = lambda pid, pname: "asset-1"
        sale_usd_1 = {
            "id": "sale_usd_1",
            "product_id": "prod_1",
            "product_name": "Compression System",
            "created_at": "2026-12-13T22:00:00Z",
            "currency": "usd",
            "price": 1999,       # $19.99 USD
            "gumroad_fee": 255,  # $2.55 USD
            "refunded": False,
        }
        sale_usd_2 = {
            "id": "sale_usd_2",
            "product_id": "prod_1",
            "product_name": "Compression System",
            "created_at": "2026-12-13T22:30:00Z",
            "currency": "usd",
            "price": 1005,       # $10.05 USD
            "gumroad_fee": 131,  # $1.31 USD
            "refunded": False,
        }
        sale_aud = {
            "id": "sale_aud_1",
            "product_id": "prod_1",
            "product_name": "Compression System",
            "created_at": "2026-12-13T23:00:00Z",
            "currency": "aud",
            "price": 2500,       # $25.00 AUD
            "gumroad_fee": 300,  # $3.00 AUD
            "refunded": False,
        }

        tx1 = rr.normalize_gumroad_sale(sale_usd_1, self.fx_rates, resolve)
        tx2 = rr.normalize_gumroad_sale(sale_usd_2, self.fx_rates, resolve)
        tx3 = rr.normalize_gumroad_sale(sale_aud, self.fx_rates, resolve)

        # $19.99 * 1.5450 = 30.88455 -> 30.88; $2.55 * 1.5450 = 3.93975 -> 3.94; net = 26.94
        self.assertEqual(tx1["gross_amount_aud"], "30.88")
        self.assertEqual(tx1["platform_fee_aud"], "3.94")
        self.assertEqual(tx1["net_amount_aud"], "26.94")

        # $10.05 * 1.5450 = 15.52725 -> 15.53; $1.31 * 1.5450 = 2.02395 -> 2.02; net = 13.51
        self.assertEqual(tx2["gross_amount_aud"], "15.53")
        self.assertEqual(tx2["platform_fee_aud"], "2.02")
        self.assertEqual(tx2["net_amount_aud"], "13.51")

        # Native AUD
        self.assertEqual(tx3["fx_rate_to_aud"], "1.0000")
        self.assertEqual(tx3["net_amount_aud"], "22.00")

        rollup = rr._compute_rollup_window([tx1, tx2, tx3], None, None)
        expected_net = Decimal("26.94") + Decimal("13.51") + Decimal("22.00")
        self.assertEqual(Decimal(rollup["net_revenue_aud"]), expected_net)
        self.assertEqual(
            Decimal(rollup["gross_aud"])
            - Decimal(rollup["fees_aud"])
            - Decimal(rollup["refunds_aud"]),
            Decimal(rollup["net_revenue_aud"]),
        )

    def test_refund_and_fee_deduction_invariant(self) -> None:
        """Verify gross - fees - refunds == net across completed, refunded, partial, and chargeback."""
        resolve = lambda pid, pname: "asset-1"
        cases = [
            {
                "id": "tx_ok",
                "price": 5000,
                "gumroad_fee": 650,
                "refunded": False,
                "expected_status": "completed",
                "expected_refund": "0.00",
                "expected_net": "43.50",
            },
            {
                "id": "tx_full_refund",
                "price": 5000,
                "gumroad_fee": 650,
                "refunded": True,
                "expected_status": "refunded",
                "expected_refund": "50.00",
                "expected_net": "-6.50",
            },
            {
                "id": "tx_partial_refund",
                "price": 5000,
                "gumroad_fee": 650,
                "partially_refunded": True,
                "amount_refunded_in_currency": 2000,
                "expected_status": "partially_refunded",
                "expected_refund": "20.00",
                "expected_net": "23.50",
            },
            {
                "id": "tx_chargeback",
                "price": 5000,
                "gumroad_fee": 650,
                "chargedback": True,
                "expected_status": "chargeback",
                "expected_refund": "50.00",
                "expected_net": "-6.50",
            },
        ]

        for c in cases:
            sale = {
                "id": c["id"],
                "product_id": "prod_1",
                "product_name": "Test Product",
                "created_at": "2026-12-13T10:00:00Z",
                "currency": "AUD",
                "price": c["price"],
                "gumroad_fee": c["gumroad_fee"],
                "refunded": c.get("refunded", False),
                "partially_refunded": c.get("partially_refunded", False),
                "amount_refunded_in_currency": c.get("amount_refunded_in_currency"),
                "chargedback": c.get("chargedback", False),
            }
            tx = rr.normalize_gumroad_sale(sale, self.fx_rates, resolve)
            self.assertEqual(tx["status"], c["expected_status"])
            self.assertEqual(tx["refund_amount"], c["expected_refund"])
            self.assertEqual(tx["net_amount"], c["expected_net"])
            self.assertEqual(
                Decimal(tx["gross_amount"])
                - Decimal(tx["platform_fee"])
                - Decimal(tx["refund_amount"]),
                Decimal(tx["net_amount"]),
            )
            self.assertEqual(
                Decimal(tx["gross_amount_aud"])
                - Decimal(tx["platform_fee_aud"])
                - Decimal(tx["refund_amount_aud"]),
                Decimal(tx["net_amount_aud"]),
            )

    def test_duplicate_external_tx_id_idempotency_and_failure_preservation(self) -> None:
        """Running ingestion twice produces zero duplicate rows; API errors preserve existing ledgers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ledgers = root / "data" / "ledgers"
            ledgers.mkdir(parents=True, exist_ok=True)
            (ledgers / "asset_portfolio.json").write_text(
                json.dumps({"assets": []}), encoding="utf-8"
            )

            sales = [
                {
                    "id": "DUP_SALE_001",
                    "product_id": "prod_a",
                    "product_name": "Protocol Tracker",
                    "created_at": "2026-12-13T20:00:00Z",
                    "currency": "USD",
                    "price": 2900,
                    "gumroad_fee": 370,
                },
                {
                    "id": "DUP_SALE_002",
                    "product_id": "prod_a",
                    "product_name": "Protocol Tracker",
                    "created_at": "2026-12-13T21:00:00Z",
                    "currency": "USD",
                    "price": 2900,
                    "gumroad_fee": 370,
                },
            ]
            client = FakeGumroadClient(sales=sales)

            run1 = rr.run_reconciliation(
                repo_root=root,
                client=client,
                fx_rates=self.fx_rates,
                reference_now=self.ref_now,
            )
            self.assertEqual(run1["transactions_count"], 2)
            self.assertEqual(run1["merge_stats"]["inserted"], 2)

            # Second identical run -> zero new rows
            run2 = rr.run_reconciliation(
                repo_root=root,
                client=client,
                fx_rates=self.fx_rates,
                reference_now=self.ref_now,
            )
            self.assertEqual(run2["transactions_count"], 2)
            self.assertEqual(run2["merge_stats"]["inserted"], 0)
            self.assertEqual(run2["merge_stats"]["deduplicated_skipped"], 2)

            # Third run with simulated API error -> existing 2 transactions remain intact
            failing_client = FakeGumroadClient(
                sales_error={
                    "status": "ERROR",
                    "http_status": 503,
                    "message": "Gumroad 503",
                    "records_fetched": 0,
                }
            )
            run3 = rr.run_reconciliation(
                repo_root=root,
                client=failing_client,
                fx_rates=self.fx_rates,
                reference_now=self.ref_now,
            )
            self.assertEqual(run3["transactions_count"], 2)
            self.assertEqual(
                run3["overview"]["integration_health"]["sales_api"]["status"],
                "ERROR",
            )
            tx_file = json.loads((ledgers / "transactions_ledger.json").read_text(encoding="utf-8"))
            self.assertEqual(len(tx_file["transactions"]), 2)

    def test_unpaid_gross_revenue_separated_from_available_cash(self) -> None:
        """Unpaid sales and payable/pending payouts must never inflate available_deployable_cash_aud."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ledgers = root / "data" / "ledgers"
            ledgers.mkdir(parents=True, exist_ok=True)
            (ledgers / "asset_portfolio.json").write_text(
                json.dumps({"assets": []}), encoding="utf-8"
            )

            sales = [
                {
                    "id": "SALE_UNPAID_1",
                    "product_id": "prod_a",
                    "product_name": "Compression System",
                    "created_at": "2026-12-13T23:00:00Z",
                    "currency": "AUD",
                    "price": 50000,     # $500.00 AUD gross sale
                    "gumroad_fee": 5000,
                }
            ]
            # Only 'payable' and 'pending' payouts exist — zero completed payouts
            payouts_unsettled = [
                {
                    "id": None,
                    "amount": "450.00",
                    "currency": "AUD",
                    "status": "payable",
                    "created_at": "2026-12-13T23:30:00Z",
                    "processed_at": None,
                }
            ]
            client1 = FakeGumroadClient(sales=sales, payouts=payouts_unsettled)
            res1 = rr.run_reconciliation(
                repo_root=root,
                client=client1,
                fx_rates=self.fx_rates,
                reference_now=self.ref_now,
            )
            self.assertEqual(res1["overview"]["all_time"]["net_revenue_aud"], "450.00")
            self.assertEqual(res1["overview"]["pending_payouts_aud"], "450.00")
            self.assertEqual(res1["overview"]["available_cash_aud"], "0.00")

            # Now simulate settled payout minus verified operating expense
            cash_path = ledgers / "cash_ledger.json"
            cash_data = json.loads(cash_path.read_text(encoding="utf-8"))
            cash_data["operating_expenses"] = [
                {
                    "expense_id": "exp_domain_1",
                    "description": "Annual domain renewal",
                    "amount_aud": "50.00",
                    "timestamp_aedt": "2026-12-14T08:00:00+11:00",
                    "epistemic_tier": "MANUAL_VERIFIED",
                }
            ]
            cash_data["cash_reserves"] = "100.00"
            cash_path.write_text(json.dumps(cash_data), encoding="utf-8")

            payouts_settled = [
                {
                    "id": "PAYOUT_DONE_1",
                    "amount": "450.00",
                    "currency": "AUD",
                    "status": "completed",
                    "created_at": "2026-12-14T01:00:00Z",
                    "processed_at": "2026-12-14T02:00:00Z",
                    "payment_processor": "stripe",
                }
            ]
            client2 = FakeGumroadClient(sales=sales, payouts=payouts_settled)
            res2 = rr.run_reconciliation(
                repo_root=root,
                client=client2,
                fx_rates=self.fx_rates,
                reference_now=self.ref_now,
            )
            # 450.00 settled - 50.00 opex - 100.00 reserve = 300.00 deployable
            self.assertEqual(res2["overview"]["available_cash_aud"], "300.00")
            self.assertEqual(res2["overview"]["pending_payouts_aud"], "0.00")

    def test_asset_economic_classification_and_attention_alerts(self) -> None:
        """Verify PRODUCTIVE, ATTENTION_NO_CONVERSION, UNDERPERFORMING, and DORMANT classification."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ledgers = root / "data" / "ledgers"
            ledgers.mkdir(parents=True, exist_ok=True)

            portfolio = {
                "assets": [
                    {
                        "asset_id": "compression-system",
                        "title": "90-Minute Compression System",
                        "asset_type": "gumroad_product",
                        "gumroad_url": "https://fmframeworks.gumroad.com/l/CompressionSystem",
                        "clicks": 80,
                        "impressions": 1200,
                    },
                    {
                        "asset_id": "block-yield-scorecard",
                        "title": "90-Minute Block Yield Scorecard",
                        "asset_type": "micro_utility",
                        "url": "https://example.com/tools/90-minute-block-yield-scorecard/",
                        "clicks": 42,
                        "impressions": 900,
                    },
                    {
                        "asset_id": "low-traffic-tool",
                        "title": "Low Traffic Tool",
                        "asset_type": "micro_utility",
                        "clicks": 3,
                        "impressions": 60,
                    },
                    {
                        "asset_id": "dormant-asset",
                        "title": "Dormant Asset",
                        "asset_type": "wiki_page",
                        "clicks": 0,
                        "impressions": 10,
                    },
                ]
            }
            (ledgers / "asset_portfolio.json").write_text(
                json.dumps(portfolio), encoding="utf-8"
            )

            products = [
                {
                    "id": "gum_prod_comp",
                    "name": "90-Minute Compression System",
                    "custom_permalink": "CompressionSystem",
                    "short_url": "https://fmframeworks.gumroad.com/l/CompressionSystem",
                }
            ]
            sales = [
                {
                    "id": "SALE_COMP_1",
                    "product_id": "gum_prod_comp",
                    "product_name": "90-Minute Compression System",
                    "created_at": "2026-12-13T21:00:00Z",
                    "currency": "AUD",
                    "price": 4900,
                    "gumroad_fee": 590,
                }
            ]
            client = FakeGumroadClient(sales=sales, products=products)
            res = rr.run_reconciliation(
                repo_root=root,
                client=client,
                fx_rates=self.fx_rates,
                reference_now=self.ref_now,
            )

            updated_portfolio = json.loads(
                (ledgers / "asset_portfolio.json").read_text(encoding="utf-8")
            )
            by_id = {a["asset_id"]: a for a in updated_portfolio["assets"]}

            self.assertEqual(by_id["compression-system"]["economic_classification"], "PRODUCTIVE")
            self.assertEqual(by_id["compression-system"]["verified_revenue_aud"], "43.10")
            self.assertEqual(by_id["compression-system"]["verified_sales_count"], 1)

            self.assertEqual(
                by_id["block-yield-scorecard"]["economic_classification"],
                "ATTENTION_NO_CONVERSION",
            )
            self.assertEqual(by_id["block-yield-scorecard"]["verified_sales_count"], 0)

            self.assertEqual(by_id["low-traffic-tool"]["economic_classification"], "UNDERPERFORMING")
            self.assertEqual(by_id["dormant-asset"]["economic_classification"], "DORMANT")

            alerts = res["overview"]["attention_without_purchase_alerts"]
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0]["asset_id"], "block-yield-scorecard")


if __name__ == "__main__":
    unittest.main()
