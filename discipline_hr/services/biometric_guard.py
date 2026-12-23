"""Opt-in, fail-closed attendance gate for a prospective biometric cutover.

The coverage timestamps are evidence supplied by a verified ingestion process,
not the workstation clock, last event timestamp, or HRMS Last Sync of Checkin.
"""
from datetime import datetime, time, timedelta

import frappe
from frappe.utils import cint, get_datetime, getdate


def strict_enabled(config=None):
    config = config or frappe.get_cached_doc("Discipline HR Settings")
    return bool(cint(config.get("require_verified_biometric_source")))


def _time_delta(value):
    if isinstance(value, timedelta):
        return value
    if not isinstance(value, time):
        value = time.fromisoformat(str(value))
    return timedelta(hours=value.hour, minutes=value.minute, seconds=value.second)


def required_coverage(day, shift):
    midnight = datetime.combine(getdate(day), time.min)
    start = midnight + _time_delta(shift.start_time)
    end = midnight + _time_delta(shift.end_time)
    if end <= start:
        end += timedelta(days=1)
    return (
        start - timedelta(minutes=cint(shift.begin_check_in_before_shift_start_time)),
        end + timedelta(minutes=cint(shift.allow_check_out_after_shift_end_time)),
    )


def guard_verified_attendance(doc, method=None):
    config = frappe.get_cached_doc("Discipline HR Settings")
    if not strict_enabled(config):
        return
    if doc.status not in ("Present", "Absent", "Half Day"):
        return
    activation = config.get("biometric_start_date")
    day = getdate(doc.attendance_date)
    if not activation or day < getdate(activation):
        frappe.throw(frappe._("Attendance is outside the prospective biometric activation period."))
    if not doc.shift:
        frappe.throw(frappe._("Attendance requires a confirmed shift. Review before submitting."))
    shift = frappe.get_cached_doc("Shift Type", doc.shift)
    if not shift.enable_auto_attendance:
        frappe.throw(frappe._("Auto attendance is not enabled for this shift. Review before submitting."))
    period_start, period_end = shift.custom_period_start_date, shift.custom_period_end_date
    if (
        not period_start
        or not period_end
        or not getdate(activation) <= getdate(period_start) <= day <= getdate(period_end)
    ):
        frappe.throw(frappe._("Configure a new grace period within the biometric activation period."))
    if doc.status in ("Present", "Half Day") and (
        not doc.in_time or not doc.out_time or get_datetime(doc.out_time) <= get_datetime(doc.in_time)
    ):
        frappe.throw(frappe._("Missing or invalid IN/OUT pair. Verify attendance before submitting."))
    if doc.status == "Absent" and (doc.in_time or doc.out_time):
        frappe.throw(frappe._("An absence has check-in/out evidence. Review before submitting."))
    required_from, required_through = required_coverage(day, shift)
    if doc.status in ("Present", "Half Day"):
        actual_in = get_datetime(doc.in_time)
        actual_out = get_datetime(doc.out_time)
        if not required_from <= actual_in < actual_out <= required_through:
            frappe.throw(
                frappe._(
                    "IN/OUT is outside the configured shift check-in/check-out window. "
                    "Review the assigned shift or overtime before submitting."
                )
            )
    verified_from = shift.get("custom_verified_checkin_from")
    verified_through = shift.get("custom_verified_checkin_through")
    if (
        not verified_from
        or not verified_through
        or get_datetime(verified_from) > required_from
        or get_datetime(verified_through) < required_through
        or get_datetime(verified_through) < get_datetime(verified_from)
    ):
        frappe.throw(
            frappe._("Biometric coverage is not verified for the complete shift window. "
                     "Do not submit attendance or absence until source reconciliation succeeds.")
        )
