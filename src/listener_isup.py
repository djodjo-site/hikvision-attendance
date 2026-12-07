from datetime import date, datetime, time, timedelta
from typing import Optional
from fastapi import APIRouter, Request, Query, Depends
from fastapi.responses import HTMLResponse
from psycopg2.extras import RealDictCursor

router = APIRouter()

# Jours fériés (format YYYY-MM-DD) — à adapter ou charger depuis une table/config
JOURS_FERIES = {
    "2026-01-01",  # Nouvel an
    "2026-01-04",  # Martyrs de l'indépendance
    "2026-01-16",  # Héros nationaux
    "2026-01-17",  # Héros nationaux
    "2026-05-01",  # Fête du travail
    "2026-05-17",  # Libération
    "2026-06-30",  # Indépendance
    "2026-08-01",  # Fête des parents
    "2026-12-25",  # Noël
}

# Seuils par défaut pour considérer l'entrée et la sortie "à l'heure"
HEURE_ENTREE_LIMITE = time(8, 15)   # Entrée à l'heure si <= 08:15
HEURE_SORTIE_LIMITE = time(17, 0)   # Sortie à l'heure si >= 17:00


def evaluer_journee(
    date_str: str,
    heures_str_list: list[str],
    heure_entree_limite: time = HEURE_ENTREE_LIMITE,
    heure_sortie_limite: time = HEURE_SORTIE_LIMITE,
) -> dict:
    """
    Retourne un dictionnaire décrivant le statut visuel d'une case jour :
    - 'sunday'   : Dimanche
    - 'holiday'  : Jour férié
    - 'ontime'   : Entrée et sortie à l'heure
    - 'normal'   : Cas standard
    """
    dt = datetime.strptime(date_str, "%Y-%m-%d").date()
    is_sunday = dt.weekday() == 6
    is_holiday = date_str in JOURS_FERIES

    heures_parsed = []
    for h in heures_str_list:
        h_clean = h.strip()[:5]
        try:
            heures_parsed.append(datetime.strptime(h_clean, "%H:%M").time())
        except ValueError:
            continue

    heures_parsed.sort()
    is_ontime = False
    if len(heures_parsed) >= 2:
        premiere_entree = heures_parsed[0]
        derniere_sortie = heures_parsed[-1]
        is_ontime = (
            premiere_entree <= heure_entree_limite
            and derniere_sortie >= heure_sortie_limite
        )

    # Priorité d'affichage : Jour férié > Dimanche > À l'heure > Normal
    if is_holiday:
        css_class = "cell-holiday"
        badge_label = "Férié"
    elif is_sunday:
        css_class = "cell-sunday"
        badge_label = "Dim."
    elif is_ontime:
        css_class = "cell-ontime"
        badge_label = "À l'heure"
    else:
        css_class = "cell-normal"
        badge_label = ""

    return {
        "date": date_str,
        "day_num": dt.day,
        "heures": [t.strftime("%H:%M") for t in heures_parsed],
        "css_class": css_class,
        "badge_label": badge_label,
        "is_sunday": is_sunday,
        "is_holiday": is_holiday,
        "is_ontime": is_ontime,
    }


@router.get("/grille-mensuelle", response_class=HTMLResponse)
def grille_mensuelle(
    request: Request,
    date_debut: str = "2026-12-01",
    date_fin: str = "2026-12-31",
    departement: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    conn=Depends(get_db_connection),
):
    d_start = datetime.strptime(date_debut, "%Y-%m-%d").date()
    d_end = datetime.strptime(date_fin, "%Y-%m-%d").date()
    if d_end < d_start:
        d_start, d_end = d_end, d_start

    # Liste de toutes les dates de la période sélectionnée
    liste_dates: list[date] = []
    cur_date = d_start
    while cur_date <= d_end:
        liste_dates.append(cur_date)
        cur_date += timedelta(days=1)

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # 1. Liste des départements pour le menu déroulant
        cur.execute("""
            SELECT DISTINCT departement
            FROM employes
            WHERE departement IS NOT NULL AND TRIM(departement) <> ''
            ORDER BY departement ASC
        """)
        departements = [row["departement"] for row in cur.fetchall()]

        # 2. Employés filtrés par département et/ou recherche (nom ou matricule)
        sql_emp = """
            SELECT id, matricule, nom, departement
            FROM employes
            WHERE 1=1
        """
        params_emp = []

        if departement and departement.strip():
            sql_emp += " AND departement = %s"
            params_emp.append(departement.strip())

        if search and search.strip():
            terme = f"%{search.strip()}%"
            sql_emp += " AND (nom ILIKE %s OR CAST(matricule AS TEXT) ILIKE %s)"
            params_emp.extend([terme, terme])

        sql_emp += " ORDER BY matricule ASC, nom ASC"
        cur.execute(sql_emp, tuple(params_emp))
        employes = cur.fetchall()

        emp_ids = [e["id"] for e in employes]

        # 3. Récupération des pointages sur la période pour ces employés
        # Structure : pointages_map[employe_id]["YYYY-MM-DD"] = ["07:01", "17:15", ...]
        pointages_map: dict[int, dict[str, list[str]]] = {
            eid: {} for eid in emp_ids
        }

        if emp_ids:
            cur.execute(
                """
                SELECT
                    employe_id,
                    TO_CHAR(date_pointage, 'YYYY-MM-DD') AS jour_str,
                    TO_CHAR(heure_pointage, 'HH24:MI') AS heure_str
                FROM pointages
                WHERE employe_id = ANY(%s)
                  AND date_pointage BETWEEN %s AND %s
                ORDER BY date_pointage ASC, heure_pointage ASC
                """,
                (emp_ids, d_start, d_end),
            )
            for row in cur.fetchall():
                eid = row["employe_id"]
                j_str = row["jour_str"]
                h_str = row["heure_str"]
                pointages_map.setdefault(eid, {}).setdefault(j_str, []).append(h_str)

    # 4. Construction de la grille complète prête pour le template
    grille_employes = []
    for emp in employes:
        eid = emp["id"]
        emp_pts = pointages_map.get(eid, {})
        jours_cellules = []

        for d_item in liste_dates:
            d_str = d_item.strftime("%Y-%m-%d")
            heures_jour = emp_pts.get(d_str, [])
            cell = evaluer_journee(d_str, heures_jour)
            jours_cellules.append(cell)

        grille_employes.append(
            {
                "id": eid,
                "matricule": emp["matricule"],
                "nom": emp["nom"],
                "departement": emp["departement"] or "-",
                "jours": jours_cellules,
            }
        )

    return templates.TemplateResponse(
        "grille_mensuelle.html",
        {
            "request": request,
            "date_debut": d_start.strftime("%Y-%m-%d"),
            "date_fin": d_end.strftime("%Y-%m-%d"),
            "date_edition": date.today().strftime("%Y-%m-%d"),
            "departements": departements,
            "selected_departement": departement or "",
            "search": search or "",
            "liste_dates": liste_dates,
            "grille_employes": grille_employes,
            "heure_entree_limite": HEURE_ENTREE_LIMITE.strftime("%H:%M"),
            "heure_sortie_limite": HEURE_SORTIE_LIMITE.strftime("%H:%M"),
        },
    )
