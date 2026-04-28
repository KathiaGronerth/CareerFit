import json
import os
from datetime import datetime

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.worksheet.datavalidation import DataValidation
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

from config import XLSX_PATH

# ── Column layout (1-indexed) ─────────────────────────────────────────────────
#  A  Role          B  Company       C  Req ID        D  Location      E  Posted
#  F  Date Found   G  Source         H  Fit Score     I  Title         J  Resp.
#  K  Skills       L  Seniority      M  Domain        N  Status         O  Notes
#  P  Apply →      Q  dedup_key (hidden)

HEADERS = [
    "Role", "Company", "Req ID", "Location", "Posted", "Date\nFound", "Source",
    "Fit\nScore", "Title", "Resp.", "Skills", "Seniority", "Domain",
    "Status", "Notes", "Apply →", "dedup_key",
]

COL_WIDTHS = [42, 22, 14, 18, 12, 12, 8, 9, 7, 7, 7, 9, 8, 13, 35, 45, 0.5]

DATE_FOUND_COL = 6   # F — Date Found
SCORE_COL  = 8   # H — Fit Score
DIM_START  = 9   # I — Title
DIM_END    = 13  # M — Domain
STATUS_COL = 14  # N
NOTES_COL  = 15  # O
APPLY_COL  = 16  # P
DEDUP_COL  = 17  # Q

STATUS_OPTS = '"New,Reviewing,Applied,Saved,Interview,Offer,Rejected,Pass"'

# ── Palette ───────────────────────────────────────────────────────────────────
NAVY    = "1F3864"
WHITE   = "FFFFFF"
GREEN   = "00B050"
LGREEN  = "92D050"
YELLOW  = "FFEB9C"
AMBER   = "FFC000"
RED     = "FF0000"
LTRED   = "FFC7CE"
LTBLUE  = "BDD7EE"
LTGREEN = "C6EFCE"
GRAY    = "D3D3D3"
DKGRAY  = "595959"
PURPLE  = "E8D5F5"
STEEL   = "9DC3E6"


# ── Style helpers ─────────────────────────────────────────────────────────────

def _side(color="D0D0D0"):
    return Side(style="thin", color=color)


def _border(color="D0D0D0"):
    s = _side(color)
    return Border(left=s, right=s, top=s, bottom=s)


def _score_color(score) -> str | None:
    if score is None or score == "":
        return None
    score = float(score)
    if score >= 9.0:
        return GREEN
    if score >= 8.0:
        return LGREEN
    if score >= 7.5:
        return YELLOW
    return AMBER


def _dim_scores(job: dict) -> list:
    bd = job.get("score_breakdown", {})
    if isinstance(bd, str):
        try:
            bd = json.loads(bd)
        except Exception:
            bd = {}
    dims = [
        "title_match", "responsibility_match", "skill_match",
        "seniority_match", "domain_match",
    ]
    return [bd.get(d, {}).get("score", "") for d in dims]


# ── Jobs sheet ────────────────────────────────────────────────────────────────

def _write_jobs_header(ws):
    ws.row_dimensions[1].height = 38
    for col_idx, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = Font(bold=True, color=WHITE, size=10)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _border()
    for col_idx, width in enumerate(COL_WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.column_dimensions[get_column_letter(DEDUP_COL)].hidden = True
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS) - 1)}1"


def _get_existing_keys(ws) -> set:
    keys = set()
    for row in ws.iter_rows(
        min_row=2, min_col=DEDUP_COL, max_col=DEDUP_COL, values_only=True
    ):
        if row[0]:
            keys.add(str(row[0]))
    return keys


