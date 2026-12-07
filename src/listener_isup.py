import sys
import os
import json
import re
import io
import html as html_lib
from urllib.parse import quote
import pandas as pd
import calendar
from zoneinfo import ZoneInfo
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# Ajoute dynamique du dossier parent dans le chemin Python
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fastapi import FastAPI, Request, Response, Form, Cookie, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse, StreamingResponse
from datetime import datetime, date, time, timedelta
from database.db_config import get_db_connection

app = FastAPI(title="Hikvision Attendance System")

# ---------------------------------------------------------------------------
# DESIGN GLOBAL - TIME ATTENDANCE
# Injection commune sur toutes les pages HTML (connexion, dashboard, rapports).
# Les styles spécifiques existants et les règles d'impression sont conservés.
# ---------------------------------------------------------------------------
GLOBAL_DESIGN_CSS = """
<style id="time-attendance-design">
:root {
  --ta-ink: #172033;
  --ta-muted: #68758a;
  --ta-bg: #f3f6fb;
  --ta-surface: #ffffff;
  --ta-border: #e5eaf2;
  --ta-primary: #d71920;
  --ta-primary-dark: #ae1118;
  --ta-navy: #18243a;
  --ta-radius: 16px;
  --ta-shadow: 0 8px 28px rgba(24, 36, 58, .07);
}
html { scroll-behavior: smooth; }
body {
  color: var(--ta-ink);
  background: var(--ta-bg);
  font-family: Inter, "Segoe UI", system-ui, -apple-system, sans-serif;
  line-height: 1.55;
}
::selection { background: rgba(215,25,32,.15); }
.navbar {
  min-height: 68px;
  background: linear-gradient(115deg, #151f32, #263651) !important;
  border-bottom: 3px solid var(--ta-primary) !important;
  box-shadow: 0 5px 20px rgba(16, 24, 40, .12);
}
.navbar .navbar-brand { letter-spacing: -.02em; white-space: normal; }
.container-fluid { max-width: 1600px; }
.card {
  border: 1px solid var(--ta-border) !important;
  border-radius: var(--ta-radius) !important;
  background: var(--ta-surface);
  box-shadow: var(--ta-shadow) !important;
  overflow: hidden;
}
.card-header {
  padding: 1rem 1.25rem !important;
  border-bottom: 1px solid var(--ta-border) !important;
  background: #fff !important;
  color: var(--ta-ink);
}
.card-header.bg-primary, .card-header.bg-success,
.card-header.bg-dark, .card-header.bg-secondary {
  color: #fff !important;
  border-bottom: 0 !important;
}
.card-body { padding: 1.25rem; }
.btn {
  border-radius: 10px;
  font-weight: 600;
  transition: transform .16s ease, box-shadow .16s ease, background .16s ease;
}
.btn:hover { transform: translateY(-1px); }
.btn-primary, .bg-primary {
  background-color: var(--ta-primary) !important;
  border-color: var(--ta-primary) !important;
}
.btn-primary:hover { background-color: var(--ta-primary-dark) !important; }
.btn-outline-primary { color: var(--ta-primary) !important; border-color: #e7a2a5 !important; }
.btn-outline-primary:hover { color: #fff !important; background: var(--ta-primary) !important; }
.btn-success { background: #13865b; border-color: #13865b; }
.form-control, .form-select, .input-group-text {
  min-height: 42px;
  border-radius: 10px;
  border-color: #dce3ed;
}
.form-control:focus, .form-select:focus {
  border-color: rgba(215,25,32,.55);
  box-shadow: 0 0 0 .2rem rgba(215,25,32,.10);
}
.form-label { margin-bottom: .45rem; color: #46536a !important; }
.table-responsive { border-radius: 12px; }
.table { vertical-align: middle; margin-bottom: 0; }
.table thead th, .table th {
  padding-top: .85rem;
  padding-bottom: .85rem;
  color: #536178 !important;
  background: #f5f7fb !important;
  border-bottom: 1px solid var(--ta-border);
  font-size: .78rem;
  text-transform: uppercase;
  letter-spacing: .045em;
  white-space: nowrap;
}
.table td { padding-top: .8rem; padding-bottom: .8rem; border-color: #edf0f5; }
.table tbody tr:hover { background: #fafbfe; }
.badge { border-radius: 999px; font-weight: 650; letter-spacing: .01em; }
.alert { border: 0; border-radius: 12px; }
.pagination .page-link { border-radius: 8px; margin: 0 2px; }
code { color: #b51d28; background: #fff1f2; padding: .18rem .4rem; border-radius: 6px; }
hr { border-color: var(--ta-border); opacity: 1; }
.login-card {
  border: 1px solid rgba(255,255,255,.5) !important;
  border-radius: 22px !important;
  box-shadow: 0 24px 70px rgba(0,0,0,.24) !important;
}
.login-card .form-control { min-height: 48px; }
.login-card .btn-primary { min-height: 48px; }
.developer-footer { color: #788398; }
@media (max-width: 767.98px) {
  .container-fluid.px-4 { padding-left: 1rem !important; padding-right: 1rem !important; }
  .container-fluid.my-4 { margin-top: 1rem !important; }
  .card-body { padding: 1rem; }
  .navbar .container-fluid { gap: .65rem; align-items: flex-start !important; }
  .navbar .navbar-brand { font-size: .95rem; max-width: 68%; }
  .table { font-size: .86rem; }
  .btn { white-space: normal; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; transition: none !important; }
}
@media print {
  body { background: #fff !important; color: #111 !important; }
  .card { box-shadow: none !important; border: 0 !important; }
  .table thead th { background: #eee !important; color: #111 !important; }
}
</style>
"""


@app.middleware("http")
async def inject_global_design(request: Request, call_next):
    response = await call_next(request)
    content_type = response.headers.get("content-type", "")
    if "text/html" not in content_type.lower() or request.method == "HEAD":
        return response

    body = b""
    async for chunk in response.body_iterator:
        body += chunk if isinstance(chunk, bytes) else chunk.encode("utf-8")

    try:
        html = body.decode("utf-8")
        if "</head>" in html.lower() and "time-attendance-design" not in html:
            head_end = html.lower().rfind("</head>")
            html = html[:head_end] + GLOBAL_DESIGN_CSS + html[head_end:]
        headers = dict(response.headers)
        headers.pop("content-length", None)
        return Response(
            content=html,
            status_code=response.status_code,
            headers=headers,
            media_type="text/html",
        )
    except Exception:
        return Response(content=body, status_code=response.status_code, headers=dict(response.headers))


TRANSLATIONS = {
    "fr": {
        "login_title": "Connexion DRH - Hikvision",
        "login_heading": "Espace DRH",
        "login_subtitle": "Veuillez vous connecter pour accéder au suivi",
        "username": "Nom d'utilisateur",
        "password": "Mot de passe",
        "login_btn": "Se connecter",
        "invalid_creds": "Identifiants+incorrects",
        "forbidden_role": "Accès+réservé+au+compte+DRH",
        "sup_page_title": "Exportation des Rapports - Superviseur",
        "sup_header": "Espace Superviseur - Exportation",
        "sup_heading": "Exportation des Rapports de Présence",
        "sup_subtitle": "Sélectionnez une période pour exporter le rapport journalier (.xlsx)",
        "sup_export_btn": "Exporter le Rapport (.xlsx)",
        "sup_notice": "Ce compte est limité exclusivement à l'exportation du rapport.",
        "dev_by": "Application développée par",
        "nav_brand": "Suivi de Présence & Pointage Hikvision",
        "nav_dashboard": "Tableau de bord",
        "nav_reports": "Rapport Journalier",
        "nav_summary": "Synthèse Employés",
        "nav_logout": "Déconnexion",
        "kpi_employees": "Employés Enregistrés",
        "kpi_status": "Statut du Système",
        "kpi_online": "En ligne 🟢",
        "kpi_devices": "Terminaux Connectés",
        "detected": "détecté(s)",
        "import_title": "Importation de la liste des Employés (Fichier Excel / CSV)",
        "import_label": "Sélectionner un fichier (.xlsx, .xls, .csv)",
        "import_help": "Colonnes attendues dans votre fichier :",
        "import_btn": "Importer les Employés",
        "sched_add_title": "Configurer un Horaire de Travail",
        "sched_name": "Nom de l'horaire",
        "sched_name_ph": "ex: Horaire Normal, Équipe Nuit",
        "sched_start": "Heure d'arrivée",
        "sched_end": "Heure de départ",
        "sched_tol": "Tolérance de retard (minutes)",
        "emp_sched_help": "Maintenez Ctrl (ou Cmd) pour sélectionner plusieurs horaires",
        "emp_search_ph": "Rechercher par matricule, nom ou département...",
        "page_prev": "Précédent",
        "page_next": "Suivant",
        "page_info": "Page",
        "tab_employees": "Gestion des Employés",
        "tab_schedules": "Gestion des Horaires",
        "tab_devices": "Gestion des Terminaux",
        "tab_import": "Importation Excel / CSV",
        "sched_add_btn": "Ajouter l'horaire",
        "sched_list_title": "Horaires configurés",
        "sched_col_name": "Nom",
        "sched_col_in": "Entrée",
        "sched_col_out": "Sortie",
        "sched_col_tol": "Tolérance",
        "sched_del_confirm": "Voulez-vous supprimer cet horaire ?",
        "dev_title": "Gestion & Ajout Manuel des Terminaux de Pointage",
        "dev_key_ph": "ID Technique (ex: Terminal_Porte1 ou Serial No)",
        "dev_name_ph": "Nom personnalisé (ex: Porte Principale)",
        "add_btn": "Ajouter",
        "save_btn": "Enregistrer",
        "dev_col_key": "ID Technique / IP d'origine",
        "dev_col_name": "Nom Personnalisé (Ex: Porte Principale, Entrepôt...)",
        "dev_col_last_seen": "Dernier Pointage Reçu",
        "dev_never_seen": "Aucun pointage reçu",
        "dev_none": "Aucun terminal détecté pour l'instant. Effectuez un pointage.",
        "dev_del_confirm": "Voulez-vous vraiment supprimer ce terminal ?",
        "emp_add_title": "Enregistrer un Nouvel Employé",
        "emp_badge": "Matricule / ID Badge",
        "emp_firstname": "Prénom",
        "emp_lastname": "Nom",
        "emp_dept": "Département",
        "emp_hourly_rate": "Taux horaire normal",
        "emp_ot_mult": "Multiplicateur heures sup.",
        "emp_currency": "Devise du salaire",
        "emp_sched": "Horaires de travail assignés (1 ou plusieurs)",
        "emp_save_btn": "Enregistrer l'employé",
        "emp_list_title": "Liste des Employés",
        "emp_summary_link": "Voir la synthèse globale",
        "emp_col_badge": "Matricule / Badge",
        "emp_col_fullname": "Nom & Prénom",
        "emp_col_dept": "Département",
        "emp_col_rate": "Taux / Sup.",
        "emp_col_sched": "Horaires assignés",
        "emp_col_status": "Statut",
        "emp_col_actions": "Actions",
        "emp_active": "Actif",
        "emp_inactive": "Inactif",
        "emp_none": "Aucun employé trouvé.",
        "emp_del_confirm": "Voulez-vous vraiment supprimer cet employé ?",
        "emp_edit_title": "Modifier un Employé - Hikvision",
        "emp_edit_header": "Modification d'un Employé",
        "emp_edit_sub": "Modifier les informations de",
        "emp_active_chk": "Employé actif",
        "cancel_btn": "Annuler",
        "rep_page_title": "Rapport Journalier - Hikvision",
        "rep_header": "Rapport Journalier Détaillé",
        "rep_filter_title": "Filtrer le rapport journalier",
        "start_date": "Date de début",
        "end_date": "Date de fin",
        "terminal": "Terminal",
        "all_terminals": "Tous les terminaux",
        "filter_btn": "Filtrer",
        "rep_detail_title": "Détail des pointages",
        "records": "enregistrements",
        "rep_none": "Aucun pointage trouvé pour cette période.",
        "date": "Date",
        "matricule": "Matricule",
        "employee": "Employé",
        "arrival": "Arrivée",
        "departure": "Départ",
        "hours": "Heures Service",
        "overtime": "Heures Sup.",
        "device": "Terminal",
        "status": "Statut de Conformité",
        "action": "Action",
        "missing": "Manquant",
        "late_missing": "Retard/Manquant",
        "absent_inc": "Absent (Incomplet)",
        "late": "En retard",
        "early_leave": "Sortie anticipée",
        "present_ok": "Présent (Conforme)",
        "non_compliant": "Non conforme",
        "punch_del_confirm": "Voulez-vous vraiment supprimer ce pointage ?",
        "export_excel": "Exporter Excel (.xlsx)",
        "print_pdf": "Imprimer / PDF",
        "sum_page_title": "Synthèse des Présences - Hikvision",
        "sum_header": "Synthèse Globale des Présences",
        "sum_filter_title": "Période de résumé du filtre",
        "sum_report_title": "Rapport de synthèse par employé",
        "collaborators": "employés",
        "sum_none": "Aucune donnée trouvée pour cette période.",
        "sum_present_days": "Jours Présents",
        "sum_absent_days": "Jours Absents",
        "sum_late_days": "Jours en Retard",
        "sum_worked_hours": "Heures de Service",
        "sum_overtime_hours": "Heures Supplémentaires",
        "sum_base_salary": "Salaire de Base",
        "sum_ot_salary": "Salaire Heures Sup.",
        "export_summary_excel": "Résumé d'exportation (.xlsx)",
        "unknown": "Inconnu",
        "excel_sheet_rep": "Rapport Pointage",
        "excel_sheet_sum": "Synthèse Présences",
        "excel_col_date": "Date",
        "excel_col_badge": "Matricule",
        "excel_col_emp": "Employé",
        "excel_col_dept": "Département",
        "excel_col_in": "Arrivée",
        "excel_col_out": "Départ",
        "excel_col_hours": "Heures de Service",
        "excel_col_overtime": "Heures Supplémentaires",
        "excel_col_total_hours": "Total Heures de Service",
        "excel_col_total_overtime": "Total Heures Supplémentaires",
        "excel_col_base_salary": "Salaire de Base",
        "excel_col_ot_salary": "Salaire Heures Sup.",
        "excel_col_dev": "Terminal",
        "excel_col_status": "Statut",
        "excel_col_present": "Jours Présents",
        "excel_col_absent": "Jours Absents",
        "excel_col_late": "Jours en Retard",
        "nav_matrix": "Grille Mensuelle",
        "mat_page_title": "Grille Mensuelle de Pointage - Hikvision",
        "mat_header": "Grille Mensuelle de Pointage",
        "mat_sheet_title": "Fiche de Pointage / Présence",
        "mat_period": "Période :",
        "mat_edit_date": "Date d'édition :",
        "mat_badge": "Matricule :",
        "mat_name": "Nom :",
        "mat_dept": "Département :",
        "mat_all_depts": "Tous les départements",
        "mat_search_label": "Nom ou Matricule",
        "mat_search_ph": "Rechercher par nom ou matricule...",
        "mat_reset": "Réinitialiser",
        "mat_legend": "Légende :",
        "mat_leg_ontime": "Entrée & sortie à l'heure",
        "mat_leg_sunday": "Dimanche",
        "mat_leg_holiday": "Jour férié",
        "mat_leg_other": "Retard / Sortie anticipée / Incomplet",
    },
    "en": {
        "login_title": "HR Login - Hikvision",
        "login_heading": "HR Portal",
        "login_subtitle": "Please sign in to access attendance tracking",
        "username": "Username",
        "password": "Password",
        "login_btn": "Sign in",
        "invalid_creds": "Invalid+credentials",
        "forbidden_role": "Access+restricted+to+HR+account",
        "sup_page_title": "Report Export - Supervisor",
        "sup_header": "Supervisor Portal - Export",
        "sup_heading": "Attendance Report Export",
        "sup_subtitle": "Select a date range to export the daily report (.xlsx)",
        "sup_export_btn": "Export Report (.xlsx)",
        "sup_notice": "This account is restricted strictly to exporting the report.",
        "dev_by": "Application developed by",
        "nav_brand": "Hikvision Attendance & Time Tracking",
        "nav_dashboard": "Dashboard",
        "nav_reports": "Daily Report",
        "nav_summary": "Employee Summary",
        "nav_logout": "Logout",
        "kpi_employees": "Registered Employees",
        "kpi_status": "System Status",
        "kpi_online": "Online 🟢",
        "kpi_devices": "Connected Devices",
        "detected": "detected",
        "import_title": "Import Employee List (Excel / CSV File)",
        "import_label": "Select a file (.xlsx, .xls, .csv)",
        "import_help": "Expected columns in your file:",
        "import_btn": "Import Employees",
        "sched_add_title": "Configure a Work Schedule",
        "sched_name": "Schedule name",
        "sched_name_ph": "e.g. Standard Shift, Night Shift",
        "sched_start": "Check-in time",
        "sched_end": "Check-out time",
        "sched_tol": "Late tolerance (minutes)",
        "emp_sched_help": "Hold Ctrl (or Cmd) to select multiple schedules",
        "emp_search_ph": "Search by badge ID, name or department...",
        "page_prev": "Previous",
        "page_next": "Next",
        "page_info": "Page",
        "tab_employees": "Employee Management",
        "tab_schedules": "Schedule Management",
        "tab_devices": "Device Management",
        "tab_import": "Excel / CSV Import",
        "sched_add_btn": "Add schedule",
        "sched_list_title": "Configured schedules",
        "sched_col_name": "Name",
        "sched_col_in": "Check-in",
        "sched_col_out": "Check-out",
        "sched_col_tol": "Tolerance",
        "sched_del_confirm": "Do you want to delete this schedule?",
        "dev_title": "Manage & Manually Add Attendance Devices",
        "dev_key_ph": "Technical ID (e.g. Terminal_Door1 or Serial No)",
        "dev_name_ph": "Friendly name (e.g. Main Door)",
        "add_btn": "Add",
        "save_btn": "Save",
        "dev_col_key": "Technical ID / Source IP",
        "dev_col_name": "Friendly Name (e.g. Main Door, Warehouse...)",
        "dev_col_last_seen": "Last Punch Received",
        "dev_never_seen": "No punch received yet",
        "dev_none": "No device detected yet. Perform a punch.",
        "dev_del_confirm": "Are you sure you want to delete this device?",
        "emp_add_title": "Register a New Employee",
        "emp_badge": "Employee ID / Badge ID",
        "emp_firstname": "First name",
        "emp_lastname": "Last name",
        "emp_dept": "Department",
        "emp_hourly_rate": "Regular hourly rate",
        "emp_ot_mult": "Overtime multiplier",
        "emp_currency": "Salary currency",
        "emp_sched": "Assigned work schedules (1 or more)",
        "emp_save_btn": "Save employee",
        "emp_list_title": "Employee List",
        "emp_summary_link": "View global summary",
        "emp_col_badge": "Employee ID / Badge",
        "emp_col_fullname": "Full Name",
        "emp_col_dept": "Department",
        "emp_col_rate": "Rate / OT",
        "emp_col_sched": "Assigned schedules",
        "emp_col_status": "Status",
        "emp_col_actions": "Actions",
        "emp_active": "Active",
        "emp_inactive": "Inactive",
        "emp_none": "No employees found.",
        "emp_del_confirm": "Are you sure you want to delete this employee?",
        "emp_edit_title": "Edit Employee - Hikvision",
        "emp_edit_header": "Edit Employee",
        "emp_edit_sub": "Update information for",
        "emp_active_chk": "Active employee",
        "cancel_btn": "Cancel",
        "rep_page_title": "Daily Report - Hikvision",
        "rep_header": "Detailed Daily Report",
        "rep_filter_title": "Filter daily report",
        "start_date": "Start date",
        "end_date": "End date",
        "terminal": "Device",
        "all_terminals": "All devices",
        "filter_btn": "Filter",
        "rep_detail_title": "Attendance details",
        "records": "records",
        "rep_none": "No attendance records found for this period.",
        "date": "Date",
        "matricule": "Employee ID",
        "employee": "Employee",
        "arrival": "Check-in",
        "departure": "Check-out",
        "hours": "Service Hours",
        "overtime": "Overtime",
        "device": "Device",
        "status": "Compliance Status",
        "action": "Action",
        "missing": "Missing",
        "late_missing": "Late/Missing",
        "absent_inc": "Absent (Incomplete)",
        "late": "Late",
        "early_leave": "Early departure",
        "present_ok": "Present (Compliant)",
        "non_compliant": "Non-compliant",
        "punch_del_confirm": "Are you sure you want to delete this attendance log?",
        "export_excel": "Export Excel (.xlsx)",
        "print_pdf": "Print / PDF",
        "sum_page_title": "Attendance Summary - Hikvision",
        "sum_header": "Global Attendance Summary",
        "sum_filter_title": "Filter summary period",
        "sum_report_title": "Summary Report by Employee",
        "collaborators": "employees",
        "sum_none": "No data found for this period.",
        "sum_present_days": "Present Days",
        "sum_absent_days": "Absent Days",
        "sum_late_days": "Late Days",
        "sum_worked_hours": "Service Hours",
        "sum_overtime_hours": "Overtime Hours",
        "sum_base_salary": "Base Salary",
        "sum_ot_salary": "Overtime Pay",
        "export_summary_excel": "Export Summary (.xlsx)",
        "unknown": "Unknown",
        "excel_sheet_rep": "Attendance Report",
        "excel_sheet_sum": "Attendance Summary",
        "excel_col_date": "Date",
        "excel_col_badge": "Employee ID",
        "excel_col_emp": "Employee",
        "excel_col_dept": "Department",
        "excel_col_in": "Check-in",
        "excel_col_out": "Check-out",
        "excel_col_hours": "Service Hours",
        "excel_col_overtime": "Overtime Hours",
        "excel_col_total_hours": "Total Service Hours",
        "excel_col_total_overtime": "Total Overtime Hours",
        "excel_col_base_salary": "Base Salary",
        "excel_col_ot_salary": "Overtime Pay",
        "excel_col_dev": "Device",
        "excel_col_status": "Status",
        "excel_col_present": "Present Days",
        "excel_col_absent": "Absent Days",
        "excel_col_late": "Late Days",
        "nav_matrix": "Monthly Grid",
        "mat_page_title": "Monthly Attendance Grid - Hikvision",
        "mat_header": "Monthly Attendance Grid",
        "mat_sheet_title": "Attendance Record Sheet",
        "mat_period": "Period:",
        "mat_edit_date": "Issue Date:",
        "mat_badge": "Employee ID:",
        "mat_name": "Name:",
        "mat_dept": "Department:",
        "mat_all_depts": "All departments",
        "mat_search_label": "Name or Employee ID",
        "mat_search_ph": "Search by name or employee ID...",
        "mat_reset": "Reset",
        "mat_legend": "Legend:",
        "mat_leg_ontime": "On-time check-in & check-out",
        "mat_leg_sunday": "Sunday",
        "mat_leg_holiday": "Public holiday",
        "mat_leg_other": "Late / Early departure / Incomplete",
    },
}


