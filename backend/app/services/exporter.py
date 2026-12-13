"""Pure CSV and PDF export formatters for AuditPulse audit reports."""

import csv
import html
import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

CSV_COLUMNS = [
    "framework",
    "control_code",
    "control_title",
    "criticality",
    "status",
    "reason",
    "risk_level",
    "risk_score",
    "risk_owner",
    "risk_due_date",
    "risk_rationale",
    "approver",
    "approval_decision",
    "approval_comment",
    "ledger_seq",
    "evidence_hash",
    "evidence_source",
    "collected_at",
]


def _csv_cell(check: dict[str, Any], column: str) -> Any:
    """Resolve one CSV column value from a flattened check report dictionary."""
    key = "framework_code" if column == "framework" else column
    value = check.get(key)
    return "" if value is None else value


def generate_csv(report_data: dict[str, Any]) -> str:
    """Render an audit report dictionary into a UTF-8 CSV string."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for check in report_data["checks"]:
        writer.writerow([_csv_cell(check, col) for col in CSV_COLUMNS])
    return buffer.getvalue()


def generate_pdf(report_data: dict[str, Any]) -> bytes:
    """Render an audit report dictionary into an auditor-ready PDF document."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        title="AuditPulse Compliance Audit Report",
        author="AuditPulse",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "AuditTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#1a2332"),
    )
    subtitle_style = ParagraphStyle(
        "AuditSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=12,
        leading=16,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#666666"),
    )
    heading_style = ParagraphStyle(
        "AuditHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#1a2332"),
        spaceBefore=10,
        spaceAfter=6,
    )
    normal_style = ParagraphStyle(
        "AuditNormal",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#333333"),
    )
    small_style = ParagraphStyle(
        "AuditSmall",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#666666"),
    )
    detail_title_style = ParagraphStyle(
        "AuditDetailTitle",
        parent=normal_style,
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
        spaceBefore=6,
        spaceAfter=2,
    )

    story: list[Any] = []

    story.append(Paragraph("AuditPulse", title_style))
    story.append(Paragraph("Compliance Audit Report", subtitle_style))
    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph(f"Run ID: {html.escape(str(report_data['run_id']))}", normal_style))
    story.append(Paragraph(f"Repository: {html.escape(str(report_data['repo']))}", normal_style))
    story.append(
        Paragraph(f"Framework: {html.escape(str(report_data['framework_code']))}", normal_style)
    )
    story.append(
        Paragraph(f"Generated: {html.escape(str(report_data['generated_at']))}", normal_style)
    )
    story.append(Spacer(1, 6 * mm))

    story.append(Paragraph("Executive Summary", heading_style))
    summary = report_data["summary"]
    summary_table_data = [
        ["Metric", "Value"],
        ["Total Controls", str(summary["total"])],
        ["Passed", str(summary["passed"])],
        ["Failed", str(summary["failed"])],
        ["Errors", str(summary["errors"])],
        ["Compliance", f"{summary['compliance_pct']}%"],
        ["Critical Risks", str(summary["critical_risks"])],
        ["High Risks", str(summary["high_risks"])],
        ["Pending Approvals", str(summary["pending_approvals"])],
    ]
    summary_table = Table(summary_table_data, colWidths=[60 * mm, 40 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a2332")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f5f5f5")],
                ),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph("Evidence Ledger Verification", heading_style))
    ledger = report_data["ledger"]
    merkle_root = str(ledger["merkle_root"])
    root_display = (
        f"{merkle_root[:32]}..." if len(merkle_root) > 32 else merkle_root
    )
    verification_text = (
        "PASS — ledger intact"
        if ledger["verification_ok"]
        else "FAIL — TAMPER DETECTED"
    )
    ledger_table_data = [
        ["Property", "Value"],
        ["Ledger Entries", str(ledger["entry_count"])],
        ["Merkle Root", root_display],
        ["Verification", verification_text],
    ]
    ledger_table = Table(ledger_table_data, colWidths=[50 * mm, 120 * mm])
    ledger_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a2332")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f5f5f5")],
                ),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(ledger_table)
    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph("Findings", heading_style))
    findings_data: list[list[Any]] = [
        ["Control", "Title", "Status", "Risk", "Score", "Due", "Approved"]
    ]
    for check in report_data["checks"]:
        title_text = str(check["control_title"])
        short_title = (
            f"{title_text[:30]}..." if len(title_text) > 30 else title_text
        )
        findings_data.append(
            [
                check["control_code"],
                short_title,
                str(check["status"]).upper(),
                check["risk_level"] or "—",
                str(check["risk_score"]) if check["risk_score"] != "" else "—",
                check["risk_due_date"] or "—",
                check["approval_decision"] or "pending",
            ]
        )
    findings_table = Table(
        findings_data,
        colWidths=[18 * mm, 45 * mm, 16 * mm, 16 * mm, 14 * mm, 22 * mm, 22 * mm],
    )
    findings_style = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a2332")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]
    )
    for row_idx, check in enumerate(report_data["checks"], start=1):
        if check["status"] == "pass":
            findings_style.add(
                "BACKGROUND", (2, row_idx), (2, row_idx), colors.HexColor("#C8E6C9")
            )
        elif check["status"] == "fail":
            findings_style.add(
                "BACKGROUND", (2, row_idx), (2, row_idx), colors.HexColor("#FFCDD2")
            )
        elif check["status"] == "error":
            findings_style.add(
                "BACKGROUND", (2, row_idx), (2, row_idx), colors.HexColor("#FFE0B2")
            )
    findings_table.setStyle(findings_style)
    story.append(findings_table)
    story.append(Spacer(1, 8 * mm))

    failed_section: list[Any] = [
        Paragraph("Failed Controls — Detail", heading_style)
    ]
    failed_checks = [
        c for c in report_data["checks"] if c["status"] in ("fail", "error")
    ]
    if not failed_checks:
        failed_section.append(
            Paragraph("No failed controls. All checks passed.", normal_style)
        )
    else:
        for check in failed_checks:
            ctrl_heading = (
                f"<b>{html.escape(str(check['control_code']))} — "
                f"{html.escape(str(check['control_title']))}</b>"
            )
            failed_section.append(Paragraph(ctrl_heading, detail_title_style))
            failed_section.append(
                Paragraph(
                    f"Reason: {html.escape(str(check['reason']))}",
                    normal_style,
                )
            )
            if check["risk_rationale"]:
                failed_section.append(
                    Paragraph(
                        f"Risk: {html.escape(str(check['risk_rationale']))}",
                        normal_style,
                    )
                )
            if check["approval_decision"]:
                failed_section.append(
                    Paragraph(
                        f"Approved by {html.escape(str(check['approver']))} "
                        f"({html.escape(str(check['approval_decision']))}): "
                        f"{html.escape(str(check['approval_comment']))}",
                        normal_style,
                    )
                )
            else:
                failed_section.append(
                    Paragraph("Approval: pending review", normal_style)
                )
            failed_section.append(Spacer(1, 3 * mm))
    story.append(KeepTogether(failed_section))

    story.append(Spacer(1, 10 * mm))
    story.append(
        Paragraph(
            "Generated by AuditPulse — continuous GRC with tamper-evident evidence. "
            "Every check result in this report is hash-chained in the evidence ledger. "
            "Verify integrity at GET /ledger/verify.",
            small_style,
        )
    )

    doc.build(story)
    return buffer.getvalue()