def _append_job_row(ws, job: dict, row_num: int):
    dim_scores = _dim_scores(job)
    fit = job.get("fit_score")
    apply_url = job.get("apply_link", "")

    values = [
        job.get("role", ""),
        job.get("company", ""),
        job.get("requisition_id", ""),
        job.get("location", ""),
        (job.get("posted_date") or "")[:10],
        (job.get("date_found") or "")[:10],
        job.get("source", "google"),
        round(float(fit), 1) if fit else "",
        *dim_scores,
        "New",
        "",
        "",       # Apply cell written separately
        job.get("dedup_key", ""),
    ]

    ws.row_dimensions[row_num].height = 22

    for col_idx, val in enumerate(values, start=1):
        cell = ws.cell(row=row_num, column=col_idx, value=val)
        cell.border = _border()
        cell.font = Font(size=10)
        cell.alignment = Alignment(vertical="center", wrap_text=(col_idx in (1, NOTES_COL)))

        # Req ID column — monospace for readability
        if col_idx == 3:
            cell.font = Font(size=9, name="Courier")
            cell.alignment = Alignment(horizontal="center", vertical="center")

        # Fit score — bold + color
        if col_idx == SCORE_COL:
            color = _score_color(fit)
            if color:
                cell.fill = PatternFill("solid", fgColor=color)
            cell.font = Font(bold=True, size=11)
            cell.alignment = Alignment(horizontal="center", vertical="center")

        # Dimension scores I–M — subtle score tint
        elif DIM_START <= col_idx <= DIM_END:
            if isinstance(val, (int, float)) and val:
                color = _score_color(val)
                if color:
                    cell.fill = PatternFill("solid", fgColor=color)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.font = Font(size=9)

        # Status — light blue default; conditional formatting handles user changes
        elif col_idx == STATUS_COL:
            cell.fill = PatternFill("solid", fgColor=LTBLUE)
            cell.font = Font(bold=False, size=10)
            cell.alignment = Alignment(horizontal="center", vertical="center")

    # Apply hyperlink
    apply_cell = ws.cell(row=row_num, column=APPLY_COL)
    if apply_url:
        apply_cell.value = "Apply →"
        apply_cell.hyperlink = apply_url
        apply_cell.font = Font(color="0563C1", underline="single", size=10)
    else:
        apply_cell.value = ""
        apply_cell.font = Font(size=10)
    apply_cell.alignment = Alignment(horizontal="center", vertical="center")
    apply_cell.border = _border()


def _add_status_cf(ws):
    status_range = f"N2:N10000"
    cf_rules = [
        ("New",       LTBLUE,  "000000"),
        ("Reviewing", PURPLE,  "000000"),
        ("Applied",   STEEL,   "000000"),
        ("Saved",     YELLOW,  "000000"),
        ("Interview", LTGREEN, "375623"),
        ("Offer",     "FFD700","000000"),
        ("Rejected",  LTRED,   "9C0006"),
        ("Pass",      GRAY,    "000000"),
    ]
    for status, bg, fg in cf_rules:
        ws.conditional_formatting.add(
            status_range,
            CellIsRule(
                operator="equal",
                formula=[f'"{status}"'],
                fill=PatternFill("solid", fgColor=bg),
                font=Font(color=fg),
            ),
        )


def _add_status_dropdown(ws):
    dv = DataValidation(
        type="list",
        formula1=STATUS_OPTS,
        allow_blank=True,
        showDropDown=False,
        showErrorMessage=True,
        errorTitle="Invalid status",
        error="Choose from the dropdown list.",
    )
    ws.add_data_validation(dv)
    dv.sqref = "N2:N10000"


# ── Dashboard sheet ───────────────────────────────────────────────────────────