def get_lang(request: Request, lang_cookie: str = None) -> str:
    q_lang = (request.query_params.get("lang") or "").lower()
    if q_lang in ("fr", "en"):
        return q_lang
    c_lang = (lang_cookie or "").lower()
    if c_lang in ("fr", "en"):
        return c_lang
    return "fr"


def tr(key: str, lang: str = "fr") -> str:
    return TRANSLATIONS.get(lang, TRANSLATIONS["fr"]).get(key, TRANSLATIONS["fr"].get(key, key))


def esc(val) -> str:
    return html_lib.escape(str(val or ""), quote=True)


def lang_switcher_html(lang: str = "fr") -> str:
    fr_cls = "btn-light fw-bold" if lang == "fr" else "btn-outline-light"
    en_cls = "btn-light fw-bold" if lang == "en" else "btn-outline-light"
    return f"""
    <div class="btn-group btn-group-sm" role="group" aria-label="Language">
        <a href="/set-lang/fr" class="btn {fr_cls}">FR</a>
        <a href="/set-lang/en" class="btn {en_cls}">EN</a>
    </div>
    """


def login_lang_switcher_html(lang: str = "fr") -> str:
    fr_cls = "btn-primary fw-bold" if lang == "fr" else "btn-outline-secondary"
    en_cls = "btn-primary fw-bold" if lang == "en" else "btn-outline-secondary"
    return f"""
    <div class="d-flex justify-content-end mb-2">
        <div class="btn-group btn-group-sm" role="group" aria-label="Language">
            <a href="/set-lang/fr" class="btn {fr_cls}">FR</a>
            <a href="/set-lang/en" class="btn {en_cls}">EN</a>
        </div>
    </div>
    """


@app.get("/set-lang/{lang_code}")
async def set_language(lang_code: str, request: Request):
    target_lang = lang_code.lower() if lang_code.lower() in ("fr", "en") else "fr"
    referer = request.headers.get("referer") or "/"
    response = RedirectResponse(url=referer, status_code=303)
    response.set_cookie(key="lang", value=target_lang, httponly=False, max_age=60 * 60 * 24 * 365)
    return response


# Route directe pour servir le logo ABS
@app.get("/static/logo.png")
async def get_logo():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    logo_path = os.path.join(base_dir, "static", "logo.png")
    if os.path.exists(logo_path):
        return FileResponse(logo_path)
    return Response(status_code=404)


# Comptes configurables par variables d'environnement.
DRH_USERNAME = os.getenv("ATTENDANCE_DRH_USERNAME", "drh")
DRH_PASSWORD = os.getenv("ATTENDANCE_DRH_PASSWORD", "password123")
SUPERVISOR_USERNAME = os.getenv("ATTENDANCE_SUPERVISOR_USERNAME", "superviseur")
SUPERVISOR_PASSWORD = os.getenv("ATTENDANCE_SUPERVISOR_PASSWORD", "password123")
LECTEUR_USERNAME = os.getenv("ATTENDANCE_VIEWER_USERNAME", "lecteur")
LECTEUR_PASSWORD = os.getenv("ATTENDANCE_VIEWER_PASSWORD", "password123")
DEFAULT_HOURLY_RATE = float(os.getenv("ATTENDANCE_DEFAULT_HOURLY_RATE", "0.0"))
DEFAULT_OT_MULTIPLIER = float(os.getenv("ATTENDANCE_DEFAULT_OT_MULTIPLIER", "1.5"))
SALARY_CURRENCY = os.getenv("ATTENDANCE_SALARY_CURRENCY", "CDF")
ALLOWED_CURRENCIES = ("CDF", "USD", "EUR")
LOCAL_TZ = ZoneInfo("Africa/Kinshasa")

# Jours fériés fixes (mois, jour) - RDC
FIXED_ANNUAL_HOLIDAYS = {
    (1, 1): "Nouvel An",
    (1, 4): "Martyrs de l'Indépendance",
    (1, 16): "Héros National Laurent-Désiré Kabila",
    (1, 17): "Héros National Patrice Emery Lumumba",
    (5, 1): "Fête du Travail",
    (5, 17): "Journée des Forces Armées",
    (6, 30): "Fête de l'Indépendance",
    (8, 1): "Fête des Parents",
    (12, 25): "Noël",
}


def _coerce_currency(val, default_currency: str = None) -> str:
    fallback = (default_currency or SALARY_CURRENCY or "CDF").strip().upper()
    if val is None:
        return fallback
    cleaned = str(val).strip().upper()
    return cleaned if cleaned else fallback


def currency_options_html(selected_currency: str = None) -> str:
    active = _coerce_currency(selected_currency, SALARY_CURRENCY)
    options = []
    for curr in ALLOWED_CURRENCIES:
        sel = "selected" if curr == active else ""
        options.append(f'<option value="{esc(curr)}" {sel}>{esc(curr)}</option>')
    if active not in ALLOWED_CURRENCIES:
        options.append(f'<option value="{esc(active)}" selected>{esc(active)}</option>')
    return "\n".join(options)


def get_session_role(drh_session: str = None) -> str:
    if drh_session == "drh":
        return "drh"
    if drh_session == "supervisor":
        return "supervisor"
    if drh_session == "viewer":
        return "viewer"
    return None


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("""
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = %s
        ) AS exists_flag
    """, (table_name,))
    res = cursor.fetchone()
    return bool(res and res.get("exists_flag"))


# Fonction utilitaire pour initialiser les tables et horaires par défaut
def init_database_tables():
    conn = None
    try:
        conn = get_db_connection()
        conn.autocommit = False
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS employees (
                    badge_or_card_id VARCHAR(100) PRIMARY KEY,
                    first_name VARCHAR(100),
                    last_name VARCHAR(100),
                    department VARCHAR(100),
                    hourly_rate DOUBLE PRECISION DEFAULT 0,
                    overtime_multiplier DOUBLE PRECISION DEFAULT 1.5,
                    salary_currency VARCHAR(10) DEFAULT 'CDF',
                    is_active BOOLEAN DEFAULT TRUE
                )
            """)

            if _table_exists(cursor, "employees"):
                cursor.execute("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'hourly_rate'
                """)
                if not cursor.fetchone():
                    cursor.execute("""
                        ALTER TABLE employees ADD COLUMN hourly_rate DOUBLE PRECISION DEFAULT 0
                    """)

                cursor.execute("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'overtime_multiplier'
                """)
                if not cursor.fetchone():
                    cursor.execute("""
                        ALTER TABLE employees ADD COLUMN overtime_multiplier DOUBLE PRECISION DEFAULT 1.5
                    """)

                cursor.execute("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'salary_currency'
                """)
                if not cursor.fetchone():
                    cursor.execute("""
                        ALTER TABLE employees ADD COLUMN salary_currency VARCHAR(10) DEFAULT 'CDF'
                    """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS attendance_raw_logs (
                    id SERIAL PRIMARY KEY,
                    badge_or_card_id VARCHAR(100),
                    punch_timestamp TIMESTAMP,
                    device_id VARCHAR(100),
                    punch_type VARCHAR(20) DEFAULT 'IN'
                )
            """)

            # Nettoyage éventuel des doublons exacts avant création de l'index unique (mode hors-ligne / rejeu)
            cursor.execute("""
                DELETE FROM attendance_raw_logs a
                USING attendance_raw_logs b
                WHERE a.id > b.id
                  AND a.badge_or_card_id = b.badge_or_card_id
                  AND a.punch_timestamp = b.punch_timestamp
                  AND COALESCE(a.device_id, '') = COALESCE(b.device_id, '')
            """)
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_raw_logs_event
                ON attendance_raw_logs (badge_or_card_id, punch_timestamp, device_id)
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS devices_mapping (
                    device_key VARCHAR(100) PRIMARY KEY,
                    friendly_name VARCHAR(100) NOT NULL
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS work_schedules (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    start_time TIME NOT NULL,
                    end_time TIME NOT NULL,
                    late_tolerance_minutes INT DEFAULT 30
                )
            """)

            cursor.execute("SELECT COUNT(*) as cnt FROM work_schedules")
            res = cursor.fetchone()
            if res and res['cnt'] == 0:
                cursor.execute("""
                    INSERT INTO work_schedules (name, start_time, end_time, late_tolerance_minutes)
                    VALUES
                        ('Horaire Standard (08:00 - 17:00)', '08:00:00', '17:00:00', 30)
                """)

            if _table_exists(cursor, "employees"):
                cursor.execute("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'schedule_id'
                """)
                if not cursor.fetchone():
                    cursor.execute("""
                        ALTER TABLE employees ADD COLUMN schedule_id INT REFERENCES work_schedules(id)
                    """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS employee_schedules (
                    badge_or_card_id VARCHAR(100) REFERENCES employees(badge_or_card_id) ON DELETE CASCADE,
                    schedule_id INT REFERENCES work_schedules(id) ON DELETE CASCADE,
                    PRIMARY KEY (badge_or_card_id, schedule_id)
                )
            """)

            cursor.execute("""
                INSERT INTO employee_schedules (badge_or_card_id, schedule_id)
                SELECT badge_or_card_id, schedule_id
                FROM employees
                WHERE schedule_id IS NOT NULL
                ON CONFLICT DO NOTHING
            """)

            # Table des jours fériés configurables (en plus des jours fériés fixes annuels)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS public_holidays (
                    holiday_date DATE PRIMARY KEY,
                    label VARCHAR(150) NOT NULL
                )
            """)

        conn.commit()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"Erreur initialisation tables BDD : {e}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# LOGIQUE HORAIRE PAR EMPLOYÉ (MATIN/JOUR vs SOIR/NUIT), HEURES SUP. & SALAIRE
# ---------------------------------------------------------------------------
def _coerce_time(val, default_t: time) -> time:
    if isinstance(val, time):
        return val
    if isinstance(val, datetime):
        return val.time()
    if isinstance(val, str) and val.strip():
        parts = val.strip().split(":")
        try:
            h = int(parts[0])
            m = int(parts[1]) if len(parts) > 1 else 0
            s = int(float(parts[2])) if len(parts) > 2 else 0
            return time(h, m, s)
        except Exception:
            return default_t
    return default_t


def _coerce_float(val, default_v: float) -> float:
    if val is None:
        return default_v
    try:
        if isinstance(val, str):
            val = val.replace(",", ".").strip()
            if not val:
                return default_v
        f = float(val)
        return f if f >= 0 else default_v
    except Exception:
        return default_v


def _parse_iso_date(val: str) -> date:
    try:
        return date.fromisoformat(str(val).strip())
    except Exception:
        return date.today()


def is_overnight_schedule(start_t: time, end_t: time) -> bool:
    """Retourne True si l'horaire chevauche minuit (ex: Soir/Nuit 17:30 -> 07:30)."""
    return end_t <= start_t


# Règles d'affectation des pointages aux horaires (ajustables)
EARLY_ARRIVAL_WINDOW = timedelta(hours=4)   # arrivée acceptée jusqu'à 4h avant le début
MAX_LATE_DEPARTURE = timedelta(hours=8)     # sortie acceptée jusqu'à 8h après la fin
DUPLICATE_PUNCH_WINDOW = timedelta(minutes=5)  # double badgeage ignoré


def build_shift(sched: dict, shift_date: date) -> dict:
    """Construit l'occurrence d'un horaire pour une date de début donnée."""
    st = _coerce_time(sched.get("start_time"), time(8, 0))
    et = _coerce_time(sched.get("end_time"), time(17, 0))
    tol = sched.get("late_tolerance_minutes")
    overnight = is_overnight_schedule(st, et)
    end_date = shift_date + timedelta(days=1) if overnight else shift_date
    return {
        "date": shift_date,
        "start": datetime.combine(shift_date, st),
        "end": datetime.combine(end_date, et),
        "tolerance": 30 if tol is None else tol,
        "is_overnight": overnight,
    }


def match_shift(schedules_list, ts: datetime) -> dict:
    """
    Choisit l'horaire (et sa date de début) auquel appartient un premier pointage.
    1) Parmi les horaires dont la plage [début - 4h, fin[ contient le pointage : le début le plus proche.
    2) Sinon : l'horaire dont la plage officielle est la plus proche.
    """
    scheds = schedules_list or [{"start_time": time(8, 0), "end_time": time(17, 0)}]
    shifts = [
        build_shift(s, ts.date() + timedelta(days=offset))
        for s in scheds
        for offset in (-1, 0, 1)
    ]
    covering = [x for x in shifts if x["start"] - EARLY_ARRIVAL_WINDOW <= ts < x["end"]]
    if covering:
        return min(covering, key=lambda x: abs(ts - x["start"]))
    return min(shifts, key=lambda x: max(x["start"] - ts, ts - x["end"]))


def shift_departure_limit(shift: dict) -> datetime:
    """Dernier instant où un pointage peut encore appartenir à ce shift."""
    next_arrival = shift["start"] + timedelta(days=1) - EARLY_ARRIVAL_WINDOW
    return min(shift["end"] + MAX_LATE_DEPARTURE, next_arrival)


def evaluate_shift_compliance(
    check_in: datetime,
    check_out: datetime,
    shift: dict
) -> dict:
    """
    Évalue de manière centralisée la conformité d'un shift :
    - is_complete : True si arrivée et sortie distinctes sont présentes
    - is_arrival_valid : True si arrivée <= début + tolérance
    - is_departure_valid : True si sortie >= fin prévue du shift
    - is_compliant : True si complet, à l'heure à l'arrivée et au départ
    """
    sched_start_dt = shift["start"]
    sched_end_dt = shift["end"]
    tolerance = shift.get("tolerance", 30)
    is_overnight = shift.get("is_overnight", False)
    max_arrival_dt = sched_start_dt + timedelta(minutes=tolerance)

    if not check_in:
        return {
            "is_complete": False,
            "is_arrival_valid": False,
            "is_departure_valid": False,
            "is_compliant": False,
        }

    is_arrival_valid = check_in <= max_arrival_dt

    if not check_out or check_out <= check_in:
        return {
            "is_complete": False,
            "is_arrival_valid": is_arrival_valid,
            "is_departure_valid": False,
            "is_compliant": False,
        }

    check_out_dt = check_out + timedelta(days=1) if (is_overnight and check_out < check_in) else check_out
    is_departure_valid = check_out_dt >= sched_end_dt

    return {
        "is_complete": True,
        "is_arrival_valid": is_arrival_valid,
        "is_departure_valid": is_departure_valid,
        "is_compliant": bool(is_arrival_valid and is_departure_valid),
    }


def load_employee_schedules_map(cursor) -> dict:
    """Charge tous les horaires assignés à chaque employé par matricule."""
    sched_map = {}
    cursor.execute("""
        SELECT es.badge_or_card_id, ws.id, ws.name, ws.start_time, ws.end_time, ws.late_tolerance_minutes
        FROM employee_schedules es
        JOIN work_schedules ws ON es.schedule_id = ws.id
        ORDER BY ws.id ASC
    """)
    for row in cursor.fetchall():
        sched_map.setdefault(row["badge_or_card_id"], []).append(row)

    cursor.execute("""
        SELECT e.badge_or_card_id, ws.id, ws.name, ws.start_time, ws.end_time, ws.late_tolerance_minutes
        FROM employees e
        JOIN work_schedules ws ON e.schedule_id = ws.id
        WHERE e.schedule_id IS NOT NULL
    """)
    for row in cursor.fetchall():
        badge = row["badge_or_card_id"]
        if badge not in sched_map:
            sched_map[badge] = [row]

    return sched_map


def load_employee_pay_map(cursor) -> dict:
    """Charge les paramètres de rémunération (taux horaire, multiplicateur heures sup. et devise) par matricule."""
    pay_map = {}
    cursor.execute("""
        SELECT badge_or_card_id, hourly_rate, overtime_multiplier, salary_currency
        FROM employees
    """)
    for row in cursor.fetchall():
        pay_map[row["badge_or_card_id"]] = {
            "hourly_rate": _coerce_float(row.get("hourly_rate"), DEFAULT_HOURLY_RATE),
            "overtime_multiplier": _coerce_float(row.get("overtime_multiplier"), DEFAULT_OT_MULTIPLIER),
            "salary_currency": _coerce_currency(row.get("salary_currency"), SALARY_CURRENCY),
        }
    return pay_map


def load_holidays_map(cursor, start_date: date, end_date: date) -> dict[date, str]:
    """
    Charge les jours fériés sur l'intervalle [start_date, end_date] :
    - Combine les jours fériés annuels fixes (FIXED_ANNUAL_HOLIDAYS)
    - Et les jours fériés enregistrés dans la table public_holidays
    """
    holidays: dict[date, str] = {}
    cur = start_date
    while cur <= end_date:
        key_md = (cur.month, cur.day)
        if key_md in FIXED_ANNUAL_HOLIDAYS:
            holidays[cur] = FIXED_ANNUAL_HOLIDAYS[key_md]
        cur += timedelta(days=1)

    try:
        cursor.execute(
            """
            SELECT holiday_date, label
            FROM public_holidays
            WHERE holiday_date BETWEEN %s AND %s
            """,
            (start_date, end_date),
        )
        for row in cursor.fetchall():
            h_date = row["holiday_date"]
            if isinstance(h_date, datetime):
                h_date = h_date.date()
            holidays[h_date] = row["label"]
    except Exception:
        pass

    return holidays


