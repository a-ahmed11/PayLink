from datetime import date
from decimal import Decimal

import pytest

from app.reconciliation.schemas import PaymentSnapshot, SettlementEntry
from app.reconciliation.service import ReconciliationService, SettlementFileError


def test_parse_csv_supports_payment_reference_and_decimal_amounts():
    service = ReconciliationService()
    entries = service.parse_csv(
        "payment_reference,amount,status\n1001,350.00,success\n"
    )
    assert len(entries) == 1
    assert entries[0].payment_reference == "1001"
    assert entries[0].amount == Decimal("350.00")


def test_parse_csv_supports_documented_column_aliases():
    entries = ReconciliationService.parse_csv(
        "reference,amount_egp,payment_status\n1002,25.50,failed\n"
    )
    assert entries[0].payment_reference == "1002"
    assert entries[0].amount == Decimal("25.50")


def test_parse_csv_rejects_missing_columns_and_float_like_invalid_values():
    with pytest.raises(SettlementFileError, match="missing required columns"):
        ReconciliationService.parse_csv("ref,amount\n1001,2.00\n")
    with pytest.raises(SettlementFileError, match="invalid amount"):
        ReconciliationService.parse_csv(
            "reference,amount,status\n1001,not-a-number,success\n"
        )


def test_failed_in_paylink_but_success_in_biller_is_flagged_not_overwritten():
    service = ReconciliationService()
    report = service.reconcile(
        biller_name="ElectroCo",
        settlement_date=date(2026, 12, 14),
        payments=[PaymentSnapshot("1001", Decimal("350.00"), "Failed")],
        settlement_entries=[
            # Hard Case 7: biller says success while PayLink says failed.
            SettlementEntry("1001", Decimal("350.00"), "success")
        ],
    )
    assert report.mismatch_count == 1
    assert report.discrepancies[0].discrepancy_type == "STATUS_MISMATCH"
    assert report.resolution_candidates == ()


def test_unknown_payment_with_confirmed_settlement_produces_completion_candidate():
    service = ReconciliationService()
    report = service.reconcile(
        biller_name="ElectroCo",
        settlement_date=date(2026, 12, 14),
        payments=[PaymentSnapshot("1002", Decimal("20.00"), "Unknown")],
        settlement_entries=[SettlementEntry("1002", Decimal("20.00"), "success")],
    )
    assert report.resolution_candidates[0].target_status == "Completed"
    assert not report.resolution_candidates[0].requires_wallet_release


def test_unknown_payment_with_explicit_failed_settlement_needs_hold_release():
    service = ReconciliationService()
    report = service.reconcile(
        biller_name="AquaCo",
        settlement_date=date(2026, 12, 14),
        payments=[PaymentSnapshot("1003", Decimal("20.00"), "Unknown")],
        settlement_entries=[SettlementEntry("1003", Decimal("20.00"), "not_received")],
    )
    assert report.resolution_candidates[0].target_status == "Failed"
    assert report.resolution_candidates[0].requires_wallet_release


def test_unmatched_and_duplicate_settlement_records_are_reported():
    service = ReconciliationService()
    report = service.reconcile(
        biller_name="ElectroCo",
        settlement_date=date(2026, 12, 14),
        payments=[PaymentSnapshot("1004", Decimal("9.00"), "Completed")],
        settlement_entries=[
            SettlementEntry("9999", Decimal("1.00"), "success"),
            SettlementEntry("9999", Decimal("1.00"), "success"),
        ],
    )
    assert report.unmatched_count == 2
    assert report.mismatch_count == 1
    assert {item.discrepancy_type for item in report.discrepancies} == {
        "UNMATCHED_SETTLEMENT_ENTRY",
        "DUPLICATE_SETTLEMENT_ENTRY",
        "PAYLINK_PAYMENT_MISSING_FROM_SETTLEMENT",
    }


def test_amount_mismatch_is_flagged():
    report = ReconciliationService().reconcile(
        biller_name="ElectroCo",
        settlement_date=date(2026, 12, 14),
        payments=[PaymentSnapshot("1005", Decimal("15.00"), "Completed")],
        settlement_entries=[SettlementEntry("1005", Decimal("14.00"), "success")],
    )
    assert report.mismatch_count == 1
    assert report.discrepancies[0].discrepancy_type == "AMOUNT_MISMATCH"


@pytest.mark.parametrize(
    ("paylink_status", "biller_status"),
    [("Failed", "failed"), ("Refunded", "failed"), ("Refunded", "refunded")],
)
def test_failed_and_refunded_are_equivalent_final_outcomes(
    paylink_status, biller_status
):
    report = ReconciliationService().reconcile(
        biller_name="AquaCo",
        settlement_date=date(2026, 12, 20),
        payments=[PaymentSnapshot("2001", Decimal("30.00"), paylink_status)],
        settlement_entries=[
            SettlementEntry("2001", Decimal("30.00"), biller_status)
        ],
    )
    assert report.matched_count == 1
    assert report.mismatch_count == 0
    assert report.discrepancies == ()


@pytest.mark.parametrize("status", ["Initiated", "FundsHeld", "Rejected"])
def test_pre_biller_payment_states_are_not_missing_from_settlement(status):
    report = ReconciliationService().reconcile(
        biller_name="ElectroCo",
        settlement_date=date(2026, 12, 20),
        payments=[PaymentSnapshot("2002", Decimal("30.00"), status)],
        settlement_entries=[],
    )
    assert report.unmatched_count == 0
    assert report.discrepancies == ()