def _write_dashboard(ws):
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 3
    for col in ["B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"]:
        ws.column_dimensions[col].width = 14

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ── Title ──────────────────────────────────────────────────────────────────
    ws.merge_cells("B1:M1")
    ws.row_dimensions[1].height = 44
    t = ws["B1"]
    t.value = "CareerFit Agent — Daily Tracker"
    t.font = Font(bold=True, size=20, color=NAVY)
    t.alignment = Alignment(horizontal="center", vertical="center")

    ws.merge_cells("B2:M2")
    ws.row_dimensions[2].height = 20
    u = ws["B2"]
    u.value = f"Last updated: {now_str}"
    u.font = Font(italic=True, size=11, color=DKGRAY)
    u.alignment = Alignment(horizontal="center", vertical="center")

    ws.row_dimensions[3].height = 12  # spacer

    # ── Stat boxes (rows 4–5) ──────────────────────────────────────────────────
    ws.row_dimensions[4].height = 28
    ws.row_dimensions[5].height = 48

    stats = [
        ("Total Roles",  "=COUNTA(Jobs!B:B)-1",                    NAVY,   WHITE),
        ("Applied",      '=COUNTIF(Jobs!N:N,"Applied")',            "1F78D1", WHITE),
        ("Interviewing", '=COUNTIF(Jobs!N:N,"Interview")',          GREEN,  WHITE),
        ("Avg Score",    "=IFERROR(ROUND(AVERAGE(Jobs!H2:H10000),1),\"—\")", AMBER, "000000"),
        ("New / Unread", '=COUNTIF(Jobs!N:N,"New")',                LTBLUE, "000000"),
    ]

    box_pairs = [("B", "D"), ("E", "G"), ("H", "I"), ("J", "K"), ("L", "M")]
    for (start, end), (label, formula, bg, fg) in zip(box_pairs, stats):
        # Label
        ws.merge_cells(f"{start}4:{end}4")
        lbl = ws[f"{start}4"]
        lbl.value = label
        lbl.font = Font(bold=True, size=10, color=fg)
        lbl.fill = PatternFill("solid", fgColor=bg)
        lbl.alignment = Alignment(horizontal="center", vertical="center")
        lbl.border = _border("FFFFFF")

        # Value
        ws.merge_cells(f"{start}5:{end}5")
        val = ws[f"{start}5"]
        val.value = formula
        val.font = Font(bold=True, size=22, color=fg)
        val.fill = PatternFill("solid", fgColor=bg)
        val.alignment = Alignment(horizontal="center", vertical="center")
        val.border = _border("FFFFFF")

    ws.row_dimensions[6].height = 16  # spacer

    # ── Status breakdown (rows 7–17) ───────────────────────────────────────────
    ws.row_dimensions[7].height = 24
    ws.merge_cells("B7:E7")
    hdr = ws["B7"]
    hdr.value = "Status Breakdown"
    hdr.font = Font(bold=True, size=13, color=NAVY)
    hdr.alignment = Alignment(horizontal="left", vertical="center")

    ws.row_dimensions[8].height = 22
    for col, text in zip(["B", "C", "D", "E"], ["Status", "Count", "", ""]):
        c = ws[f"{col}8"]
        c.value = text
        c.font = Font(bold=True, color=WHITE, size=10)
        c.fill = PatternFill("solid", fgColor=NAVY)
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = _border()

    breakdown_rows = [
        ("New",       '=COUNTIF(Jobs!N:N,"New")',       LTBLUE,  "000000"),
        ("Reviewing", '=COUNTIF(Jobs!N:N,"Reviewing")', PURPLE,  "000000"),
        ("Applied",   '=COUNTIF(Jobs!N:N,"Applied")',   STEEL,   "000000"),
        ("Saved",     '=COUNTIF(Jobs!N:N,"Saved")',     YELLOW,  "000000"),
        ("Interview", '=COUNTIF(Jobs!N:N,"Interview")', LTGREEN, "375623"),
        ("Offer",     '=COUNTIF(Jobs!N:N,"Offer")',     "FFD700","000000"),
        ("Rejected",  '=COUNTIF(Jobs!N:N,"Rejected")',  LTRED,   "9C0006"),
        ("Pass",      '=COUNTIF(Jobs!N:N,"Pass")',      GRAY,    "000000"),
    ]

    for i, (status, formula, bg, fg) in enumerate(breakdown_rows):
        row = 9 + i
        ws.row_dimensions[row].height = 22

        s_cell = ws[f"B{row}"]
        s_cell.value = status
        s_cell.fill = PatternFill("solid", fgColor=bg)
        s_cell.font = Font(bold=True, size=10, color=fg)
        s_cell.alignment = Alignment(horizontal="center", vertical="center")
        s_cell.border = _border()

        c_cell = ws[f"C{row}"]
        c_cell.value = formula
        c_cell.font = Font(bold=True, size=13, color=fg)
        c_cell.fill = PatternFill("solid", fgColor=bg)
        c_cell.alignment = Alignment(horizontal="center", vertical="center")
        c_cell.border = _border()

    # Scoring guide (rows 19–26)
    ws.row_dimensions[19].height = 24
    ws.merge_cells("B19:E19")
    sg = ws["B19"]
    sg.value = "Score Guide"
    sg.font = Font(bold=True, size=13, color=NAVY)
    sg.alignment = Alignment(horizontal="left", vertical="center")

    guide = [
        ("≥ 9.0", "Excellent fit", GREEN,  WHITE),
        ("≥ 8.0", "Strong fit",    LGREEN, "000000"),
        ("≥ 7.5", "Good fit",      YELLOW, "000000"),
        ("≥ 7.0", "Minimum keep",  AMBER,  "000000"),
    ]
    for i, (score, label, bg, fg) in enumerate(guide):
        row = 20 + i
        ws.row_dimensions[row].height = 20

        sc = ws[f"B{row}"]
        sc.value = score
        sc.fill = PatternFill("solid", fgColor=bg)
        sc.font = Font(bold=True, size=10, color=fg)
        sc.alignment = Alignment(horizontal="center", vertical="center")
        sc.border = _border()

        lc = ws[f"C{row}"]
        lc.value = label
        lc.fill = PatternFill("solid", fgColor=bg)
        lc.font = Font(size=10, color=fg)
        lc.alignment = Alignment(horizontal="left", vertical="center")
        lc.border = _border()