def group_logs_by_shift(raw_logs, emp_scheds_lookup, start_date_str: str = None, end_date_str: str = None):
    """
    Regroupe les pointages en shifts, employé par employé et dans l'ordre chronologique.
    - Ignore les doublons consécutifs dans la fenêtre DUPLICATE_PUNCH_WINDOW (comparé au dernier pointage retenu).
    - Le premier pointage fixe l'horaire ; les suivants restent dans ce shift jusqu'à sa limite de sortie.
    - La date d'un shift est celle de son début (un shift de nuit appartient au soir).
    """
    sorted_logs = sorted(raw_logs, key=lambda r: r["exact_punch"])
    grouped = {}
    open_groups = {}

    for r in sorted_logs:
        badge = r["badge_or_card_id"]
        ts = r["exact_punch"]
        if not badge or ts is None:
            continue

        group = open_groups.get(badge)

        if group is not None and ts <= shift_departure_limit(group["shift"]):
            last_ts = group["timestamps"][-1][1]
            if timedelta(0) <= (ts - last_ts) <= DUPLICATE_PUNCH_WINDOW:
                continue

        if group is None or ts > shift_departure_limit(group["shift"]):
            assigned_list = list(emp_scheds_lookup.get(badge) or [])
            if not assigned_list and r.get("schedule_start"):
                assigned_list = [{
                    "start_time": r["schedule_start"],
                    "end_time": r["schedule_end"],
                    "late_tolerance_minutes": r.get("late_tolerance_minutes"),
                }]

            shift = match_shift(assigned_list, ts)
            key = (badge, str(shift["date"]), shift["start"])
            group = grouped.setdefault(key, {
                "badge_or_card_id": badge,
                "first_name": r.get("first_name", ""),
                "last_name": r.get("last_name", ""),
                "department": r.get("department", "-"),
                "punch_date": shift["date"],
                "shift": shift,
                "device_id": r.get("device_id"),
                "timestamps": [],
            })
            open_groups[badge] = group

        group["timestamps"].append((r.get("id"), ts, r.get("device_id")))

    if start_date_str and end_date_str:
        s_bound = _parse_iso_date(start_date_str)
        e_bound = _parse_iso_date(end_date_str)
        grouped = {
            k: v for k, v in grouped.items()
            if s_bound <= v["punch_date"] <= e_bound
        }

    return grouped


def build_monthly_matrix_data(
    cursor,
    start_date_str: str,
    end_date_str: str,
    unknown_label: str = "Inconnu",
    department_filter: str = None,
    search_filter: str = None,
):
    """
    Construit la grille matricielle (employés x jours de la période) :
    - Liste ordonnée des dates de start_date à end_date (jusqu'à 31 jours)
    - Liste des départements distincts pour le filtre
    - Dictionnaire des jours fériés sur la période
    - Pour chaque employé filtré, ses pointages et son statut de ponctualité par jour :
      {"in": "07:55", "out": "17:05", "is_ontime": True}
    """
    s_date = _parse_iso_date(start_date_str)
    e_date = _parse_iso_date(end_date_str)
    if e_date < s_date:
        e_date = s_date

    days_list = []
    cur = s_date
    while cur <= e_date and len(days_list) < 31:
        days_list.append(cur)
        cur += timedelta(days=1)

    holidays_map = load_holidays_map(cursor, s_date, days_list[-1] if days_list else e_date)
    emp_scheds_lookup = load_employee_schedules_map(cursor)

    # Liste des départements existants pour alimenter le menu déroulant
    cursor.execute("""
        SELECT DISTINCT TRIM(department) AS dept
        FROM employees
        WHERE department IS NOT NULL AND TRIM(department) <> ''
        ORDER BY dept ASC
    """)
    departments_list = [row["dept"] for row in cursor.fetchall()]

    # Requête employés avec filtres département et recherche nom/matricule
    emp_sql = """
        SELECT badge_or_card_id, first_name, last_name, department
        FROM employees
        WHERE COALESCE(is_active, TRUE) = TRUE
    """
    emp_params = []
    clean_dept = (department_filter or "").strip()
    clean_search = (search_filter or "").strip()

    if clean_dept:
        emp_sql += " AND TRIM(COALESCE(department, '')) = %s"
        emp_params.append(clean_dept)

    if clean_search:
        like_term = f"%{clean_search}%"
        emp_sql += """
            AND (
                badge_or_card_id ILIKE %s
                OR COALESCE(first_name, '') ILIKE %s
                OR COALESCE(last_name, '') ILIKE %s
                OR (COALESCE(first_name, '') || ' ' || COALESCE(last_name, '')) ILIKE %s
            )
        """
        emp_params.extend([like_term, like_term, like_term, like_term])

    emp_sql += " ORDER BY badge_or_card_id ASC"
    cursor.execute(emp_sql, tuple(emp_params))
    employees_rows = cursor.fetchall()

    extended_start = (s_date - timedelta(days=2)).isoformat()
    extended_end = (e_date + timedelta(days=1)).isoformat()

    cursor.execute("""
        SELECT
            l.id,
            l.badge_or_card_id,
            COALESCE(e.first_name, %s) as first_name,
            COALESCE(e.last_name, '') as last_name,
            COALESCE(e.department, '-') as department,
            s.start_time as schedule_start,
            s.end_time as schedule_end,
            s.late_tolerance_minutes,
            DATE(l.punch_timestamp) as punch_date,
            l.punch_timestamp as exact_punch,
            l.device_id
        FROM attendance_raw_logs l
        LEFT JOIN employees e ON l.badge_or_card_id = e.badge_or_card_id
        LEFT JOIN work_schedules s ON e.schedule_id = s.id
        WHERE DATE(l.punch_timestamp) BETWEEN %s AND %s
        ORDER BY l.punch_timestamp ASC
    """, (unknown_label, extended_start, extended_end))
    raw_logs = cursor.fetchall()

    grouped_shifts = group_logs_by_shift(raw_logs, emp_scheds_lookup, s_date.isoformat(), e_date.isoformat())

    matrix = {}
    for emp in employees_rows:
        b = emp["badge_or_card_id"]
        matrix[b] = {
            "badge": b,
            "name": f"{emp.get('first_name') or ''} {emp.get('last_name') or ''}".strip(),
            "department": emp.get("department") or "-",
            "days": {}
        }

    has_active_filter = bool(clean_dept or clean_search)

    for _, info in grouped_shifts.items():
        b = info["badge_or_card_id"]
        emp_dept = info.get("department") or "-"
        emp_name = f"{info.get('first_name') or ''} {info.get('last_name') or ''}".strip()

        if b not in matrix:
            # Si un filtre est actif, on n'ajoute pas les badges inconnus qui ne correspondent pas aux critères
            if has_active_filter:
                if clean_dept and emp_dept.strip() != clean_dept:
                    continue
                if clean_search and (
                    clean_search.lower() not in str(b).lower()
                    and clean_search.lower() not in emp_name.lower()
                ):
                    continue
            matrix[b] = {
                "badge": b,
                "name": emp_name,
                "department": emp_dept,
                "days": {}
            }

        sorted_ts = sorted(info["timestamps"], key=lambda x: x[1])
        cin = sorted_ts[0][1]
        cout = sorted_ts[-1][1] if len(sorted_ts) > 1 else None
        shift = info["shift"]
        compliance = evaluate_shift_compliance(cin, cout, shift)

        p_date = info["punch_date"]
        matrix[b]["days"][p_date] = {
            "in": cin.strftime("%H:%M") if cin else "",
            "out": cout.strftime("%H:%M") if cout else "",
            "is_ontime": bool(compliance["is_compliant"]),
            "is_complete": bool(compliance["is_complete"]),
        }

    return days_list, list(matrix.values()), s_date, e_date, departments_list, holidays_map


def compute_service_and_overtime(
    check_in: datetime,
    check_out: datetime,
    sched_start_dt: datetime,
    sched_end_dt: datetime,
    is_overnight: bool
) -> tuple[int, int]:
    """
    Calcule en secondes :
    - service_seconds : uniquement la durée effectuée DANS la plage [sched_start_dt, sched_end_dt].
    - overtime_seconds : la durée effectuée EN DEHORS de la plage officielle (avant sched_start_dt et/ou après sched_end_dt).
    """
    check_out_dt = check_out
    if is_overnight and check_out_dt < check_in:
        check_out_dt = check_out_dt + timedelta(days=1)

    if check_out_dt <= check_in:
        return 0, 0

    # 1) Heures de service : strictement bornées par [sched_start_dt, sched_end_dt]
    effective_start = max(check_in, sched_start_dt)
    effective_end = min(check_out_dt, sched_end_dt)
    service_seconds = max(0, int((effective_end - effective_start).total_seconds()))

    # 2) Heures supplémentaires : dépassement avant l'heure de début + dépassement après l'heure de fin
    early_overtime = max(0, int((min(check_out_dt, sched_start_dt) - check_in).total_seconds()))
    late_overtime = max(0, int((check_out_dt - max(check_in, sched_end_dt)).total_seconds()))
    overtime_seconds = early_overtime + late_overtime

    return service_seconds, overtime_seconds


def compute_salary_breakdown(
    service_seconds: int,
    overtime_seconds: int,
    hourly_rate: float,
    overtime_multiplier: float
) -> tuple[float, float]:
    """
    Calcule séparément :
    - base_salary : rémunération stricte des heures de service
    - overtime_salary : rémunération distincte des heures supplémentaires
    """
    rate = max(0.0, float(hourly_rate or 0.0))
    mult = max(0.0, float(overtime_multiplier if overtime_multiplier is not None else DEFAULT_OT_MULTIPLIER))
    base_salary = round((max(0, int(service_seconds)) / 3600.0) * rate, 2)
    overtime_salary = round((max(0, int(overtime_seconds)) / 3600.0) * rate * mult, 2)
    return base_salary, overtime_salary


def format_salary_amount(amount: float, currency: str = None) -> str:
    curr = _coerce_currency(currency, SALARY_CURRENCY)
    formatted = f"{amount:,.2f}".replace(",", " ")
    return f"{formatted} {curr}".strip()


def format_duration_hm(total_seconds: int) -> str:
    hrs = total_seconds // 3600
    mins = (total_seconds % 3600) // 60
    return f"{hrs}h {mins:02d}m"


