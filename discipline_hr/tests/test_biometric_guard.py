"""Isolated prospective guard tests; run with unittest in a Frappe environment."""
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

import frappe

from discipline_hr.services.biometric_guard import guard_verified_attendance, required_coverage
from discipline_hr.events.salary_slip import guard_pending_discipline_penalties


class TestBiometricGuard(TestCase):
    def setUp(self):
        self.config = frappe._dict(require_verified_biometric_source=1, biometric_start_date="2026-01-01")
        self.shift = frappe._dict(
            enable_auto_attendance=1, start_time="08:00:00", end_time="16:00:00",
            begin_check_in_before_shift_start_time=30, allow_check_out_after_shift_end_time=30,
            custom_period_start_date="2026-01-01", custom_period_end_date="2026-01-31",
            custom_verified_checkin_from="2026-01-01 00:00:00",
            custom_verified_checkin_through="2026-01-02 17:00:00",
        )
        self.doc = frappe._dict(status="Absent", attendance_date="2026-01-02", shift="Day",
                                in_time=None, out_time=None)
        self.cache = patch.object(frappe, "get_cached_doc", side_effect=lambda kind, *a: (
            self.config if kind == "Discipline HR Settings" else self.shift
        ))
        self.cache.start()
        self.addCleanup(self.cache.stop)
        self.throw = patch.object(frappe, "throw", side_effect=ValueError("blocked"))
        self.throw.start()
        self.addCleanup(self.throw.stop)

    def test_verified_absence_passes(self):
        guard_verified_attendance(self.doc)

    def test_missing_watermark_blocks_absence(self):
        self.shift.custom_verified_checkin_through = None
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_last_sync_is_not_evidence(self):
        self.shift.last_sync_of_checkin = "2026-01-03 00:00:00"
        self.shift.custom_verified_checkin_through = "2026-01-02 16:00:00"
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_coverage_start_gap_blocks(self):
        self.shift.custom_verified_checkin_from = "2026-01-02 08:00:00"
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_missing_checkout_blocks_present(self):
        self.doc.status = "Present"
        self.doc.in_time = "2026-01-02 08:00:00"
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_valid_pair_passes(self):
        self.doc.update(status="Present", in_time="2026-01-02 08:00:00", out_time="2026-01-02 16:00:00")
        guard_verified_attendance(self.doc)

    def test_next_day_pair_blocks_day_shift(self):
        self.shift.custom_verified_checkin_through = "2026-01-03 17:00:00"
        self.doc.update(status="Present", in_time="2026-01-03 08:00:00", out_time="2026-01-03 16:00:00")
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_early_arrival_outside_window_blocks(self):
        self.doc.update(status="Present", in_time="2026-01-02 05:00:00", out_time="2026-01-02 16:00:00")
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_late_exit_outside_window_blocks(self):
        self.shift.custom_verified_checkin_through = "2026-01-02 21:00:00"
        self.doc.update(status="Present", in_time="2026-01-02 08:00:00", out_time="2026-01-02 20:00:00")
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_exact_window_boundaries_pass(self):
        self.doc.update(status="Present", in_time="2026-01-02 07:30:00", out_time="2026-01-02 16:30:00")
        guard_verified_attendance(self.doc)

    def test_overnight_pair_passes(self):
        self.shift.start_time, self.shift.end_time = "22:00:00", "06:00:00"
        self.shift.custom_verified_checkin_through = "2026-01-03 06:30:00"
        self.doc.update(status="Present", in_time="2026-01-02 22:00:00", out_time="2026-01-03 06:00:00")
        guard_verified_attendance(self.doc)

    def test_half_day_outside_window_blocks(self):
        self.doc.update(status="Half Day", in_time="2026-01-02 05:00:00", out_time="2026-01-02 12:00:00")
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_absence_with_punch_blocks(self):
        self.doc.in_time = "2026-01-02 08:00:00"
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_previous_grace_period_blocks(self):
        self.shift.custom_period_start_date = "2025-12-01"
        with self.assertRaises(ValueError):
            guard_verified_attendance(self.doc)

    def test_legacy_mode_unaffected(self):
        self.config.require_verified_biometric_source = 0
        self.shift.custom_verified_checkin_through = None
        guard_verified_attendance(self.doc)

    def test_leave_unchanged(self):
        self.doc.status = "On Leave"
        self.shift.custom_verified_checkin_through = None
        guard_verified_attendance(self.doc)

    def test_night_shift(self):
        self.shift.start_time, self.shift.end_time = "22:00:00", "06:00:00"
        self.assertEqual(
            required_coverage("2026-01-02", self.shift),
            (datetime(2026, 1, 2, 21, 30), datetime(2026, 1, 3, 6, 30)),
        )

    def test_pending_deduction_blocks_payroll(self):
        slip = frappe._dict(employee="test", start_date="2026-01-01", end_date="2026-01-31")
        with patch.object(frappe, "get_all", return_value=[
            frappe._dict(name="P1", status="Pending", penalty_amount=10)
        ]):
            with self.assertRaises(ValueError):
                guard_pending_discipline_penalties(slip, "before_submit")

    def test_prior_payroll_untouched_by_new_guard(self):
        slip = frappe._dict(employee="test", start_date="2025-12-01", end_date="2025-12-31")
        with patch.object(frappe, "get_all", side_effect=AssertionError("unexpected query")):
            guard_pending_discipline_penalties(slip, "before_submit")

    def test_processed_deduction_without_salary_blocks(self):
        slip = frappe._dict(employee="test", start_date="2026-01-01", end_date="2026-01-31")
        with patch.object(frappe, "get_all", return_value=[
            frappe._dict(name="P1", status="Processed", penalty_amount=10)
        ]), patch.object(frappe.db, "exists", return_value=False):
            with self.assertRaises(ValueError):
                guard_pending_discipline_penalties(slip, "before_submit")