# ── Public entry point ────────────────────────────────────────────────────────

def update_excel(jobs: list[dict]):
    if not HAS_OPENPYXL:
        print("  [excel] openpyxl not installed — skipping XLSX output")
        return None

    # Schema migration: if the existing file lacks a required column header in its
    # expected position, archive it and start fresh. Prior runs were smoke-tests only.
    if os.path.exists(XLSX_PATH):
        try:
            existing_wb = load_workbook(XLSX_PATH)
            if "Jobs" in existing_wb.sheetnames:
                jobs_check = existing_wb["Jobs"]
                schema_ok = (
                    jobs_check.cell(1, 3).value == "Req ID"
                    and jobs_check.cell(1, DATE_FOUND_COL).value == "Date\nFound"
                )
                if not schema_ok:
                    legacy_path = XLSX_PATH.replace(".xlsx", "_legacy.xlsx")
                    os.replace(XLSX_PATH, legacy_path)
                    print(f"  [excel] Old schema detected — archived to {os.path.basename(legacy_path)}")
        except Exception:
            pass

    if os.path.exists(XLSX_PATH):
        wb = load_workbook(XLSX_PATH)
    else:
        wb = Workbook()
        # Default sheet becomes Dashboard; Jobs added second
        wb.active.title = "Dashboard"
        wb.create_sheet("Jobs")

    jobs_ws  = wb["Jobs"]     if "Jobs"      in wb.sheetnames else wb.create_sheet("Jobs")
    dash_ws  = wb["Dashboard"] if "Dashboard" in wb.sheetnames else None

    # Write header on fresh Jobs sheet
    if jobs_ws.cell(1, 1).value != "Role":
        _write_jobs_header(jobs_ws)

    existing_keys = _get_existing_keys(jobs_ws)
    next_row = (jobs_ws.max_row + 1) if jobs_ws.max_row > 1 else 2
    # If only header exists, max_row == 1 → next_row == 2 ✓

    new_count = 0
    for job in jobs:
        key = job.get("dedup_key", "")
        if key and key in existing_keys:
            continue
        _append_job_row(jobs_ws, job, next_row)
        existing_keys.add(key)
        next_row += 1
        new_count += 1

    _add_status_cf(jobs_ws)
    _add_status_dropdown(jobs_ws)

    # Rebuild Dashboard fresh every run (formulas are static; "last updated" must refresh)
    if dash_ws:
        del wb["Dashboard"]
    dash_ws = wb.create_sheet("Dashboard", 0)  # always first tab
    _write_dashboard(dash_ws)

    wb.save(XLSX_PATH)
    total = next_row - 2
    print(f"  [excel] job_tracker.xlsx — {new_count} new row(s) added ({total} total)")
    return XLSX_PATH