def extract_event_timestamp(payload_obj, raw_text: str) -> datetime:
    """
    Extrait l'horodatage réel de l'événement envoyé par le terminal Hikvision
    (utile notamment lors d'un renvoi après coupure réseau).
    Repli sur l'heure locale Africa/Kinshasa si absent ou invalide.
    """
    candidates = []

    def collect_dt(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("dateTime", "time", "eventTime", "punchTime") and isinstance(v, str) and v.strip():
                    candidates.append(v.strip())
                else:
                    collect_dt(v)
        elif isinstance(obj, list):
            for item in obj:
                collect_dt(item)

    if isinstance(payload_obj, (dict, list)):
        collect_dt(payload_obj)

    for m in re.findall(r'"(?:dateTime|eventTime|punchTime)"\s*:\s*"([^"]+)"', raw_text):
        candidates.append(m.strip())

    for m_xml in re.findall(r'<(?:dateTime|eventTime|punchTime)>([^<]+)</(?:dateTime|eventTime|punchTime)>', raw_text):
        candidates.append(m_xml.strip())

    for raw_dt in candidates:
        try:
            dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                dt = dt.astimezone(LOCAL_TZ).replace(tzinfo=None)
            return dt
        except Exception:
            continue

    return datetime.now(LOCAL_TZ).replace(tzinfo=None)


@app.on_event("startup")
async def startup_event():
    init_database_tables()


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str = None, lang: str = Cookie(None)):
    current_lang = get_lang(request, lang)
    error_html = f'<div class="alert alert-danger py-2 mb-3 text-center small">{esc(error)}</div>' if error else ''
    html_content = f"""
    <!DOCTYPE html>
    <html lang="{current_lang}">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{tr("login_title", current_lang)}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
        <style>
            body {{
                background:
                    radial-gradient(circle at 15% 15%, rgba(215,25,32,.22), transparent 32%),
                    linear-gradient(135deg, #111c30 0%, #263651 55%, #39465a 100%);
                height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }}
            .login-card {{
                width: 100%;
                max-width: 420px;
                border: none;
                border-radius: 16px;
                box-shadow: 0 10px 25px rgba(0,0,0,0.3);
                background: #ffffff;
            }}
            .logo-container img {{
                max-height: 80px;
                width: auto;
                object-fit: contain;
            }}
            .developer-footer {{
                border-top: 1px solid #f1f5f9;
                padding-top: 15px;
                margin-top: 20px;
                font-size: 0.8rem;
                color: #64748b;
            }}
        </style>
    </head>
    <body>
        <div class="card login-card p-4">
            {login_lang_switcher_html(current_lang)}
            <div class="text-center mb-4 logo-container">
                <img src="/static/logo.png" alt="Logo ABS" class="mb-3">
                <h4 class="fw-bold text-dark">{tr("login_heading", current_lang)}</h4>
                <p class="text-muted small">{tr("login_subtitle", current_lang)}</p>
            </div>
            {error_html}
            <form action="/login" method="POST">
                <div class="mb-3">
                    <label class="form-label text-secondary small fw-bold">{tr("username", current_lang)}</label>
                    <div class="input-group">
                        <span class="input-group-text bg-light"><i class="fa-solid fa-user text-muted"></i></span>
                        <input type="text" class="form-control" name="username" placeholder="ex: drh, superviseur ou lecteur" required>
                    </div>
                </div>
                <div class="mb-4">
                    <label class="form-label text-secondary small fw-bold">{tr("password", current_lang)}</label>
                    <div class="input-group">
                        <span class="input-group-text bg-light"><i class="fa-solid fa-lock text-muted"></i></span>
                        <input type="password" class="form-control" name="password" placeholder="••••••••" required>
                    </div>
                </div>
                <button type="submit" class="btn btn-primary w-100 py-2 fw-semibold shadow-sm"><i class="fa-solid fa-right-to-bracket me-2"></i> {tr("login_btn", current_lang)}</button>
            </form>

            <div class="text-center developer-footer">
                <i class="fa-solid fa-code me-1 text-primary"></i> {tr("dev_by", current_lang)} <strong>Ir Jonathan LUKOKI</strong>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


@app.post("/login")
async def login_action(request: Request, username: str = Form(...), password: str = Form(...), lang: str = Cookie(None)):
    current_lang = get_lang(request, lang)
    if username == DRH_USERNAME and password == DRH_PASSWORD:
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie(key="drh_session", value="drh", httponly=True)
        return response
    elif username == SUPERVISOR_USERNAME and password == SUPERVISOR_PASSWORD:
        response = RedirectResponse(url="/supervisor", status_code=303)
        response.set_cookie(key="drh_session", value="supervisor", httponly=True)
        return response
    elif username == LECTEUR_USERNAME and password == LECTEUR_PASSWORD:
        response = RedirectResponse(url="/viewer-export", status_code=303)
        response.set_cookie(key="drh_session", value="viewer", httponly=True)
        return response
    else:
        msg = tr("invalid_creds", current_lang)
        return RedirectResponse(url=f"/login?error={msg}", status_code=303)


@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(key="drh_session")
    return response


def render_restricted_export_page(current_lang: str, start_date: str = None, end_date: str = None) -> HTMLResponse:
    today_str = date.today().isoformat()
    start_date = esc(start_date or today_str)
    end_date = esc(end_date or today_str)

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{current_lang}">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{tr("sup_page_title", current_lang)}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
        <style>
            :root {{
                --hik-red: #D71920;
                --hik-red-dark: #B01218;
                --hik-grey: #58595B;
                --hik-dark: #232527;
                --hik-bg: #F4F5F7;
            }}
            body {{
                background-color: var(--hik-bg);
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }}
            .navbar {{
                background: linear-gradient(135deg, #232527 0%, #3A3D40 100%) !important;
                border-bottom: 3px solid var(--hik-red);
            }}
            .btn-primary {{
                background-color: var(--hik-red) !important;
                border-color: var(--hik-red) !important;
                color: #ffffff !important;
            }}
            .btn-primary:hover, .btn-primary:focus {{
                background-color: var(--hik-red-dark) !important;
                border-color: var(--hik-red-dark) !important;
            }}
            .bg-primary {{
                background-color: var(--hik-red) !important;
            }}
            .text-primary {{
                color: var(--hik-red) !important;
            }}
            .card {{
                border: none;
                border-radius: 12px;
                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
            }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark shadow-sm py-3">
            <div class="container-fluid px-4">
                <span class="navbar-brand mb-0 h5 fw-bold"><i class="fa-solid fa-file-export me-2"></i> {tr("sup_header", current_lang)}</span>
                <div class="d-flex align-items-center gap-2">
                    {lang_switcher_html(current_lang)}
                    <a href="/logout" class="btn btn-danger btn-sm px-3 ms-1"><i class="fa-solid fa-right-from-bracket me-1"></i> {tr("nav_logout", current_lang)}</a>
                </div>
            </div>
        </nav>

        <div class="container my-5" style="max-width: 640px;">
            <div class="card shadow-sm">
                <div class="card-header bg-primary text-white py-3">
                    <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-file-excel me-2"></i> {tr("sup_heading", current_lang)}</h5>
                </div>
                <div class="card-body p-4">
                    <p class="text-muted small mb-4">{tr("sup_subtitle", current_lang)}</p>
                    <form method="GET" action="/reports/export/excel" class="row g-3">
                        <input type="hidden" name="device_id" value="ALL">
                        <div class="col-md-6">
                            <label class="form-label text-secondary small fw-bold">{tr("start_date", current_lang)}</label>
                            <input type="date" class="form-control" name="start_date" value="{start_date}" required>
                        </div>
                        <div class="col-md-6">
                            <label class="form-label text-secondary small fw-bold">{tr("end_date", current_lang)}</label>
                            <input type="date" class="form-control" name="end_date" value="{end_date}" required>
                        </div>
                        <div class="col-12 pt-2">
                            <button type="submit" class="btn btn-success w-100 py-2 fw-semibold shadow-sm">
                                <i class="fa-solid fa-file-excel me-2"></i> {tr("sup_export_btn", current_lang)}
                            </button>
                        </div>
                    </form>
                    <hr class="my-4">
                    <form method="GET" action="/summary/export/excel" class="row g-3">
                        <div class="col-md-6">
                            <label class="form-label text-secondary small fw-bold">{tr("start_date", current_lang)}</label>
                            <input type="date" class="form-control" name="start_date" value="{start_date}" required>
                        </div>
                        <div class="col-md-6">
                            <label class="form-label text-secondary small fw-bold">{tr("end_date", current_lang)}</label>
                            <input type="date" class="form-control" name="end_date" value="{end_date}" required>
                        </div>
                        <div class="col-12 pt-1">
                            <button type="submit" class="btn btn-primary w-100 py-2 fw-semibold shadow-sm">
                                <i class="fa-solid fa-file-excel me-2"></i> {tr("export_summary_excel", current_lang)}
                            </button>
                        </div>
                    </form>
                    <div class="alert alert-secondary mt-4 mb-0 py-2 small text-center">
                        <i class="fa-solid fa-lock me-1"></i> {tr("sup_notice", current_lang)}
                    </div>
                </div>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


@app.get("/supervisor", response_class=HTMLResponse)
async def supervisor_export_page(request: Request, start_date: str = None, end_date: str = None, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role or role not in ("drh", "supervisor"):
        return RedirectResponse(url="/login", status_code=303)
    return render_restricted_export_page(get_lang(request, lang), start_date, end_date)


@app.get("/viewer-export", response_class=HTMLResponse)
async def viewer_export_page(request: Request, start_date: str = None, end_date: str = None, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "drh":
        return RedirectResponse(url="/", status_code=303)
    return render_restricted_export_page(get_lang(request, lang), start_date, end_date)


@app.head("/")
async def head_root():
    return Response(status_code=200)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, error: str = None, success: str = None, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    current_lang = get_lang(request, lang)
    employees = []
    devices = []
    schedules = []

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            emp_sched_map = load_employee_schedules_map(cursor)

            try:
                cursor.execute("""
                    SELECT e.*
                    FROM employees e
                    ORDER BY e.first_name ASC
                """)
                employees = cursor.fetchall()
                for emp in employees:
                    emp['assigned_schedules'] = emp_sched_map.get(emp['badge_or_card_id'], [])
            except Exception:
                conn.rollback()
                employees = []

            try:
                cursor.execute("SELECT * FROM work_schedules ORDER BY id ASC")
                schedules = cursor.fetchall()
            except Exception:
                conn.rollback()
                schedules = []

            cursor.execute("""
                SELECT device_id, MAX(punch_timestamp) AS last_punch
                FROM attendance_raw_logs
                WHERE device_id IS NOT NULL
                GROUP BY device_id
            """)
            last_punch_map = {row['device_id']: row['last_punch'] for row in cursor.fetchall()}

            cursor.execute("SELECT * FROM devices_mapping")
            mappings = {row['device_key']: row['friendly_name'] for row in cursor.fetchall()}

            all_keys = sorted(set(last_punch_map.keys()).union(set(mappings.keys())))

            for dev in all_keys:
                devices.append({
                    "key": dev,
                    "name": mappings.get(dev, dev),
                    "last_punch": last_punch_map.get(dev),
                })

    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        print(f"Attention - Connexion BDD non établie : {e}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

    alert_html = ""
    if error:
        alert_html = f'<div class="alert alert-danger alert-dismissible fade show" role="alert"><i class="fa-solid fa-circle-exclamation me-2"></i>{esc(error)}<button type="button" class="btn-close" data-bs-dismiss="alert"></button></div>'
    elif success:
        alert_html = f'<div class="alert alert-success alert-dismissible fade show" role="alert"><i class="fa-solid fa-circle-check me-2"></i>{esc(success)}<button type="button" class="btn-close" data-bs-dismiss="alert"></button></div>'

    emp_rows_html = ""
    if employees:
        for emp in employees:
            is_act = emp.get('is_active', True)
            status_badge = f'<span class="badge bg-success bg-opacity-10 text-success">{tr("emp_active", current_lang)}</span>' if is_act else f'<span class="badge bg-danger bg-opacity-10 text-danger">{tr("emp_inactive", current_lang)}</span>'
            assigned = emp.get('assigned_schedules') or []
            if assigned:
                sched_badges = " ".join(
                    f'<span class="badge bg-light text-dark border mb-1">{esc(s["name"])} ({str(s["start_time"])[:5]}-{str(s["end_time"])[:5]})</span>'
                    for s in assigned
                )
            else:
                sched_badges = '<span class="badge bg-light text-secondary border">Standard (08:00-17:00)</span>'
            rate_val = _coerce_float(emp.get('hourly_rate'), DEFAULT_HOURLY_RATE)
            mult_val = _coerce_float(emp.get('overtime_multiplier'), DEFAULT_OT_MULTIPLIER)
            curr_val = _coerce_currency(emp.get('salary_currency'), SALARY_CURRENCY)
            rate_display = f'<span class="small fw-semibold">{rate_val:g} {esc(curr_val)}/h</span><br><span class="text-muted small">Sup ×{mult_val:g}</span>'
            badge_enc = quote(str(emp['badge_or_card_id']), safe='')
            emp_rows_html += f"""
                <tr class="emp-row">
                    <td class="ps-3"><code>{esc(emp['badge_or_card_id'])}</code></td>
                    <td class="fw-semibold">{esc(emp['first_name'])} {esc(emp['last_name'])}</td>
                    <td>{esc(emp.get('department') or '-')}</td>
                    <td>{rate_display}</td>
                    <td>{sched_badges}</td>
                    <td>{status_badge}</td>
                    <td class="pe-3 text-end">
                        <a href="/employees/edit/{badge_enc}" class="btn btn-sm btn-outline-primary me-1" title="{tr("emp_edit_header", current_lang)}"><i class="fa-solid fa-pen-to-square"></i></a>
                        <a href="/employees/delete/{badge_enc}" class="btn btn-sm btn-outline-danger" title="{tr("action", current_lang)}" onclick="return confirm('{tr("emp_del_confirm", current_lang)}');"><i class="fa-solid fa-trash"></i></a>
                    </td>
                </tr>
            """
    else:
        emp_rows_html = f"""
                <tr id="empEmptyRow">
                    <td colspan="7" class="text-center py-4 text-muted">{tr("emp_none", current_lang)}</td>
                </tr>
        """

    sched_rows_html = ""
    sched_options_html = ""
    for idx_s, s in enumerate(schedules):
        sel_attr = "selected" if idx_s == 0 else ""
        sched_options_html += f'<option value="{s["id"]}" {sel_attr}>{esc(s["name"])} ({str(s["start_time"])[:5]} - {str(s["end_time"])[:5]})</option>'
        sched_rows_html += f"""
            <tr>
                <td class="ps-3 fw-semibold">{esc(s['name'])}</td>
                <td><span class="badge bg-primary bg-opacity-10 text-primary">{str(s['start_time'])[:5]}</span></td>
                <td><span class="badge bg-secondary bg-opacity-10 text-secondary">{str(s['end_time'])[:5]}</span></td>
                <td>{s['late_tolerance_minutes']} min</td>
                <td class="text-end pe-3">
                    <a href="/schedules/delete/{s['id']}" class="btn btn-sm btn-outline-danger" title="{tr("action", current_lang)}" onclick="return confirm('{tr("sched_del_confirm", current_lang)}');"><i class="fa-solid fa-trash"></i></a>
                </td>
            </tr>
        """

    dev_rows_html = ""
    if devices:
        for d in devices:
            dev_enc = quote(str(d['key']), safe='')
            lp = d.get('last_punch')
            if lp:
                lp_str = lp.strftime("%Y-%m-%d %H:%M:%S") if isinstance(lp, datetime) else str(lp)
                lp_badge = f'<span class="badge bg-success bg-opacity-10 text-success"><i class="fa-solid fa-clock me-1"></i>{esc(lp_str)}</span>'
            else:
                lp_badge = f'<span class="text-muted small fst-italic">{tr("dev_never_seen", current_lang)}</span>'
            dev_rows_html += f"""
                <tr>
                    <td class="ps-3"><code>{esc(d['key'])}</code></td>
                    <td>
                        <form action="/devices/rename" method="POST" class="d-flex gap-2">
                            <input type="hidden" name="device_key" value="{esc(d['key'])}">
                            <input type="text" class="form-control form-control-sm" name="friendly_name" value="{esc(d['name'])}" required>
                            <button type="submit" class="btn btn-sm btn-success text-nowrap"><i class="fa-solid fa-floppy-disk"></i> {tr("save_btn", current_lang)}</button>
                        </form>
                    </td>
                    <td>{lp_badge}</td>
                    <td class="text-end pe-3">
                        <a href="/devices/delete/{dev_enc}" class="btn btn-sm btn-outline-danger" title="{tr("action", current_lang)}" onclick="return confirm('{tr("dev_del_confirm", current_lang)}');"><i class="fa-solid fa-trash"></i></a>
                    </td>
                </tr>
            """
    else:
        dev_rows_html = f'<tr><td colspan="4" class="text-center py-3 text-muted">{tr("dev_none", current_lang)}</td></tr>'

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{current_lang}">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{tr("nav_brand", current_lang)}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
        <style>
            :root {{
                --hik-red: #D71920;
                --hik-red-dark: #B01218;
                --hik-grey: #58595B;
                --hik-dark: #232527;
                --hik-bg: #F4F5F7;
            }}
            body {{
                background-color: var(--hik-bg);
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }}
            .navbar {{
                background: linear-gradient(135deg, #232527 0%, #3A3D40 100%) !important;
                border-bottom: 3px solid var(--hik-red);
            }}
            .btn-primary {{
                background-color: var(--hik-red) !important;
                border-color: var(--hik-red) !important;
                color: #ffffff !important;
            }}
            .btn-primary:hover, .btn-primary:focus {{
                background-color: var(--hik-red-dark) !important;
                border-color: var(--hik-red-dark) !important;
            }}
            .btn-outline-primary {{
                color: var(--hik-red) !important;
                border-color: var(--hik-red) !important;
            }}
            .btn-outline-primary:hover {{
                background-color: var(--hik-red) !important;
                color: #ffffff !important;
            }}
            .bg-primary {{
                background-color: var(--hik-red) !important;
            }}
            .bg-secondary, .bg-dark {{
                background-color: var(--hik-grey) !important;
            }}
            .text-primary {{
                color: var(--hik-red) !important;
            }}
            .border-primary {{
                border-color: var(--hik-red) !important;
            }}
            .nav-pills .nav-link {{
                color: var(--hik-grey);
            }}
            .nav-pills .nav-link.active {{
                background-color: var(--hik-red) !important;
                color: #ffffff !important;
            }}
            .page-item.active .page-link {{
                background-color: var(--hik-red) !important;
                border-color: var(--hik-red) !important;
                color: #ffffff !important;
            }}
            .page-link {{
                color: var(--hik-grey);
            }}
            .page-link:hover {{
                color: var(--hik-red);
            }}
            .card {{
                border: none;
                border-radius: 12px;
                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
            }}
            .card-header {{
                background-color: #ffffff;
                border-bottom: 1px solid #f1f5f9;
                border-top-left-radius: 12px !important;
                border-top-right-radius: 12px !important;
                font-weight: 600;
            }}
            .table th {{
                font-weight: 600;
                color: #475569;
                background-color: #f8fafc !important;
            }}
            .badge {{
                padding: 0.5em 0.8em;
                font-weight: 500;
                border-radius: 6px;
            }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark shadow-sm py-3">
            <div class="container-fluid px-4">
                <span class="navbar-brand mb-0 h5 fw-bold"><i class="fa-solid fa-clock-rotate-left me-2"></i> {tr("nav_brand", current_lang)}</span>
                <div class="d-flex align-items-center gap-2 flex-wrap">
                    <a href="/" class="btn btn-outline-light btn-sm px-3 active"><i class="fa-solid fa-house me-1"></i> {tr("nav_dashboard", current_lang)}</a>
                    <a href="/reports" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-calendar-days me-1"></i> {tr("nav_reports", current_lang)}</a>
                    <a href="/reports/matrix" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-table-cells me-1"></i> {tr("nav_matrix", current_lang)}</a>
                    <a href="/summary" class="btn btn-light btn-sm px-3 fw-semibold"><i class="fa-solid fa-chart-pie me-1"></i> {tr("nav_summary", current_lang)}</a>
                    {lang_switcher_html(current_lang)}
                    <a href="/logout" class="btn btn-danger btn-sm px-3 ms-1"><i class="fa-solid fa-right-from-bracket me-1"></i> {tr("nav_logout", current_lang)}</a>
                </div>
            </div>
        </nav>

        <div class="container-fluid px-4 my-4">
            {alert_html}

            <div class="row g-4 mb-4">
                <div class="col-md-4">
                    <div class="card border-start border-primary border-4">
                        <div class="card-body d-flex justify-content-between align-items-center">
                            <div>
                                <h6 class="text-muted fw-semibold mb-1">{tr("kpi_employees", current_lang)}</h6>
                                <h3 class="fw-bold text-dark mb-0">{len(employees)}</h3>
                            </div>
                            <div class="text-primary bg-primary bg-opacity-10 p-3 rounded-circle">
                                <i class="fa-solid fa-users fa-xl"></i>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="card border-start border-success border-4">
                        <div class="card-body d-flex justify-content-between align-items-center">
                            <div>
                                <h6 class="text-muted fw-semibold mb-1">{tr("kpi_status", current_lang)}</h6>
                                <h3 class="fw-bold text-success mb-0">{tr("kpi_online", current_lang)}</h3>
                            </div>
                            <div class="text-success bg-success bg-opacity-10 p-3 rounded-circle">
                                <i class="fa-solid fa-server fa-xl"></i>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="card border-start border-info border-4">
                        <div class="card-body">
                            <h6 class="text-muted fw-semibold mb-1">{tr("kpi_devices", current_lang)}</h6>
                            <h3 class="fw-bold text-info mb-0">{len(devices)} {tr("detected", current_lang)}</h3>
                        </div>
                    </div>
                </div>
            </div>

            <!-- NAVIGATION PAR ONGLETS DU TABLEAU DE BORD -->
            <ul class="nav nav-pills bg-white p-2 rounded-3 shadow-sm mb-4 gap-2 flex-wrap" id="dashboardTabs" role="tablist">
                <li class="nav-item" role="presentation">
                    <button class="nav-link active fw-semibold" id="tab-employees-btn" data-bs-toggle="pill" data-bs-target="#pane-employees" type="button" role="tab">
                        <i class="fa-solid fa-users-gear me-2"></i>{tr("tab_employees", current_lang)}
                    </button>
                </li>
                <li class="nav-item" role="presentation">
                    <button class="nav-link fw-semibold" id="tab-schedules-btn" data-bs-toggle="pill" data-bs-target="#pane-schedules" type="button" role="tab">
                        <i class="fa-solid fa-business-time me-2"></i>{tr("tab_schedules", current_lang)}
                    </button>
                </li>
                <li class="nav-item" role="presentation">
                    <button class="nav-link fw-semibold" id="tab-devices-btn" data-bs-toggle="pill" data-bs-target="#pane-devices" type="button" role="tab">
                        <i class="fa-solid fa-network-wired me-2"></i>{tr("tab_devices", current_lang)}
                    </button>
                </li>
                <li class="nav-item" role="presentation">
                    <button class="nav-link fw-semibold" id="tab-import-btn" data-bs-toggle="pill" data-bs-target="#pane-import" type="button" role="tab">
                        <i class="fa-solid fa-file-excel me-2"></i>{tr("tab_import", current_lang)}
                    </button>
                </li>
            </ul>

            <div class="tab-content" id="dashboardTabsContent">
                <!-- ONGLET 1 : AJOUT & GESTION DES EMPLOYÉS -->
                <div class="tab-pane fade show active" id="pane-employees" role="tabpanel">
                    <div class="row g-4">
                        <div class="col-lg-4">
                            <div class="card">
                                <div class="card-header bg-primary text-white py-3">
                                    <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-user-plus me-2"></i> {tr("emp_add_title", current_lang)}</h5>
                                </div>
                                <div class="card-body p-4">
                                    <form action="/employees/add" method="POST">
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("emp_badge", current_lang)}</label>
                                            <input type="text" class="form-control" name="badge_or_card_id" placeholder="ex: 02132" required>
                                        </div>
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("emp_firstname", current_lang)}</label>
                                            <input type="text" class="form-control" name="first_name" placeholder="ex: Jonathan" required>
                                        </div>
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("emp_lastname", current_lang)}</label>
                                            <input type="text" class="form-control" name="last_name" placeholder="ex: Lukoki" required>
                                        </div>
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("emp_dept", current_lang)}</label>
                                            <input type="text" class="form-control" name="department" placeholder="ex: IT">
                                        </div>
                                        <div class="row">
                                            <div class="col-md-6 mb-3">
                                                <label class="form-label text-secondary small fw-bold">{tr("emp_hourly_rate", current_lang)}</label>
                                                <input type="number" step="0.01" min="0" class="form-control" name="hourly_rate" value="{DEFAULT_HOURLY_RATE:g}">
                                            </div>
                                            <div class="col-md-6 mb-3">
                                                <label class="form-label text-secondary small fw-bold">{tr("emp_ot_mult", current_lang)}</label>
                                                <input type="number" step="0.05" min="0" class="form-control" name="overtime_multiplier" value="{DEFAULT_OT_MULTIPLIER:g}">
                                            </div>
                                        </div>
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("emp_currency", current_lang)}</label>
                                            <select class="form-select" name="salary_currency">
                                                {currency_options_html(SALARY_CURRENCY)}
                                            </select>
                                        </div>
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("emp_sched", current_lang)}</label>
                                            <select class="form-select" name="schedule_ids" multiple size="4">
                                                {sched_options_html}
                                            </select>
                                            <div class="form-text small">{tr("emp_sched_help", current_lang)}</div>
                                        </div>
                                        <button type="submit" class="btn btn-primary w-100 py-2 fw-semibold shadow-sm"><i class="fa-solid fa-check me-2"></i> {tr("emp_save_btn", current_lang)}</button>
                                    </form>
                                </div>
                            </div>
                        </div>

                        <div class="col-lg-8">
                            <div class="card mt-0">
                                <div class="card-header py-3 d-flex justify-content-between align-items-center flex-wrap gap-2">
                                    <h5 class="mb-0 fs-6 fw-bold text-dark"><i class="fa-solid fa-users-gear me-2 text-primary"></i> {tr("emp_list_title", current_lang)} <span class="badge bg-secondary ms-1" id="empFilteredCount">{len(employees)}</span></h5>
                                    <div class="d-flex align-items-center gap-2 flex-wrap">
                                        <input type="text" id="empSearchInput" class="form-control form-control-sm" style="min-width: 220px;" placeholder="{tr("emp_search_ph", current_lang)}">
                                        <select id="empPageSize" class="form-select form-select-sm" style="width: auto;">
                                            <option value="10" selected>10 / page</option>
                                            <option value="25">25 / page</option>
                                            <option value="50">50 / page</option>
                                            <option value="100">100 / page</option>
                                        </select>
                                        <a href="/summary" class="btn btn-sm btn-outline-primary fw-semibold"><i class="fa-solid fa-chart-pie me-1"></i> {tr("emp_summary_link", current_lang)}</a>
                                    </div>
                                </div>
                                <div class="card-body p-0">
                                    <div class="table-responsive">
                                        <table class="table table-hover align-middle mb-0" id="employeesTable">
                                            <thead>
                                                <tr>
                                                    <th class="ps-3">{tr("emp_col_badge", current_lang)}</th>
                                                    <th>{tr("emp_col_fullname", current_lang)}</th>
                                                    <th>{tr("emp_col_dept", current_lang)}</th>
                                                    <th>{tr("emp_col_rate", current_lang)}</th>
                                                    <th>{tr("emp_col_sched", current_lang)}</th>
                                                    <th>{tr("emp_col_status", current_lang)}</th>
                                                    <th class="pe-3 text-end">{tr("emp_col_actions", current_lang)}</th>
                                                </tr>
                                            </thead>
                                            <tbody id="empTableBody">
                                                {emp_rows_html}
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                                <div class="card-footer bg-white py-2 px-3 d-flex justify-content-between align-items-center flex-wrap gap-2">
                                    <span class="text-muted small" id="empPageSummary"></span>
                                    <nav aria-label="Pagination employés">
                                        <ul class="pagination pagination-sm mb-0" id="empPagination"></ul>
                                    </nav>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- ONGLET 2 : GESTION DES HORAIRES -->
                <div class="tab-pane fade" id="pane-schedules" role="tabpanel">
                    <div class="row g-4">
                        <div class="col-lg-5">
                            <div class="card h-100">
                                <div class="card-header bg-success text-white py-3">
                                    <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-clock me-2"></i> {tr("sched_add_title", current_lang)}</h5>
                                </div>
                                <div class="card-body p-4">
                                    <form action="/schedules/add" method="POST">
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("sched_name", current_lang)}</label>
                                            <input type="text" class="form-control" name="name" placeholder="{tr("sched_name_ph", current_lang)}" required>
                                        </div>
                                        <div class="row">
                                            <div class="col-md-6 mb-3">
                                                <label class="form-label text-secondary small fw-bold">{tr("sched_start", current_lang)}</label>
                                                <input type="time" class="form-control" name="start_time" value="08:00" required>
                                            </div>
                                            <div class="col-md-6 mb-3">
                                                <label class="form-label text-secondary small fw-bold">{tr("sched_end", current_lang)}</label>
                                                <input type="time" class="form-control" name="end_time" value="17:00" required>
                                            </div>
                                        </div>
                                        <div class="mb-3">
                                            <label class="form-label text-secondary small fw-bold">{tr("sched_tol", current_lang)}</label>
                                            <input type="number" class="form-control" name="late_tolerance_minutes" value="30" required>
                                        </div>
                                        <button type="submit" class="btn btn-primary w-100 py-2 fw-semibold shadow-sm"><i class="fa-solid fa-plus me-2"></i> {tr("sched_add_btn", current_lang)}</button>
                                    </form>
                                </div>
                            </div>
                        </div>
                        <div class="col-lg-7">
                            <div class="card h-100">
                                <div class="card-header bg-dark text-white py-3">
                                    <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-business-time me-2"></i> {tr("sched_list_title", current_lang)}</h5>
                                </div>
                                <div class="card-body p-0">
                                    <div class="table-responsive">
                                        <table class="table table-hover align-middle mb-0">
                                            <thead>
                                                <tr>
                                                    <th class="ps-3">{tr("sched_col_name", current_lang)}</th>
                                                    <th>{tr("sched_col_in", current_lang)}</th>
                                                    <th>{tr("sched_col_out", current_lang)}</th>
                                                    <th>{tr("sched_col_tol", current_lang)}</th>
                                                    <th class="text-end pe-3">{tr("action", current_lang)}</th>
                                                </tr>
                                            </thead>
                                            <tbody>
                                                {sched_rows_html}
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- ONGLET 3 : GESTION DES TERMINAUX -->
                <div class="tab-pane fade" id="pane-devices" role="tabpanel">
                    <div class="card shadow-sm">
                        <div class="card-header bg-secondary text-white py-3 d-flex justify-content-between align-items-center">
                            <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-network-wired me-2"></i> {tr("dev_title", current_lang)}</h5>
                        </div>
                        <div class="card-body bg-light border-bottom p-3">
                            <form action="/devices/add" method="POST" class="row g-2 align-items-center">
                                <div class="col-md-5">
                                    <input type="text" class="form-control form-control-sm" name="device_key" placeholder="{tr("dev_key_ph", current_lang)}" required>
                                </div>
                                <div class="col-md-5">
                                    <input type="text" class="form-control form-control-sm" name="friendly_name" placeholder="{tr("dev_name_ph", current_lang)}" required>
                                </div>
                                <div class="col-md-2">
                                    <button type="submit" class="btn btn-sm btn-primary w-100 fw-semibold"><i class="fa-solid fa-plus me-1"></i> {tr("add_btn", current_lang)}</button>
                                </div>
                            </form>
                        </div>
                        <div class="card-body p-0">
                            <div class="table-responsive">
                                <table class="table table-hover align-middle mb-0">
                                    <thead>
                                        <tr>
                                            <th class="ps-3">{tr("dev_col_key", current_lang)}</th>
                                            <th>{tr("dev_col_name", current_lang)}</th>
                                            <th>{tr("dev_col_last_seen", current_lang)}</th>
                                            <th class="text-end pe-3">{tr("action", current_lang)}</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {dev_rows_html}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- ONGLET 4 : IMPORTATION MASSIVE EXCEL / CSV -->
                <div class="tab-pane fade" id="pane-import" role="tabpanel">
                    <div class="card shadow-sm">
                        <div class="card-header bg-dark text-white py-3">
                            <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-file-excel me-2 text-success"></i> {tr("import_title", current_lang)}</h5>
                        </div>
                        <div class="card-body p-4">
                            <form action="/employees/import" method="POST" enctype="multipart/form-data" class="row g-3 align-items-center">
                                <div class="col-md-8">
                                    <label class="form-label text-secondary small fw-bold">{tr("import_label", current_lang)}</label>
                                    <input type="file" class="form-control" name="file" accept=".xlsx, .xls, .csv" required>
                                    <div class="form-text">
                                        {tr("import_help", current_lang)} <code>badge</code>, <code>prenom</code>, <code>nom</code>, <code>departement</code>, <code>taux_horaire</code>, <code>multiplicateur_sup</code>, <code>devise</code>.
                                    </div>
                                </div>
                                <div class="col-md-4 d-flex align-items-end">
                                    <button type="submit" class="btn btn-success w-100 py-2 fw-semibold shadow-sm"><i class="fa-solid fa-file-import me-2"></i> {tr("import_btn", current_lang)}</button>
                                </div>
                            </form>
                        </div>
                    </div>
                </div>
            </div>
        </div>
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
        <script>
            document.addEventListener("DOMContentLoaded", function () {{
                const savedTab = localStorage.getItem("drhActiveTab");
                if (savedTab) {{
                    const triggerEl = document.querySelector('button[data-bs-target="' + savedTab + '"]');
                    if (triggerEl) {{
                        new bootstrap.Tab(triggerEl).show();
                    }}
                }}
                document.querySelectorAll('#dashboardTabs button[data-bs-toggle="pill"]').forEach(function (btn) {{
                    btn.addEventListener("shown.bs.tab", function (e) {{
                        localStorage.setItem("drhActiveTab", e.target.getAttribute("data-bs-target"));
                    }});
                }});

                const allRows = Array.from(document.querySelectorAll("#empTableBody tr.emp-row"));
                const searchInput = document.getElementById("empSearchInput");
                const pageSizeSelect = document.getElementById("empPageSize");
                const paginationEl = document.getElementById("empPagination");
                const pageSummaryEl = document.getElementById("empPageSummary");
                const filteredCountEl = document.getElementById("empFilteredCount");
                let currentPage = 1;

                function renderEmployeePage() {{
                    if (!paginationEl) return;
                    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
                    const pageSize = parseInt(pageSizeSelect ? pageSizeSelect.value : "10", 10) || 10;

                    const filtered = allRows.filter(row => !q || row.textContent.toLowerCase().includes(q));
                    if (filteredCountEl) filteredCountEl.textContent = filtered.length;

                    const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
                    if (currentPage > totalPages) currentPage = totalPages;

                    const startIdx = (currentPage - 1) * pageSize;
                    const endIdx = startIdx + pageSize;

                    allRows.forEach(r => r.style.display = "none");
                    filtered.slice(startIdx, endIdx).forEach(r => r.style.display = "");

                    if (pageSummaryEl) {{
                        const fromNum = filtered.length === 0 ? 0 : startIdx + 1;
                        const toNum = Math.min(endIdx, filtered.length);
                        pageSummaryEl.textContent = `${{fromNum}} - ${{toNum}} / ${{filtered.length}}`;
                    }}

                    paginationEl.innerHTML = "";
                    if (filtered.length === 0) return;

                    const addPageBtn = (label, pageNum, disabled, active) => {{
                        const li = document.createElement("li");
                        li.className = "page-item" + (disabled ? " disabled" : "") + (active ? " active" : "");
                        const a = document.createElement("a");
                        a.className = "page-link";
                        a.href = "#";
                        a.textContent = label;
                        a.addEventListener("click", function (e) {{
                            e.preventDefault();
                            if (!disabled && currentPage !== pageNum) {{
                                currentPage = pageNum;
                                renderEmployeePage();
                            }}
                        }});
                        li.appendChild(a);
                        paginationEl.appendChild(li);
                    }};

                    addPageBtn("«", currentPage - 1, currentPage === 1, false);

                    let startPage = Math.max(1, currentPage - 2);
                    let endPage = Math.min(totalPages, startPage + 4);
                    if (endPage - startPage < 4) {{
                        startPage = Math.max(1, endPage - 4);
                    }}

                    for (let p = startPage; p <= endPage; p++) {{
                        addPageBtn(String(p), p, false, p === currentPage);
                    }}

                    addPageBtn("»", currentPage + 1, currentPage === totalPages, false);
                }}

                if (searchInput) {{
                    searchInput.addEventListener("input", function () {{
                        currentPage = 1;
                        renderEmployeePage();
                    }});
                }}
                if (pageSizeSelect) {{
                    pageSizeSelect.addEventListener("change", function () {{
                        currentPage = 1;
                        renderEmployeePage();
                    }});
                }}
                renderEmployeePage();
            }});
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


# --- ROUTE IMPORTATION D'EMPLOYÉS (EXCEL / CSV) ---
@app.post("/employees/import")
async def import_employees(file: UploadFile = File(...), drh_session: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        contents = await file.read()
        filename = file.filename.lower()

        if filename.endswith('.csv'):
            df = pd.read_csv(io.BytesIO(contents))
        elif filename.endswith('.xlsx') or filename.endswith('.xls'):
            df = pd.read_excel(io.BytesIO(contents))
        else:
            return RedirectResponse(url="/?error=Format+de+fichier+non+supporté.+Veuillez+utiliser+.xlsx,+xls+ou+.csv", status_code=303)

        df.columns = [str(col).strip().lower() for col in df.columns]

        col_badge = next((c for c in df.columns if c in ['badge', 'badge_id', 'matricule', 'id', 'cardno', 'card_no', 'employee_id']), None)
        col_prenom = next((c for c in df.columns if c in ['prenom', 'prénom', 'first_name', 'firstname', 'prenoms']), None)
        col_nom = next((c for c in df.columns if c in ['nom', 'last_name', 'lastname', 'name']), None)
        col_dept = next((c for c in df.columns if c in ['departement', 'département', 'department', 'service', 'dept']), None)
        col_rate = next((c for c in df.columns if c in ['taux_horaire', 'taux', 'hourly_rate', 'rate', 'salaire_horaire']), None)
        col_mult = next((c for c in df.columns if c in ['multiplicateur_sup', 'multiplicateur', 'overtime_multiplier', 'ot_multiplier', 'maj_sup']), None)
        col_curr = next((c for c in df.columns if c in ['devise', 'currency', 'salary_currency', 'monnaie']), None)

        if not col_badge or not col_nom:
            return RedirectResponse(
                url="/?error=Le+fichier+doit+contenir+au+moins+les+colonnes+matricule+(ou+badge)+et+nom",
                status_code=303
            )

        imported_count = 0
        conn = get_db_connection()
        with conn.cursor() as cursor:
            for _, row in df.iterrows():
                badge_val = str(row[col_badge]).strip() if pd.notna(row[col_badge]) else ""
                if not badge_val or badge_val.lower() == 'nan':
                    continue

                prenom_val = str(row[col_prenom]).strip() if col_prenom and pd.notna(row[col_prenom]) else ""
                nom_val = str(row[col_nom]).strip() if col_nom and pd.notna(row[col_nom]) else ""
                dept_val = str(row[col_dept]).strip() if col_dept and pd.notna(row[col_dept]) else None
                rate_val = _coerce_float(row[col_rate], DEFAULT_HOURLY_RATE) if col_rate and pd.notna(row[col_rate]) else DEFAULT_HOURLY_RATE
                mult_val = _coerce_float(row[col_mult], DEFAULT_OT_MULTIPLIER) if col_mult and pd.notna(row[col_mult]) else DEFAULT_OT_MULTIPLIER
                curr_val = _coerce_currency(row[col_curr], SALARY_CURRENCY) if col_curr and pd.notna(row[col_curr]) else SALARY_CURRENCY

                cursor.execute(
                    """
                    INSERT INTO employees (badge_or_card_id, first_name, last_name, department, hourly_rate, overtime_multiplier, salary_currency, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
                    ON CONFLICT (badge_or_card_id) DO UPDATE
                    SET first_name = EXCLUDED.first_name,
                        last_name = EXCLUDED.last_name,
                        department = EXCLUDED.department,
                        hourly_rate = EXCLUDED.hourly_rate,
                        overtime_multiplier = EXCLUDED.overtime_multiplier,
                        salary_currency = EXCLUDED.salary_currency
                    """,
                    (badge_val, prenom_val, nom_val, dept_val, rate_val, mult_val, curr_val)
                )
                imported_count += 1
            conn.commit()
        conn.close()

        return RedirectResponse(url=f"/?success={imported_count}+employé(s)+importé(s)+avec+succès", status_code=303)

    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de l'importation Excel : {e}")
        return RedirectResponse(url=f"/?error={quote('Erreur de lecture du fichier: ' + str(e))}", status_code=303)


# --- ROUTES GESTION DES HORAIRES ---
@app.post("/schedules/add")
async def add_schedule(
    name: str = Form(...),
    start_time: str = Form(...),
    end_time: str = Form(...),
    late_tolerance_minutes: int = Form(30),
    drh_session: str = Cookie(None)
):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO work_schedules (name, start_time, end_time, late_tolerance_minutes)
                VALUES (%s, %s, %s, %s)
            """, (name.strip(), start_time, end_time, late_tolerance_minutes))
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur ajout horaire : {e}")
    return RedirectResponse(url="/", status_code=303)


@app.get("/schedules/delete/{sched_id}")
async def delete_schedule(sched_id: int, drh_session: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM employee_schedules WHERE schedule_id = %s", (sched_id,))
            cursor.execute("UPDATE employees SET schedule_id = NULL WHERE schedule_id = %s", (sched_id,))
            cursor.execute("DELETE FROM work_schedules WHERE id = %s", (sched_id,))
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur suppression horaire : {e}")
    return RedirectResponse(url="/", status_code=303)


@app.post("/devices/add")
async def add_device_manual(device_key: str = Form(...), friendly_name: str = Form(...), drh_session: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO devices_mapping (device_key, friendly_name)
                VALUES (%s, %s)
                ON CONFLICT (device_key) DO UPDATE SET friendly_name = EXCLUDED.friendly_name
            """, (device_key.strip(), friendly_name.strip()))
            conn.commit()
        conn.close()
        return RedirectResponse(url="/?success=Terminal+ajouté+avec+succès", status_code=303)
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur ajout manuel terminal : {e}")
        return RedirectResponse(url=f"/?error={quote('Erreur lors de l ajout du terminal: ' + str(e))}", status_code=303)


@app.post("/devices/rename")
async def rename_device(device_key: str = Form(...), friendly_name: str = Form(...), drh_session: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO devices_mapping (device_key, friendly_name)
                VALUES (%s, %s)
                ON CONFLICT (device_key) DO UPDATE SET friendly_name = EXCLUDED.friendly_name
            """, (device_key.strip(), friendly_name.strip()))
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors du renommage du terminal : {e}")
    return RedirectResponse(url="/", status_code=303)


@app.get("/devices/delete/{device_key:path}")
async def delete_device(device_key: str, drh_session: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM devices_mapping WHERE device_key = %s", (device_key,))
            cursor.execute("DELETE FROM attendance_raw_logs WHERE device_id = %s", (device_key,))
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de la suppression du terminal : {e}")

    return RedirectResponse(url="/", status_code=303)


@app.get("/reports/delete/{log_id}")
async def delete_attendance_log(log_id: int, drh_session: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM attendance_raw_logs WHERE id = %s", (log_id,))
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de la suppression du pointage : {e}")

    return RedirectResponse(url="/reports", status_code=303)


@app.get("/reports", response_class=HTMLResponse)
async def attendance_reports(request: Request, start_date: str = None, end_date: str = None, device_id: str = None, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    current_lang = get_lang(request, lang)
    unknown_label = tr("unknown", current_lang)
    reports = []
    devices = []
    mappings = {}
    today_str = date.today().isoformat()

    if not start_date:
        start_date = today_str
    if not end_date:
        end_date = today_str

    extended_start_date = (_parse_iso_date(start_date) - timedelta(days=2)).isoformat()
    extended_end_date = (_parse_iso_date(end_date) + timedelta(days=1)).isoformat()

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM devices_mapping")
            mappings = {row['device_key']: row['friendly_name'] for row in cursor.fetchall()}

            cursor.execute("SELECT DISTINCT device_id FROM attendance_raw_logs WHERE device_id IS NOT NULL ORDER BY device_id")
            devices = [{"key": row['device_id'], "name": mappings.get(row['device_id'], row['device_id'])} for row in cursor.fetchall()]

            emp_scheds_lookup = load_employee_schedules_map(cursor)

            base_query = """
                SELECT
                    l.id,
                    l.badge_or_card_id,
                    COALESCE(e.first_name, %s) as first_name,
                    COALESCE(e.last_name, '') as last_name,
                    COALESCE(e.department, '-') as department,
                    s.start_time as schedule_start,
                    s.end_time as schedule_end,
                    s.late_tolerance_minutes,
                    DATE(l.punch_timestamp) as punch_date,
                    l.punch_timestamp as exact_punch,
                    l.device_id
                FROM attendance_raw_logs l
                LEFT JOIN employees e ON l.badge_or_card_id = e.badge_or_card_id
                LEFT JOIN work_schedules s ON e.schedule_id = s.id
                WHERE DATE(l.punch_timestamp) BETWEEN %s AND %s
                ORDER BY l.punch_timestamp ASC
            """

            cursor.execute(base_query, (unknown_label, extended_start_date, extended_end_date))
            raw_logs = cursor.fetchall()

            grouped = group_logs_by_shift(raw_logs, emp_scheds_lookup, start_date, end_date)
            if device_id and device_id != "ALL":
                grouped = {k: v for k, v in grouped.items() if any(t[2] == device_id for t in v["timestamps"])}

            for key, data in sorted(grouped.items(), key=lambda kv: kv[1]["timestamps"][0][1], reverse=True):
                sorted_ts = sorted(data["timestamps"], key=lambda x: x[1])
                check_in_item = sorted_ts[0]
                check_out_item = sorted_ts[-1] if len(sorted_ts) > 1 else None
                last_dev = check_out_item[2] if check_out_item else check_in_item[2]

                reports.append({
                    "badge_or_card_id": data["badge_or_card_id"],
                    "first_name": data["first_name"],
                    "last_name": data["last_name"],
                    "shift": data["shift"],
                    "punch_date": data["punch_date"],
                    "check_in_id": check_in_item[0],
                    "check_in": check_in_item[1],
                    "check_out_id": check_out_item[0] if check_out_item else None,
                    "check_out": check_out_item[1] if check_out_item else None,
                    "device_id": last_dev
                })

        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de la génération du rapport : {e}")

    report_rows_html = ""
    if reports:
        for row in reports:
            emp_name = f"{row['first_name']} {row['last_name']}".strip()
            check_in = row['check_in']
            check_out = row['check_out']
            raw_dev = row.get('device_id', '-')
            dev_display = mappings.get(raw_dev, raw_dev) if raw_dev in mappings else raw_dev

            check_in_str = str(check_in).split(' ')[1] if check_in else '-'
            check_out_str = str(check_out).split(' ')[1] if check_out else '-'
            if check_in and check_out and check_out.date() > check_in.date():
                check_out_str = f"{check_out_str} (+1j)"

            del_id = row['check_out_id'] if row['check_out_id'] else row['check_in_id']

            shift = row["shift"]
            compliance = evaluate_shift_compliance(check_in, check_out, shift)

            if not compliance["is_complete"]:
                if compliance["is_arrival_valid"]:
                    arr_badge = f'<span class="badge bg-success text-white">{esc(check_in_str)}</span>'
                else:
                    arr_badge = f'<span class="badge bg-danger text-white">{tr("late", current_lang)} ({esc(check_in_str)})</span>'

                report_rows_html += f"""
                            <tr>
                                <td><strong>{row['punch_date']}</strong></td>
                                <td><code>{esc(row['badge_or_card_id'])}</code></td>
                                <td class="text-start ps-4 fw-semibold">{esc(emp_name)}</td>
                                <td>{arr_badge}</td>
                                <td><span class="text-muted fst-italic">{tr("missing", current_lang)}</span></td>
                                <td>-</td>
                                <td>-</td>
                                <td><span class="badge bg-secondary">{esc(dev_display)}</span></td>
                                <td><span class="badge bg-warning text-dark">{tr("absent_inc", current_lang)}</span></td>
                                <td class="no-print">
                                    <a href="/reports/delete/{del_id}" class="btn btn-sm btn-outline-danger" title="{tr("action", current_lang)}" onclick="return confirm('{tr("punch_del_confirm", current_lang)}');"><i class="fa-solid fa-trash"></i></a>
                                </td>
                            </tr>
                """
                continue

            service_seconds, overtime_seconds = compute_service_and_overtime(
                check_in, check_out, shift["start"], shift["end"], shift["is_overnight"]
            )
            work_duration = format_duration_hm(service_seconds)
            overtime_duration = format_duration_hm(overtime_seconds) if overtime_seconds > 0 else "0h 00m"
            ot_badge = (
                f'<span class="badge bg-info bg-opacity-10 text-primary fw-bold">+{overtime_duration}</span>'
                if overtime_seconds > 0
                else '<span class="text-muted small">0h 00m</span>'
            )

            if compliance["is_arrival_valid"]:
                arr_badge = f'<span class="badge bg-success text-white">{esc(check_in_str)}</span>'
            else:
                arr_badge = f'<span class="badge bg-danger text-white">{tr("late", current_lang)} ({esc(check_in_str)})</span>'

            if compliance["is_departure_valid"]:
                dep_badge = f'<span class="badge bg-success text-white">{esc(check_out_str)}</span>'
            else:
                dep_badge = f'<span class="badge bg-warning text-dark">{tr("early_leave", current_lang)} ({esc(check_out_str)})</span>'

            if compliance["is_compliant"]:
                global_status = f'<span class="badge bg-success text-white">{tr("present_ok", current_lang)}</span>'
            else:
                global_status = f'<span class="badge bg-danger text-white">{tr("non_compliant", current_lang)}</span>'

            report_rows_html += f"""
                            <tr>
                                <td><strong>{row['punch_date']}</strong></td>
                                <td><code>{esc(row['badge_or_card_id'])}</code></td>
                                <td class="text-start ps-4 fw-semibold">{esc(emp_name)}</td>
                                <td>{arr_badge}</td>
                                <td>{dep_badge}</td>
                                <td><strong>{work_duration}</strong></td>
                                <td>{ot_badge}</td>
                                <td><span class="badge bg-light text-dark border">{esc(dev_display)}</span></td>
                                <td>{global_status}</td>
                                <td class="no-print">
                                    <a href="/reports/delete/{del_id}" class="btn btn-sm btn-outline-danger" title="{tr("action", current_lang)}" onclick="return confirm('{tr("punch_del_confirm", current_lang)}');"><i class="fa-solid fa-trash"></i></a>
                                </td>
                            </tr>
            """
    else:
        report_rows_html = f"""
                            <tr>
                                <td colspan="10" class="text-center py-4 text-muted">{tr("rep_none", current_lang)}</td>
                            </tr>
        """

    device_options = f'<option value="ALL">{tr("all_terminals", current_lang)}</option>'
    for d in devices:
        selected = 'selected' if device_id == d['key'] else ''
        device_options += f'<option value="{esc(d["key"])}" {selected}>{esc(d["name"])}</option>'

    dev_param = f"&device_id={quote(device_id, safe='')}" if device_id else ""
    export_excel_url = f"/reports/export/excel?start_date={quote(start_date)}&end_date={quote(end_date)}{dev_param}"

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{current_lang}">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{tr("rep_page_title", current_lang)}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
        <style>
            :root {{
                --hik-red: #D71920;
                --hik-red-dark: #B01218;
                --hik-grey: #58595B;
                --hik-dark: #232527;
                --hik-bg: #F4F5F7;
            }}
            body {{
                background-color: var(--hik-bg);
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }}
            .navbar {{
                background: linear-gradient(135deg, #232527 0%, #3A3D40 100%) !important;
                border-bottom: 3px solid var(--hik-red);
            }}
            .btn-primary {{
                background-color: var(--hik-red) !important;
                border-color: var(--hik-red) !important;
                color: #ffffff !important;
            }}
            .btn-primary:hover, .btn-primary:focus {{
                background-color: var(--hik-red-dark) !important;
                border-color: var(--hik-red-dark) !important;
            }}
            .bg-primary {{
                background-color: var(--hik-red) !important;
            }}
            .text-primary {{
                color: var(--hik-red) !important;
            }}
            .card {{
                border: none;
                border-radius: 12px;
                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
            }}
            .card-header {{
                background-color: #ffffff;
                border-bottom: 1px solid #f1f5f9;
                border-top-left-radius: 12px !important;
                border-top-right-radius: 12px !important;
                font-weight: 600;
            }}
            .table th {{
                font-weight: 600;
                color: #475569;
                background-color: #f8fafc !important;
            }}
            @media print {{
                @page {{
                    size: landscape;
                    margin: 5mm;
                }}
                .no-print {{
                    display: none !important;
                }}
                body {{
                    background-color: white !important;
                    font-size: 11pt;
                    width: 100% !important;
                    margin: 0 !important;
                }}
                .container-fluid {{
                    max-width: 100% !important;
                    width: 100% !important;
                    margin: 0 !important;
                    padding: 0 !important;
                }}
                .card {{
                    border: none !important;
                    box-shadow: none !important;
                    width: 100% !important;
                }}
                .card-body {{
                    padding: 0 !important;
                }}
                .table-responsive {{
                    overflow: visible !important;
                    width: 100% !important;
                }}
                .table {{
                    width: 100% !important;
                    max-width: 100% !important;
                }}
            }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark shadow-sm py-3 no-print">
            <div class="container-fluid px-4">
                <span class="navbar-brand mb-0 h5 fw-bold"><i class="fa-solid fa-calendar-days me-2"></i> {tr("rep_header", current_lang)}</span>
                <div class="d-flex align-items-center gap-2 flex-wrap">
                    <a href="/" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-house me-1"></i> {tr("nav_dashboard", current_lang)}</a>
                    <a href="/reports" class="btn btn-light btn-sm px-3 fw-semibold"><i class="fa-solid fa-calendar-days me-1"></i> {tr("nav_reports", current_lang)}</a>
                    <a href="/reports/matrix" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-table-cells me-1"></i> {tr("nav_matrix", current_lang)}</a>
                    <a href="/summary" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-chart-pie me-1"></i> {tr("nav_summary", current_lang)}</a>
                    {lang_switcher_html(current_lang)}
                    <a href="/logout" class="btn btn-danger btn-sm px-3 ms-1"><i class="fa-solid fa-right-from-bracket me-1"></i> {tr("nav_logout", current_lang)}</a>
                </div>
            </div>
        </nav>

        <div class="container-fluid px-4 my-4">
            <div class="card shadow-sm mb-4 no-print">
                <div class="card-header bg-primary text-white py-3">
                    <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-filter me-2"></i> {tr("rep_filter_title", current_lang)}</h5>
                </div>
                <div class="card-body p-4">
                    <form method="GET" action="/reports" class="row g-3">
                        <div class="col-md-4">
                            <label class="form-label text-secondary small fw-bold">{tr("start_date", current_lang)}</label>
                            <input type="date" class="form-control" name="start_date" value="{esc(start_date)}" required>
                        </div>
                        <div class="col-md-4">
                            <label class="form-label text-secondary small fw-bold">{tr("end_date", current_lang)}</label>
                            <input type="date" class="form-control" name="end_date" value="{esc(end_date)}" required>
                        </div>
                        <div class="col-md-2">
                            <label class="form-label text-secondary small fw-bold">{tr("terminal", current_lang)}</label>
                            <select class="form-select" name="device_id">
                                {device_options}
                            </select>
                        </div>
                        <div class="col-md-2 d-flex align-items-end">
                            <button type="submit" class="btn btn-success w-100 py-2 fw-semibold shadow-sm"><i class="fa-solid fa-magnifying-glass me-1"></i> {tr("filter_btn", current_lang)}</button>
                        </div>
                    </form>
                </div>
            </div>

            <div class="card shadow-sm">
                <div class="card-header d-flex justify-content-between align-items-center py-3 flex-wrap gap-2">
                    <h5 class="mb-0 fs-6 fw-bold text-dark"><i class="fa-solid fa-clipboard-user me-2 text-primary"></i> {tr("rep_detail_title", current_lang)} ({len(reports)} {tr("records", current_lang)})</h5>
                    <div class="d-flex gap-2 no-print">
                        <a href="{export_excel_url}" class="btn btn-success btn-sm fw-semibold"><i class="fa-solid fa-file-excel me-1"></i> {tr("export_excel", current_lang)}</a>
                        <button onclick="window.print();" class="btn btn-outline-dark btn-sm fw-semibold"><i class="fa-solid fa-print me-1"></i> {tr("print_pdf", current_lang)}</button>
                    </div>
                </div>
                <div class="card-body p-0">
                    <div class="table-responsive">
                        <table class="table table-striped table-hover mb-0 align-middle text-center">
                            <thead>
                                <tr>
                                    <th>{tr("date", current_lang)}</th>
                                    <th>{tr("matricule", current_lang)}</th>
                                    <th class="text-start ps-4">{tr("employee", current_lang)}</th>
                                    <th>{tr("arrival", current_lang)}</th>
                                    <th>{tr("departure", current_lang)}</th>
                                    <th>{tr("hours", current_lang)}</th>
                                    <th>{tr("overtime", current_lang)}</th>
                                    <th>{tr("device", current_lang)}</th>
                                    <th>{tr("status", current_lang)}</th>
                                    <th class="no-print">{tr("action", current_lang)}</th>
                                </tr>
                            </thead>
                            <tbody>
                                {report_rows_html}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


# --- ROUTE D'EXPORTATION EXCEL DU RAPPORT JOURNALIER ---
@app.get("/reports/export/excel")
async def export_reports_excel(request: Request, start_date: str = None, end_date: str = None, device_id: str = None, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)

    current_lang = get_lang(request, lang)
    unknown_label = tr("unknown", current_lang)
    today_str = date.today().isoformat()
    start_date = start_date or today_str
    end_date = end_date or today_str
    extended_start_date = (_parse_iso_date(start_date) - timedelta(days=2)).isoformat()
    extended_end_date = (_parse_iso_date(end_date) + timedelta(days=1)).isoformat()

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM devices_mapping")
            mappings = {row['device_key']: row['friendly_name'] for row in cursor.fetchall()}

            emp_scheds_lookup = load_employee_schedules_map(cursor)

            base_query = """
                SELECT
                    l.id,
                    l.badge_or_card_id,
                    COALESCE(e.first_name, %s) as first_name,
                    COALESCE(e.last_name, '') as last_name,
                    COALESCE(e.department, '-') as department,
                    s.start_time as schedule_start,
                    s.end_time as schedule_end,
                    s.late_tolerance_minutes,
                    DATE(l.punch_timestamp) as punch_date,
                    l.punch_timestamp as exact_punch,
                    l.device_id
                FROM attendance_raw_logs l
                LEFT JOIN employees e ON l.badge_or_card_id = e.badge_or_card_id
                LEFT JOIN work_schedules s ON e.schedule_id = s.id
                WHERE DATE(l.punch_timestamp) BETWEEN %s AND %s
                ORDER BY l.punch_timestamp ASC
            """
            cursor.execute(base_query, (unknown_label, extended_start_date, extended_end_date))
            raw_logs = cursor.fetchall()
        conn.close()

        grouped = group_logs_by_shift(raw_logs, emp_scheds_lookup, start_date, end_date)
        if device_id and device_id != "ALL":
            grouped = {k: v for k, v in grouped.items() if any(t[2] == device_id for t in v["timestamps"])}

        export_data = []
        for key, info in sorted(grouped.items(), key=lambda kv: kv[1]["timestamps"][0][1], reverse=True):
            sorted_ts = sorted(info["timestamps"], key=lambda x: x[1])
            cin = sorted_ts[0][1]
            cout = sorted_ts[-1][1] if len(sorted_ts) > 1 else None
            last_dev = sorted_ts[-1][2] if len(sorted_ts) > 1 else sorted_ts[0][2]

            cin_str = str(cin).split(' ')[1] if cin else '-'
            cout_str = str(cout).split(' ')[1] if cout else '-'
            if cin and cout and cout.date() > cin.date():
                cout_str = f"{cout_str} (+1j)"
            emp_name = f"{info['first_name']} {info['last_name']}".strip()
            dev_display = mappings.get(last_dev, last_dev)

            p_date = info['punch_date'] if isinstance(info['punch_date'], date) else date.today()
            shift = info["shift"]
            compliance = evaluate_shift_compliance(cin, cout, shift)

            if not compliance["is_complete"]:
                work_duration = "-"
                overtime_duration = "-"
                status = tr("absent_inc", current_lang)
            else:
                service_seconds, overtime_seconds = compute_service_and_overtime(
                    cin, cout, shift["start"], shift["end"], shift["is_overnight"]
                )
                work_duration = format_duration_hm(service_seconds)
                overtime_duration = format_duration_hm(overtime_seconds)
                if compliance["is_compliant"]:
                    status = tr("present_ok", current_lang)
                elif not compliance["is_arrival_valid"]:
                    status = tr("late", current_lang)
                elif not compliance["is_departure_valid"]:
                    status = tr("early_leave", current_lang)
                else:
                    status = tr("non_compliant", current_lang)

            export_data.append({
                tr("excel_col_date", current_lang): str(p_date),
                tr("excel_col_badge", current_lang): info['badge_or_card_id'],
                tr("excel_col_emp", current_lang): emp_name,
                tr("excel_col_dept", current_lang): info['department'],
                tr("excel_col_in", current_lang): cin_str,
                tr("excel_col_out", current_lang): cout_str,
                tr("excel_col_hours", current_lang): work_duration,
                tr("excel_col_overtime", current_lang): overtime_duration,
                tr("excel_col_dev", current_lang): dev_display,
                tr("excel_col_status", current_lang): status
            })

        df = pd.DataFrame(export_data)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name=tr("excel_sheet_rep", current_lang)[:31])
        output.seek(0)

        filename = f"Rapport_Pointage_{start_date}_au_{end_date}.xlsx"
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur export Excel : {e}")
        return RedirectResponse(url="/reports", status_code=303)


@app.get("/reports/matrix", response_class=HTMLResponse)
async def attendance_matrix_report(
    request: Request,
    start_date: str = None,
    end_date: str = None,
    department: str = None,
    search: str = None,
    drh_session: str = Cookie(None),
    lang: str = Cookie(None)
):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    current_lang = get_lang(request, lang)
    today = date.today()
    if not start_date:
        start_date = today.replace(day=1).isoformat()
    if not end_date:
        last_day = calendar.monthrange(today.year, today.month)[1]
        end_date = today.replace(day=last_day).isoformat()

    selected_dept = (department or "").strip()
    search_val = (search or "").strip()

    days_list, emp_matrix, s_date, e_date, departments_list, holidays_map = (
        [],
        [],
        _parse_iso_date(start_date),
        _parse_iso_date(end_date),
        [],
        {},
    )
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            days_list, emp_matrix, s_date, e_date, departments_list, holidays_map = build_monthly_matrix_data(
                cursor,
                start_date,
                end_date,
                tr("unknown", current_lang),
                department_filter=selected_dept,
                search_filter=search_val,
            )
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur matrice mensuelle : {e}")

    num_cols = max(1, len(days_list))
    day_headers_parts = []
    for d in days_list:
        is_holiday = d in holidays_map
        is_sunday = d.weekday() == 6
        th_cls = "day-col"
        title_attr = d.isoformat()
        if is_holiday:
            th_cls += " th-holiday"
            title_attr = f"{d.isoformat()} - {holidays_map[d]}"
        elif is_sunday:
            th_cls += " th-sunday"
            title_attr = f"{d.isoformat()} - {tr('mat_leg_sunday', current_lang)}"
        day_headers_parts.append(f'<th class="{th_cls}" title="{esc(title_attr)}">{d.day}</th>')
    day_headers_html = "".join(day_headers_parts)

    c1 = max(1, num_cols // 3)
    c2 = max(1, num_cols // 3)
    c3 = max(1, num_cols - c1 - c2)

    blocks_html = ""
    for emp in emp_matrix:
        cells_html = ""
        for d in days_list:
            rec = emp["days"].get(d)
            is_holiday = d in holidays_map
            is_sunday = d.weekday() == 6
            is_ontime = bool(rec and rec.get("is_ontime"))

            # Priorité des couleurs : Jour férié > Dimanche > À l'heure > Standard
            cell_classes = ["punch-cell"]
            cell_title = d.isoformat()
            if is_holiday:
                cell_classes.append("cell-holiday")
                cell_title = f"{d.isoformat()} ({holidays_map[d]})"
            elif is_sunday:
                cell_classes.append("cell-sunday")
                cell_title = f"{d.isoformat()} ({tr('mat_leg_sunday', current_lang)})"
            elif is_ontime:
                cell_classes.append("cell-ontime")
                cell_title = f"{d.isoformat()} ({tr('mat_leg_ontime', current_lang)})"
            elif not rec:
                cell_classes.append("empty-cell")

            cls_str = " ".join(cell_classes)
            if rec:
                in_t = esc(rec["in"])
                out_t = esc(rec["out"]) if rec["out"] else "&nbsp;"
                cells_html += f'<td class="{cls_str}" title="{esc(cell_title)}"><div>{in_t}</div><div>{out_t}</div></td>'
            else:
                cells_html += f'<td class="{cls_str}" title="{esc(cell_title)}">&nbsp;<br>&nbsp;</td>'

        emp_key = f"{emp['badge']}_{emp['name']}"
        blocks_html += f"""
            <tr class="emp-meta-row emp-block-row"
                data-emp-key="{esc(emp_key)}"
                data-badge="{esc(str(emp['badge']).lower())}"
                data-name="{esc(emp['name'].lower())}"
                data-dept="{esc(emp['department'].lower())}">
                <td colspan="{c1}" class="text-start ps-2"><strong>{tr("mat_badge", current_lang)}</strong> {esc(emp['badge'])}</td>
                <td colspan="{c2}" class="text-start ps-2"><strong>{tr("mat_name", current_lang)}</strong> {esc(emp['name'])}</td>
                <td colspan="{c3}" class="text-start ps-2"><strong>{tr("mat_dept", current_lang)}</strong> {esc(emp['department'])}</td>
            </tr>
            <tr class="emp-times-row emp-block-row"
                data-emp-key="{esc(emp_key)}"
                data-badge="{esc(str(emp['badge']).lower())}"
                data-name="{esc(emp['name'].lower())}"
                data-dept="{esc(emp['department'].lower())}">
                {cells_html}
            </tr>
        """

    if not emp_matrix:
        blocks_html = f'<tr><td colspan="{num_cols}" class="text-center py-4 text-muted">{tr("rep_none", current_lang)}</td></tr>'

    dept_options_html = f'<option value="">{tr("mat_all_depts", current_lang)}</option>'
    for dept_name in departments_list:
        sel = "selected" if dept_name == selected_dept else ""
        dept_options_html += f'<option value="{esc(dept_name)}" {sel}>{esc(dept_name)}</option>'

    export_url = (
        f"/reports/matrix/export/excel?start_date={quote(s_date.isoformat())}"
        f"&end_date={quote(e_date.isoformat())}"
        f"&department={quote(selected_dept)}"
        f"&search={quote(search_val)}"
    )

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{current_lang}">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{tr("mat_page_title", current_lang)}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
        <style>
            body {{ background-color: #f4f5f7; font-family: 'Segoe UI', Tahoma, sans-serif; }}
            .navbar {{ background: linear-gradient(135deg, #232527 0%, #3A3D40 100%) !important; border-bottom: 3px solid #D71920; }}
            .matrix-sheet {{ background: #fff; padding: 18px; border-radius: 10px; box-shadow: 0 4px 10px rgba(0,0,0,.05); }}
            .matrix-table {{ width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 11px; }}
            .matrix-table th, .matrix-table td {{ border: 1px solid #333; padding: 3px 2px; text-align: center; vertical-align: middle; }}
            .matrix-table th.day-col {{ background: #f1f5f9; font-weight: 700; font-size: 11px; }}
            .matrix-table th.th-sunday {{ background: #f8d7da !important; color: #842029 !important; }}
            .matrix-table th.th-holiday {{ background: #fff3cd !important; color: #664d03 !important; }}
            .emp-meta-row td {{ background: #eef2f6; font-size: 11px; padding: 4px 6px; border-top: 2px solid #111; }}
            .punch-cell {{ line-height: 1.25; font-family: Consolas, monospace; font-size: 10.5px; height: 34px; }}
            .cell-ontime {{ background-color: #d1e7dd !important; color: #0f5132 !important; font-weight: 700; }}
            .cell-sunday {{ background-color: #f8d7da !important; color: #842029 !important; }}
            .cell-holiday {{ background-color: #fff3cd !important; color: #664d03 !important; }}
            .legend-item {{
                display: inline-flex;
                align-items: center;
                gap: 6px;
                padding: 4px 10px;
                border-radius: 6px;
                border: 1px solid #cbd5e1;
                font-size: 12px;
                font-weight: 600;
            }}
            @media print {{
                @page {{ size: A4 landscape; margin: 6mm; }}
                .no-print {{ display: none !important; }}
                body {{ background: #fff !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
                .matrix-sheet {{ box-shadow: none !important; padding: 0 !important; }}
                .matrix-table {{ font-size: 9px; }}
                .punch-cell {{ font-size: 8.5px; height: 28px; padding: 1px; }}
            }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark shadow-sm py-3 no-print">
            <div class="container-fluid px-4">
                <span class="navbar-brand mb-0 h5 fw-bold"><i class="fa-solid fa-table-cells me-2"></i> {tr("mat_header", current_lang)}</span>
                <div class="d-flex align-items-center gap-2 flex-wrap">
                    <a href="/" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-house me-1"></i> {tr("nav_dashboard", current_lang)}</a>
                    <a href="/reports" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-calendar-days me-1"></i> {tr("nav_reports", current_lang)}</a>
                    <a href="/reports/matrix" class="btn btn-light btn-sm px-3 fw-semibold"><i class="fa-solid fa-table-cells me-1"></i> {tr("nav_matrix", current_lang)}</a>
                    <a href="/summary" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-chart-pie me-1"></i> {tr("nav_summary", current_lang)}</a>
                    {lang_switcher_html(current_lang)}
                    <a href="/logout" class="btn btn-danger btn-sm px-3 ms-1"><i class="fa-solid fa-right-from-bracket me-1"></i> {tr("nav_logout", current_lang)}</a>
                </div>
            </div>
        </nav>

        <div class="container-fluid px-4 my-4">
            <div class="card shadow-sm mb-3 no-print">
                <div class="card-body p-3">
                    <form method="GET" action="/reports/matrix" class="row g-2 align-items-end">
                        <div class="col-md-2">
                            <label class="form-label small fw-bold">{tr("start_date", current_lang)}</label>
                            <input type="date" class="form-control form-control-sm" name="start_date" value="{esc(s_date.isoformat())}" required>
                        </div>
                        <div class="col-md-2">
                            <label class="form-label small fw-bold">{tr("end_date", current_lang)}</label>
                            <input type="date" class="form-control form-control-sm" name="end_date" value="{esc(e_date.isoformat())}" required>
                        </div>
                        <div class="col-md-2">
                            <label class="form-label small fw-bold">{tr("emp_dept", current_lang)}</label>
                            <select class="form-select form-select-sm" id="matrixDeptFilter" name="department">
                                {dept_options_html}
                            </select>
                        </div>
                        <div class="col-md-3">
                            <label class="form-label small fw-bold">{tr("mat_search_label", current_lang)}</label>
                            <input type="text" class="form-control form-control-sm" id="matrixSearchInput" name="search" value="{esc(search_val)}" placeholder="{tr("mat_search_ph", current_lang)}">
                        </div>
                        <div class="col-md-3 d-flex flex-wrap gap-1 justify-content-md-end">
                            <button type="submit" class="btn btn-primary btn-sm"><i class="fa-solid fa-magnifying-glass me-1"></i> {tr("filter_btn", current_lang)}</button>
                            <a href="/reports/matrix" class="btn btn-outline-secondary btn-sm">{tr("mat_reset", current_lang)}</a>
                            <a href="{export_url}" id="matrixExcelBtn" class="btn btn-success btn-sm fw-semibold"><i class="fa-solid fa-file-excel me-1"></i> {tr("export_excel", current_lang)}</a>
                            <button type="button" onclick="window.print();" class="btn btn-outline-dark btn-sm fw-semibold"><i class="fa-solid fa-print me-1"></i> {tr("print_pdf", current_lang)}</button>
                        </div>
                    </form>

                    <!-- Légende des couleurs -->
                    <div class="d-flex flex-wrap align-items-center gap-2 mt-3 pt-2 border-top">
                        <span class="small fw-bold text-muted me-1">{tr("mat_legend", current_lang)}</span>
                        <span class="legend-item cell-ontime">
                            <i class="fa-solid fa-circle-check"></i> {tr("mat_leg_ontime", current_lang)}
                        </span>
                        <span class="legend-item cell-sunday">
                            <i class="fa-solid fa-calendar-xmark"></i> {tr("mat_leg_sunday", current_lang)}
                        </span>
                        <span class="legend-item cell-holiday">
                            <i class="fa-solid fa-star"></i> {tr("mat_leg_holiday", current_lang)}
                        </span>
                        <span class="legend-item bg-white text-dark">
                            <i class="fa-regular fa-clock"></i> {tr("mat_leg_other", current_lang)}
                        </span>
                    </div>
                </div>
            </div>

            <div class="matrix-sheet">
                <h5 class="text-center fw-bold mb-2">{tr("mat_sheet_title", current_lang)}</h5>
                <div class="d-flex justify-content-between small mb-2 px-1">
                    <div><strong>{tr("mat_period", current_lang)}</strong> {esc(s_date.isoformat())} ~ {esc(e_date.isoformat())}</div>
                    <div><strong>{tr("mat_edit_date", current_lang)}</strong> {esc(today.isoformat())}</div>
                </div>
                <div class="table-responsive">
                    <table class="matrix-table">
                        <thead>
                            <tr>{day_headers_html}</tr>
                        </thead>
                        <tbody id="matrixTableBody">
                            {blocks_html}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>

        <script>
            document.addEventListener("DOMContentLoaded", function () {{
                const searchInput = document.getElementById("matrixSearchInput");
                const deptSelect = document.getElementById("matrixDeptFilter");
                const rows = Array.from(document.querySelectorAll(".emp-block-row"));

                function filterMatrixLive() {{
                    const q = (searchInput ? searchInput.value : "").toLowerCase().trim();
                    const d = (deptSelect ? deptSelect.value : "").toLowerCase().trim();

                    rows.forEach(trEl => {{
                        const badge = trEl.dataset.badge || "";
                        const name = trEl.dataset.name || "";
                        const dept = trEl.dataset.dept || "";

                        const matchSearch = !q || badge.includes(q) || name.includes(q);
                        const matchDept = !d || dept === d;
                        trEl.style.display = (matchSearch && matchDept) ? "" : "none";
                    }});
                }}

                if (searchInput) searchInput.addEventListener("input", filterMatrixLive);
                if (deptSelect) deptSelect.addEventListener("change", filterMatrixLive);
            }});
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


@app.get("/reports/matrix/export/excel")
async def export_matrix_excel(
    request: Request,
    start_date: str = None,
    end_date: str = None,
    department: str = None,
    search: str = None,
    drh_session: str = Cookie(None),
    lang: str = Cookie(None)
):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)

    current_lang = get_lang(request, lang)
    today = date.today()
    if not start_date:
        start_date = today.replace(day=1).isoformat()
    if not end_date:
        last_day = calendar.monthrange(today.year, today.month)[1]
        end_date = today.replace(day=last_day).isoformat()

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            days_list, emp_matrix, s_date, e_date, _, holidays_map = build_monthly_matrix_data(
                cursor,
                start_date,
                end_date,
                tr("unknown", current_lang),
                department_filter=(department or "").strip(),
                search_filter=(search or "").strip(),
            )
        conn.close()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Grille_Mensuelle"

        num_cols = max(3, len(days_list))
        thin = Side(border_style="thin", color="333333")
        thick = Side(border_style="medium", color="000000")
        grid_border = Border(left=thin, right=thin, top=thin, bottom=thin)
        header_fill = PatternFill("solid", fgColor="EEF2F6")
        day_fill = PatternFill("solid", fgColor="D9E1F2")
        ontime_fill = PatternFill("solid", fgColor="D1E7DD")
        sunday_fill = PatternFill("solid", fgColor="F8D7DA")
        holiday_fill = PatternFill("solid", fgColor="FFF3CD")

        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=num_cols)
        ws.cell(1, 1, tr("mat_sheet_title", current_lang)).font = Font(bold=True, size=14)
        ws.cell(1, 1).alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 24

        mid_col = num_cols // 2
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=mid_col)
        ws.cell(2, 1, f"{tr('mat_period', current_lang)} {s_date.isoformat()} ~ {e_date.isoformat()}").font = Font(bold=True, size=10)
        ws.merge_cells(start_row=2, start_column=mid_col + 1, end_row=2, end_column=num_cols)
        c_edit = ws.cell(2, mid_col + 1, f"{tr('mat_edit_date', current_lang)} {today.isoformat()}")
        c_edit.font = Font(bold=True, size=10)
        c_edit.alignment = Alignment(horizontal="right")

        ws.row_dimensions[3].height = 20
        for idx, d in enumerate(days_list, start=1):
            cell = ws.cell(3, idx, d.day)
            cell.font = Font(bold=True, size=9)
            if d in holidays_map:
                cell.fill = holiday_fill
            elif d.weekday() == 6:
                cell.fill = sunday_fill
            else:
                cell.fill = day_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = grid_border
            ws.column_dimensions[get_column_letter(idx)].width = 6.2

        c1 = max(1, num_cols // 3)
        c2 = max(1, num_cols // 3)

        cur_row = 4
        for emp in emp_matrix:
            ws.row_dimensions[cur_row].height = 18
            ws.merge_cells(start_row=cur_row, start_column=1, end_row=cur_row, end_column=c1)
            ws.merge_cells(start_row=cur_row, start_column=c1 + 1, end_row=cur_row, end_column=c1 + c2)
            ws.merge_cells(start_row=cur_row, start_column=c1 + c2 + 1, end_row=cur_row, end_column=num_cols)

            ws.cell(cur_row, 1, f"{tr('mat_badge', current_lang)} {emp['badge']}")
            ws.cell(cur_row, c1 + 1, f"{tr('mat_name', current_lang)} {emp['name']}")
            ws.cell(cur_row, c1 + c2 + 1, f"{tr('mat_dept', current_lang)} {emp['department']}")

            for col_i in range(1, num_cols + 1):
                cell = ws.cell(cur_row, col_i)
                cell.font = Font(bold=True, size=9)
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="left", vertical="center")
                cell.border = Border(left=thin, right=thin, top=thick, bottom=thin)

            cur_row += 1
            ws.row_dimensions[cur_row].height = 28
            for idx, d in enumerate(days_list, start=1):
                rec = emp["days"].get(d)
                val = f"{rec['in']}\n{rec['out']}".strip() if rec else ""
                cell = ws.cell(cur_row, idx, val)
                cell.font = Font(size=8.5, bold=bool(rec and rec.get("is_ontime")))
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = grid_border

                if d in holidays_map:
                    cell.fill = holiday_fill
                elif d.weekday() == 6:
                    cell.fill = sunday_fill
                elif rec and rec.get("is_ontime"):
                    cell.fill = ontime_fill

            cur_row += 1

        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"Grille_Presence_{s_date.isoformat()}_au_{e_date.isoformat()}.xlsx"
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur export matrice Excel : {e}")
        return RedirectResponse(url="/reports/matrix", status_code=303)


@app.get("/summary", response_class=HTMLResponse)
async def attendance_summary(request: Request, start_date: str = None, end_date: str = None, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    current_lang = get_lang(request, lang)
    unknown_label = tr("unknown", current_lang)
    summary_rows = []
    today_str = date.today().isoformat()

    if not start_date:
        start_date = today_str
    if not end_date:
        end_date = today_str

    extended_start_date = (_parse_iso_date(start_date) - timedelta(days=2)).isoformat()
    extended_end_date = (_parse_iso_date(end_date) + timedelta(days=1)).isoformat()

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            emp_scheds_lookup = load_employee_schedules_map(cursor)
            emp_pay_lookup = load_employee_pay_map(cursor)

            query = """
                SELECT
                    l.id,
                    COALESCE(e.first_name, %s) as first_name,
                    COALESCE(e.last_name, '') as last_name,
                    COALESCE(e.department, '-') as department,
                    l.badge_or_card_id,
                    s.start_time as schedule_start,
                    s.end_time as schedule_end,
                    s.late_tolerance_minutes,
                    DATE(l.punch_timestamp) as punch_date,
                    l.punch_timestamp as exact_punch,
                    l.device_id
                FROM attendance_raw_logs l
                LEFT JOIN employees e ON l.badge_or_card_id = e.badge_or_card_id
                LEFT JOIN work_schedules s ON e.schedule_id = s.id
                WHERE DATE(l.punch_timestamp) BETWEEN %s AND %s
                ORDER BY l.punch_timestamp ASC
            """
            cursor.execute(query, (unknown_label, extended_start_date, extended_end_date))
            raw_logs = cursor.fetchall()

            grouped_shifts = group_logs_by_shift(raw_logs, emp_scheds_lookup, start_date, end_date)

            emp_stats = {}
            for _, info in grouped_shifts.items():
                badge = info['badge_or_card_id']
                name = f"{info['first_name']} {info['last_name']}".strip()

                if badge not in emp_stats:
                    pay_cfg = emp_pay_lookup.get(badge, {})
                    emp_stats[badge] = {
                        "name": name,
                        "present_days": 0,
                        "late_days": 0,
                        "absent_days": 0,
                        "service_seconds": 0,
                        "overtime_seconds": 0,
                        "hourly_rate": _coerce_float(pay_cfg.get("hourly_rate"), DEFAULT_HOURLY_RATE),
                        "overtime_multiplier": _coerce_float(pay_cfg.get("overtime_multiplier"), DEFAULT_OT_MULTIPLIER),
                        "salary_currency": _coerce_currency(pay_cfg.get("salary_currency"), SALARY_CURRENCY),
                    }

                sorted_ts = sorted(info["timestamps"], key=lambda x: x[1])
                cin = sorted_ts[0][1]
                cout = sorted_ts[-1][1] if len(sorted_ts) > 1 else None
                shift = info["shift"]
                compliance = evaluate_shift_compliance(cin, cout, shift)

                if not compliance["is_complete"]:
                    emp_stats[badge]["absent_days"] += 1
                else:
                    if compliance["is_arrival_valid"]:
                        emp_stats[badge]["present_days"] += 1
                    else:
                        emp_stats[badge]["late_days"] += 1
                        emp_stats[badge]["present_days"] += 1

                    srv_secs, ot_secs = compute_service_and_overtime(
                        cin, cout, shift["start"], shift["end"], shift["is_overnight"]
                    )
                    emp_stats[badge]["service_seconds"] += srv_secs
                    emp_stats[badge]["overtime_seconds"] += ot_secs

            for badge, data in emp_stats.items():
                srv_secs = data["service_seconds"]
                ot_secs = data["overtime_seconds"]
                formatted_service = format_duration_hm(srv_secs)
                formatted_overtime = format_duration_hm(ot_secs)

                base_sal, ot_sal = compute_salary_breakdown(
                    srv_secs, ot_secs, data["hourly_rate"], data["overtime_multiplier"]
                )
                curr = data["salary_currency"]

                summary_rows.append({
                    "badge": badge,
                    "employee": data["name"],
                    "present_days": data["present_days"],
                    "late_days": data["late_days"],
                    "absent_days": data["absent_days"],
                    "worked_hours": formatted_service,
                    "overtime_hours": formatted_overtime,
                    "has_overtime": ot_secs > 0,
                    "base_salary_formatted": format_salary_amount(base_sal, curr),
                    "ot_salary_formatted": format_salary_amount(ot_sal, curr),
                })

        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de la génération du rapport de synthèse : {e}")

    summary_table_rows = ""
    if summary_rows:
        for row in summary_rows:
            ot_cell = (
                f'<span class="badge bg-info bg-opacity-10 text-primary fw-bold">+{row["overtime_hours"]}</span>'
                if row["has_overtime"]
                else f'<span class="text-muted">{row["overtime_hours"]}</span>'
            )
            ot_sal_cell = (
                f'<span class="fw-bold text-primary">{row["ot_salary_formatted"]}</span>'
                if row["has_overtime"]
                else f'<span class="text-muted">{row["ot_salary_formatted"]}</span>'
            )
            summary_table_rows += f"""
                                <tr>
                                    <td class="text-start ps-4 fw-semibold">{esc(row['employee'])}</td>
                                    <td><span class="badge bg-success bg-opacity-10 text-success">{row['present_days']}</span></td>
                                    <td><span class="badge bg-danger bg-opacity-10 text-danger">{row['absent_days']}</span></td>
                                    <td><span class="badge bg-warning bg-opacity-20 text-dark">{row['late_days']}</span></td>
                                    <td class="fw-bold text-primary">{row['worked_hours']}</td>
                                    <td>{ot_cell}</td>
                                    <td class="fw-bold text-success">{row['base_salary_formatted']}</td>
                                    <td class="pe-4">{ot_sal_cell}</td>
                                </tr>
            """
    else:
        summary_table_rows = f"""
                                <tr>
                                    <td colspan="8" class="text-center py-4 text-muted">{tr("sum_none", current_lang)}</td>
                                </tr>
        """

    export_summary_url = f"/summary/export/excel?start_date={quote(start_date)}&end_date={quote(end_date)}"

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{current_lang}">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{tr("sum_page_title", current_lang)}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
        <style>
            :root {{
                --hik-red: #D71920;
                --hik-red-dark: #B01218;
                --hik-grey: #58595B;
                --hik-dark: #232527;
                --hik-bg: #F4F5F7;
            }}
            body {{
                background-color: var(--hik-bg);
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }}
            .navbar {{
                background: linear-gradient(135deg, #232527 0%, #3A3D40 100%) !important;
                border-bottom: 3px solid var(--hik-red);
            }}
            .btn-primary {{
                background-color: var(--hik-red) !important;
                border-color: var(--hik-red) !important;
                color: #ffffff !important;
            }}
            .btn-primary:hover, .btn-primary:focus {{
                background-color: var(--hik-red-dark) !important;
                border-color: var(--hik-red-dark) !important;
            }}
            .bg-primary {{
                background-color: var(--hik-red) !important;
            }}
            .text-primary {{
                color: var(--hik-red) !important;
            }}
            .card {{
                border: none;
                border-radius: 12px;
                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
            }}
            .card-header {{
                background-color: #ffffff;
                border-bottom: 1px solid #f1f5f9;
                border-top-left-radius: 12px !important;
                border-top-right-radius: 12px !important;
                font-weight: 600;
            }}
            .table th {{
                font-weight: 600;
                color: #475569;
                background-color: #f8fafc !important;
            }}
            @media print {{
                @page {{
                    size: landscape;
                    margin: 5mm;
                }}
                .no-print {{
                    display: none !important;
                }}
                body {{
                    background-color: white !important;
                    font-size: 10pt;
                    width: 100% !important;
                    margin: 0 !important;
                }}
                .container-fluid {{
                    max-width: 100% !important;
                    width: 100% !important;
                    margin: 0 !important;
                    padding: 0 !important;
                }}
                .card {{
                    border: none !important;
                    box-shadow: none !important;
                    width: 100% !important;
                }}
                .card-body {{
                    padding: 0 !important;
                }}
                .table-responsive {{
                    overflow: visible !important;
                    width: 100% !important;
                }}
                .table {{
                    width: 100% !important;
                    max-width: 100% !important;
                }}
            }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark shadow-sm py-3 no-print">
            <div class="container-fluid px-4">
                <span class="navbar-brand mb-0 h5 fw-bold"><i class="fa-solid fa-chart-pie me-2"></i> {tr("sum_header", current_lang)}</span>
                <div class="d-flex align-items-center gap-2 flex-wrap">
                    <a href="/" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-house me-1"></i> {tr("nav_dashboard", current_lang)}</a>
                    <a href="/reports" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-calendar-days me-1"></i> {tr("nav_reports", current_lang)}</a>
                    <a href="/reports/matrix" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-table-cells me-1"></i> {tr("nav_matrix", current_lang)}</a>
                    <a href="/summary" class="btn btn-light btn-sm px-3 fw-semibold"><i class="fa-solid fa-chart-pie me-1"></i> {tr("nav_summary", current_lang)}</a>
                    {lang_switcher_html(current_lang)}
                    <a href="/logout" class="btn btn-danger btn-sm px-3 ms-1"><i class="fa-solid fa-right-from-bracket me-1"></i> {tr("nav_logout", current_lang)}</a>
                </div>
            </div>
        </nav>

        <div class="container-fluid px-4 my-4">
            <div class="card shadow-sm mb-4 no-print">
                <div class="card-header bg-primary text-white py-3">
                    <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-filter me-2"></i> {tr("sum_filter_title", current_lang)}</h5>
                </div>
                <div class="card-body p-4">
                    <form method="GET" action="/summary" class="row g-3">
                        <div class="col-md-5">
                            <label class="form-label text-secondary small fw-bold">{tr("start_date", current_lang)}</label>
                            <input type="date" class="form-control" name="start_date" value="{esc(start_date)}" required>
                        </div>
                        <div class="col-md-5">
                            <label class="form-label text-secondary small fw-bold">{tr("end_date", current_lang)}</label>
                            <input type="date" class="form-control" name="end_date" value="{esc(end_date)}" required>
                        </div>
                        <div class="col-md-2 d-flex align-items-end">
                            <button type="submit" class="btn btn-success w-100 py-2 fw-semibold shadow-sm"><i class="fa-solid fa-magnifying-glass me-1"></i> {tr("filter_btn", current_lang)}</button>
                        </div>
                    </form>
                </div>
            </div>

            <div class="card shadow-sm">
                <div class="card-header d-flex justify-content-between align-items-center py-3 flex-wrap gap-2">
                    <h5 class="mb-0 fs-6 fw-bold text-dark"><i class="fa-solid fa-clipboard-user me-2 text-primary"></i> {tr("sum_report_title", current_lang)} ({len(summary_rows)} {tr("collaborators", current_lang)})</h5>
                    <div class="d-flex gap-2 no-print">
                        <a href="{export_summary_url}" class="btn btn-success btn-sm fw-semibold"><i class="fa-solid fa-file-excel me-1"></i> {tr("export_summary_excel", current_lang)}</a>
                        <button onclick="window.print();" class="btn btn-outline-dark btn-sm fw-semibold"><i class="fa-solid fa-print me-1"></i> {tr("print_pdf", current_lang)}</button>
                    </div>
                </div>
                <div class="card-body p-0">
                    <div class="table-responsive">
                        <table class="table table-striped table-hover mb-0 align-middle text-center">
                            <thead>
                                <tr>
                                    <th class="text-start ps-4">{tr("employee", current_lang)}</th>
                                    <th>{tr("sum_present_days", current_lang)}</th>
                                    <th>{tr("sum_absent_days", current_lang)}</th>
                                    <th>{tr("sum_late_days", current_lang)}</th>
                                    <th>{tr("sum_worked_hours", current_lang)}</th>
                                    <th>{tr("sum_overtime_hours", current_lang)}</th>
                                    <th>{tr("sum_base_salary", current_lang)}</th>
                                    <th class="pe-4">{tr("sum_ot_salary", current_lang)}</th>
                                </tr>
                            </thead>
                            <tbody>
                                {summary_table_rows}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


# --- ROUTE D'EXPORTATION EXCEL DE LA SYNTHÈSE ---
@app.get("/summary/export/excel")
async def export_summary_excel(request: Request, start_date: str = None, end_date: str = None, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)

    current_lang = get_lang(request, lang)
    unknown_label = tr("unknown", current_lang)
    today_str = date.today().isoformat()
    start_date = start_date or today_str
    end_date = end_date or today_str
    extended_start_date = (_parse_iso_date(start_date) - timedelta(days=2)).isoformat()
    extended_end_date = (_parse_iso_date(end_date) + timedelta(days=1)).isoformat()

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            emp_scheds_lookup = load_employee_schedules_map(cursor)
            emp_pay_lookup = load_employee_pay_map(cursor)

            query = """
                SELECT
                    l.id,
                    COALESCE(e.first_name, %s) as first_name,
                    COALESCE(e.last_name, '') as last_name,
                    COALESCE(e.department, '-') as department,
                    l.badge_or_card_id,
                    s.start_time as schedule_start,
                    s.end_time as schedule_end,
                    s.late_tolerance_minutes,
                    DATE(l.punch_timestamp) as punch_date,
                    l.punch_timestamp as exact_punch,
                    l.device_id
                FROM attendance_raw_logs l
                LEFT JOIN employees e ON l.badge_or_card_id = e.badge_or_card_id
                LEFT JOIN work_schedules s ON e.schedule_id = s.id
                WHERE DATE(l.punch_timestamp) BETWEEN %s AND %s
                ORDER BY l.punch_timestamp ASC
            """
            cursor.execute(query, (unknown_label, extended_start_date, extended_end_date))
            raw_logs = cursor.fetchall()
        conn.close()

        grouped_shifts = group_logs_by_shift(raw_logs, emp_scheds_lookup, start_date, end_date)

        emp_stats = {}
        for _, info in grouped_shifts.items():
            badge = info['badge_or_card_id']
            name = f"{info['first_name']} {info['last_name']}".strip()

            if badge not in emp_stats:
                pay_cfg = emp_pay_lookup.get(badge, {})
                emp_stats[badge] = {
                    "name": name,
                    "present_days": 0,
                    "late_days": 0,
                    "absent_days": 0,
                    "service_seconds": 0,
                    "overtime_seconds": 0,
                    "hourly_rate": _coerce_float(pay_cfg.get("hourly_rate"), DEFAULT_HOURLY_RATE),
                    "overtime_multiplier": _coerce_float(pay_cfg.get("overtime_multiplier"), DEFAULT_OT_MULTIPLIER),
                    "salary_currency": _coerce_currency(pay_cfg.get("salary_currency"), SALARY_CURRENCY),
                }

            sorted_ts = sorted(info["timestamps"], key=lambda x: x[1])
            cin = sorted_ts[0][1]
            cout = sorted_ts[-1][1] if len(sorted_ts) > 1 else None
            shift = info["shift"]
            compliance = evaluate_shift_compliance(cin, cout, shift)

            if not compliance["is_complete"]:
                emp_stats[badge]["absent_days"] += 1
            else:
                if compliance["is_arrival_valid"]:
                    emp_stats[badge]["present_days"] += 1
                else:
                    emp_stats[badge]["late_days"] += 1
                    emp_stats[badge]["present_days"] += 1

                srv_secs, ot_secs = compute_service_and_overtime(
                    cin, cout, shift["start"], shift["end"], shift["is_overnight"]
                )
                emp_stats[badge]["service_seconds"] += srv_secs
                emp_stats[badge]["overtime_seconds"] += ot_secs

        export_summary = []
        for badge, data in emp_stats.items():
            base_sal, ot_sal = compute_salary_breakdown(
                data["service_seconds"], data["overtime_seconds"], data["hourly_rate"], data["overtime_multiplier"]
            )
            curr = data["salary_currency"]
            export_summary.append({
                tr("excel_col_badge", current_lang): badge,
                tr("excel_col_emp", current_lang): data["name"],
                tr("excel_col_present", current_lang): data["present_days"],
                tr("excel_col_absent", current_lang): data["absent_days"],
                tr("excel_col_late", current_lang): data["late_days"],
                tr("excel_col_total_hours", current_lang): format_duration_hm(data["service_seconds"]),
                tr("excel_col_total_overtime", current_lang): format_duration_hm(data["overtime_seconds"]),
                tr("excel_col_base_salary", current_lang): format_salary_amount(base_sal, curr),
                tr("excel_col_ot_salary", current_lang): format_salary_amount(ot_sal, curr)
            })

        df = pd.DataFrame(export_summary)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name=tr("excel_sheet_sum", current_lang)[:31])
        output.seek(0)

        filename = f"Synthese_Presence_{start_date}_au_{end_date}.xlsx"
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur export Synthèse Excel : {e}")
        return RedirectResponse(url="/viewer-export" if role == "viewer" else "/summary", status_code=303)


@app.post("/employees/add")
async def add_employee(
    badge_or_card_id: str = Form(...),
    first_name: str = Form(...),
    last_name: str = Form(...),
    department: str = Form(None),
    hourly_rate: float = Form(DEFAULT_HOURLY_RATE),
    overtime_multiplier: float = Form(DEFAULT_OT_MULTIPLIER),
    salary_currency: str = Form(SALARY_CURRENCY),
    schedule_ids: list[int] = Form(default=[]),
    drh_session: str = Cookie(None)
):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    clean_badge = badge_or_card_id.strip()
    primary_sched_id = schedule_ids[0] if schedule_ids else None
    clean_rate = _coerce_float(hourly_rate, DEFAULT_HOURLY_RATE)
    clean_mult = _coerce_float(overtime_multiplier, DEFAULT_OT_MULTIPLIER)
    clean_curr = _coerce_currency(salary_currency, SALARY_CURRENCY)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO employees (badge_or_card_id, first_name, last_name, department, hourly_rate, overtime_multiplier, salary_currency, schedule_id, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (badge_or_card_id) DO UPDATE
                SET first_name = EXCLUDED.first_name,
                    last_name = EXCLUDED.last_name,
                    department = EXCLUDED.department,
                    hourly_rate = EXCLUDED.hourly_rate,
                    overtime_multiplier = EXCLUDED.overtime_multiplier,
                    salary_currency = EXCLUDED.salary_currency,
                    schedule_id = EXCLUDED.schedule_id,
                    is_active = EXCLUDED.is_active
                """,
                (
                    clean_badge,
                    first_name.strip(),
                    last_name.strip(),
                    department.strip() if department else None,
                    clean_rate,
                    clean_mult,
                    clean_curr,
                    primary_sched_id,
                    True
                )
            )
            cursor.execute("DELETE FROM employee_schedules WHERE badge_or_card_id = %s", (clean_badge,))
            for sid in set(schedule_ids):
                cursor.execute(
                    "INSERT INTO employee_schedules (badge_or_card_id, schedule_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    (clean_badge, sid)
                )
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de l'ajout de l'employé : {e}")

    return RedirectResponse(url="/", status_code=303)


@app.get("/employees/delete/{badge_id:path}")
async def delete_employee(badge_id: str, drh_session: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM employee_schedules WHERE badge_or_card_id = %s", (badge_id,))
            cursor.execute("DELETE FROM attendance_raw_logs WHERE badge_or_card_id = %s", (badge_id,))
            cursor.execute("DELETE FROM employees WHERE badge_or_card_id = %s", (badge_id,))
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de la suppression de l'employé : {e}")

    return RedirectResponse(url="/", status_code=303)


@app.get("/employees/edit/{badge_id:path}", response_class=HTMLResponse)
async def edit_employee_page(request: Request, badge_id: str, drh_session: str = Cookie(None), lang: str = Cookie(None)):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    current_lang = get_lang(request, lang)
    employee = None
    schedules = []
    assigned_ids = set()
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM employees WHERE badge_or_card_id = %s", (badge_id,))
            employee = cursor.fetchone()

            cursor.execute("SELECT schedule_id FROM employee_schedules WHERE badge_or_card_id = %s", (badge_id,))
            assigned_ids = {r['schedule_id'] for r in cursor.fetchall()}
            if not assigned_ids and employee and employee.get('schedule_id'):
                assigned_ids.add(employee['schedule_id'])

            cursor.execute("SELECT * FROM work_schedules ORDER BY id ASC")
            schedules = cursor.fetchall()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de la récupération de l'employé : {e}")

    if not employee:
        return RedirectResponse(url="/", status_code=303)

    sched_options_html = ""
    for s in schedules:
        sel = 'selected' if s['id'] in assigned_ids else ''
        sched_options_html += f'<option value="{s["id"]}" {sel}>{esc(s["name"])} ({str(s["start_time"])[:5]} - {str(s["end_time"])[:5]})</option>'

    emp_rate_val = _coerce_float(employee.get('hourly_rate'), DEFAULT_HOURLY_RATE)
    emp_mult_val = _coerce_float(employee.get('overtime_multiplier'), DEFAULT_OT_MULTIPLIER)
    emp_curr_val = _coerce_currency(employee.get('salary_currency'), SALARY_CURRENCY)
    badge_enc = quote(str(badge_id), safe='')

    html_content = f"""
    <!DOCTYPE html>
    <html lang="{current_lang}">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{tr("emp_edit_title", current_lang)}</title>
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
        <style>
            body {{ background-color: #f4f5f7; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }}
            .navbar {{ background: linear-gradient(135deg, #232527 0%, #3A3D40 100%) !important; border-bottom: 3px solid #D71920; }}
            .card {{ border: none; border-radius: 12px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); }}
            .bg-primary, .btn-primary {{ background-color: #D71920 !important; border-color: #D71920 !important; }}
            .btn-primary:hover {{ background-color: #B01218 !important; border-color: #B01218 !important; }}
        </style>
    </head>
    <body>
        <nav class="navbar navbar-dark shadow-sm py-3">
            <div class="container-fluid px-4">
                <span class="navbar-brand mb-0 h5 fw-bold"><i class="fa-solid fa-user-pen me-2"></i> {tr("emp_edit_header", current_lang)}</span>
                <div class="d-flex align-items-center gap-2">
                    {lang_switcher_html(current_lang)}
                    <a href="/" class="btn btn-outline-light btn-sm px-3"><i class="fa-solid fa-house me-1"></i> {tr("nav_dashboard", current_lang)}</a>
                </div>
            </div>
        </nav>

        <div class="container my-5" style="max-width: 600px;">
            <div class="card shadow-sm">
                <div class="card-header bg-primary text-white py-3">
                    <h5 class="mb-0 fs-6 fw-bold"><i class="fa-solid fa-user-gear me-2"></i> {tr("emp_edit_sub", current_lang)} {esc(employee['first_name'])} {esc(employee['last_name'])}</h5>
                </div>
                <div class="card-body p-4">
                    <form action="/employees/update/{badge_enc}" method="POST">
                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">{tr("emp_badge", current_lang)}</label>
                            <input type="text" class="form-control" name="badge_or_card_id" value="{esc(employee['badge_or_card_id'])}" required>
                        </div>
                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">{tr("emp_firstname", current_lang)}</label>
                            <input type="text" class="form-control" name="first_name" value="{esc(employee['first_name'])}" required>
                        </div>
                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">{tr("emp_lastname", current_lang)}</label>
                            <input type="text" class="form-control" name="last_name" value="{esc(employee['last_name'])}" required>
                        </div>
                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">{tr("emp_dept", current_lang)}</label>
                            <input type="text" class="form-control" name="department" value="{esc(employee.get('department') or '')}">
                        </div>
                        <div class="row">
                            <div class="col-md-6 mb-3">
                                <label class="form-label text-secondary small fw-bold">{tr("emp_hourly_rate", current_lang)}</label>
                                <input type="number" step="0.01" min="0" class="form-control" name="hourly_rate" value="{emp_rate_val:g}">
                            </div>
                            <div class="col-md-6 mb-3">
                                <label class="form-label text-secondary small fw-bold">{tr("emp_ot_mult", current_lang)}</label>
                                <input type="number" step="0.05" min="0" class="form-control" name="overtime_multiplier" value="{emp_mult_val:g}">
                            </div>
                        </div>
                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">{tr("emp_currency", current_lang)}</label>
                            <select class="form-select" name="salary_currency">
                                {currency_options_html(emp_curr_val)}
                            </select>
                        </div>
                        <div class="mb-3">
                            <label class="form-label text-secondary small fw-bold">{tr("emp_sched", current_lang)}</label>
                            <select class="form-select" name="schedule_ids" multiple size="5">
                                {sched_options_html}
                            </select>
                            <div class="form-text small">{tr("emp_sched_help", current_lang)}</div>
                        </div>
                        <div class="mb-3 form-check">
                            <input type="checkbox" class="form-check-input" id="is_active" name="is_active" value="true" {'checked' if employee.get('is_active') else ''}>
                            <label class="form-check-label small fw-bold text-secondary" for="is_active">{tr("emp_active_chk", current_lang)}</label>
                        </div>
                        <div class="d-flex gap-2">
                            <button type="submit" class="btn btn-primary w-100 py-2 fw-semibold shadow-sm"><i class="fa-solid fa-check me-2"></i> {tr("save_btn", current_lang)}</button>
                            <a href="/" class="btn btn-secondary w-100 py-2 fw-semibold shadow-sm text-center text-decoration-none pt-2">{tr("cancel_btn", current_lang)}</a>
                        </div>
                    </form>
                </div>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


@app.post("/employees/update/{old_badge_id:path}")
async def update_employee(
    old_badge_id: str,
    badge_or_card_id: str = Form(...),
    first_name: str = Form(...),
    last_name: str = Form(...),
    department: str = Form(None),
    hourly_rate: float = Form(DEFAULT_HOURLY_RATE),
    overtime_multiplier: float = Form(DEFAULT_OT_MULTIPLIER),
    salary_currency: str = Form(SALARY_CURRENCY),
    schedule_ids: list[int] = Form(default=[]),
    is_active: str = Form(None),
    drh_session: str = Cookie(None)
):
    role = get_session_role(drh_session)
    if not role:
        return RedirectResponse(url="/login", status_code=303)
    if role == "supervisor":
        return RedirectResponse(url="/supervisor", status_code=303)
    if role == "viewer":
        return RedirectResponse(url="/viewer-export", status_code=303)

    is_active_bool = True if is_active == "true" else False
    new_badge = badge_or_card_id.strip()
    primary_sched_id = schedule_ids[0] if schedule_ids else None
    clean_rate = _coerce_float(hourly_rate, DEFAULT_HOURLY_RATE)
    clean_mult = _coerce_float(overtime_multiplier, DEFAULT_OT_MULTIPLIER)
    clean_curr = _coerce_currency(salary_currency, SALARY_CURRENCY)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM employee_schedules WHERE badge_or_card_id = %s", (old_badge_id,))
            cursor.execute(
                """
                UPDATE employees
                SET badge_or_card_id = %s, first_name = %s, last_name = %s, department = %s, hourly_rate = %s, overtime_multiplier = %s, salary_currency = %s, schedule_id = %s, is_active = %s
                WHERE badge_or_card_id = %s
                """,
                (
                    new_badge,
                    first_name.strip(),
                    last_name.strip(),
                    department.strip() if department else None,
                    clean_rate,
                    clean_mult,
                    clean_curr,
                    primary_sched_id,
                    is_active_bool,
                    old_badge_id
                )
            )
            for sid in set(schedule_ids):
                cursor.execute(
                    "INSERT INTO employee_schedules (badge_or_card_id, schedule_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    (new_badge, sid)
                )
            conn.commit()
        conn.close()
    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur lors de la mise à jour de l'employé : {e}")

    return RedirectResponse(url="/", status_code=303)


@app.post("/api/v1/attendance-webhook")
async def receive_attendance(request: Request):
    conn = None
    try:
        body = await request.body()
        raw_text = body.decode("utf-8", errors="ignore")

        print("=== REQUÊTE HIKVISION REÇUE ===")
        print(raw_text)
        print("================================")

        employee_no = "UNKNOWN"
        device_id = None
        punch_type = "IN"
        data = None

        query_dev = request.query_params.get("dev")
        if query_dev:
            device_id = f"Terminal_{query_dev.strip()}"

        json_match = re.search(r'\{[\s\S]*\}', raw_text)
        json_str = json_match.group(0) if json_match else raw_text

        try:
            data = json.loads(json_str)

            def find_key(obj, key):
                if isinstance(obj, dict):
                    if key in obj and obj[key] is not None and str(obj[key]).strip() != "":
                        return str(obj[key]).strip()
                    for _, v in obj.items():
                        res = find_key(v, key)
                        if res:
                            return res
                elif isinstance(obj, list):
                    for item in obj:
                        res = find_key(item, key)
                        if res:
                            return res
                return None

            if not device_id:
                for key_candidate in ["serialNo", "serialNumber", "deviceID", "deviceSerialNo", "macAddress", "ipAddress", "deviceIpAddress"]:
                    val = find_key(data, key_candidate)
                    if val:
                        device_id = val
                        break

            acs_event = data.get("AccessControllerEvent") if isinstance(data, dict) else None
            if isinstance(acs_event, dict) and acs_event.get("employeeNoString") is not None and str(acs_event["employeeNoString"]).strip() != "":
                employee_no = str(acs_event["employeeNoString"]).strip()
            elif isinstance(acs_event, dict) and acs_event.get("employeeNo") is not None and str(acs_event["employeeNo"]).strip() != "":
                employee_no = str(acs_event["employeeNo"]).strip()
            else:
                for key_candidate in ["employeeNoString", "employeeNo"]:
                    val = find_key(data, key_candidate)
                    if val:
                        employee_no = val
                        break
        except Exception as e:
            print(f"Erreur parsing JSON Hikvision : {e}")

        if not device_id:
            for dev_pattern in [
                r'"(?:serialNo|serialNumber|deviceID|deviceSerialNo|macAddress)"\s*[:=]\s*["\']?([^"\'<>,\s]+)["\']?',
                r'<(?:serialNo|serialNumber|deviceID|macAddress)>([^<]+)</(?:serialNo|serialNumber|deviceID|macAddress)>'
            ]:
                m_dev = re.search(dev_pattern, raw_text)
                if m_dev:
                    device_id = m_dev.group(1).strip()
                    break

        if employee_no == "UNKNOWN":
            for pattern in [
                r'"(?:employeeNoString|employeeNo)"\s*[:=]\s*["\']?([^"\'<>,\s]+)["\']?',
                r'<employeeNoString>([^<]+)</employeeNoString>',
                r'<employeeNo>([^<]+)</employeeNo>'
            ]:
                match = re.search(pattern, raw_text)
                if match:
                    employee_no = match.group(1).strip()
                    break

        if (
            employee_no == "UNKNOWN"
            or not employee_no
            or len(employee_no) > 15
            or employee_no.startswith("18446744073609")
        ):
            return Response(content="<Response><statusString>IGNORED</statusString></Response>", media_type="application/xml", status_code=200)

        if not device_id:
            forwarded = request.headers.get("x-forwarded-for")
            if forwarded:
                client_host = forwarded.split(",")[0].strip()
            else:
                client_host = request.client.host if request.client else "UNKNOWN_IP"
            device_id = f"IP_{client_host}"

        # Utilise l'horodatage réel de l'événement Hikvision (support mode hors-ligne), sinon l'heure locale
        event_punch_time = extract_event_timestamp(data, raw_text)

        print(f"-> Pointage validé | Matricule : {employee_no} | Appareil : {device_id} | Horodatage : {event_punch_time}")

        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO devices_mapping (device_key, friendly_name)
                VALUES (%s, %s)
                ON CONFLICT (device_key) DO NOTHING
                """,
                (device_id, device_id)
            )
            cursor.execute(
                """
                INSERT INTO attendance_raw_logs (badge_or_card_id, punch_timestamp, device_id, punch_type)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (badge_or_card_id, punch_timestamp, device_id) DO NOTHING
                """,
                (employee_no, event_punch_time, device_id, punch_type)
            )
            conn.commit()
        conn.close()

        return Response(content="<Response><statusString>OK</statusString></Response>", media_type="application/xml", status_code=200)

    except Exception as e:
        if conn:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass
        print(f"Erreur critique webhook : {e}")
        return Response(content=f"<Response><statusString>ERROR: {str(e)}</statusString></Response>", media_type="application/xml", status_code=500)
