"""
Génération du fichier Excel avec openpyxl :
  - Onglet 1 : Top Offres (triées par score)
  - Onglet 2 : Stats (métriques + graphique)
  - Onglet 3 : Log (horodatage, erreurs)
"""

import logging
import os
from collections import Counter
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from scrapers.base import JobOffer

logger = logging.getLogger("job_scraper.excel")

# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------

_HEADER_FILL = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
_HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
_GREEN_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
_YELLOW_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
_RED_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
_LINK_FONT = Font(name="Calibri", color="0563C1", underline="single", size=10)
_DEFAULT_FONT = Font(name="Calibri", size=10)
_THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def _auto_width(ws: Any) -> None:
    """Ajuste la largeur des colonnes au contenu."""
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            try:
                cell_len = len(str(cell.value or ""))
                if cell_len > max_len:
                    max_len = cell_len
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = min(max_len + 4, 50)


def _apply_header(ws: Any, headers: list[str]) -> None:
    """Applique les en-têtes avec le style bleu foncé."""
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _THIN_BORDER


# ---------------------------------------------------------------------------
# Onglet 1 : Top Offres
# ---------------------------------------------------------------------------

_OFFER_HEADERS = [
    "Score (%)", "Titre", "Entreprise", "Localisation", "Salaire",
    "Contrat", "Source", "Date publication", "URL",
    "Stack détectée", "Résumé",
]


def _fill_offers_sheet(ws: Any, offers: list[JobOffer]) -> None:
    """Remplit l'onglet des offres triées par score décroissant."""
    _apply_header(ws, _OFFER_HEADERS)

    sorted_offers = sorted(offers, key=lambda o: o.score, reverse=True)

    for row_idx, offre in enumerate(sorted_offers, start=2):
        values = [
            offre.score,
            offre.titre,
            offre.entreprise,
            offre.localisation,
            offre.salaire,
            offre.type_contrat,
            offre.source,
            offre.date_publication,
            offre.url,
            ", ".join(offre.stack_detectee),
            offre.description[:150] if offre.description else "",
        ]
        for col_idx, val in enumerate(values, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = _DEFAULT_FONT
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=(col_idx >= 10))

        # Couleur conditionnelle sur le score
        score_cell = ws.cell(row=row_idx, column=1)
        if offre.score >= 80:
            score_cell.fill = _GREEN_FILL
        elif offre.score >= 60:
            score_cell.fill = _YELLOW_FILL
        else:
            score_cell.fill = _RED_FILL

        # URL en hyperlien cliquable
        url_cell = ws.cell(row=row_idx, column=9)
        if offre.url:
            url_cell.hyperlink = offre.url
            url_cell.font = _LINK_FONT

    ws.freeze_panes = "A2"
    _auto_width(ws)


# ---------------------------------------------------------------------------
# Onglet 2 : Stats
# ---------------------------------------------------------------------------

def _fill_stats_sheet(ws: Any, offers: list[JobOffer]) -> None:
    """Remplit l'onglet statistiques avec métriques et graphique."""
    # Section 1 : offres par source
    ws.cell(row=1, column=1, value="Source").font = Font(bold=True)
    ws.cell(row=1, column=2, value="Nb offres").font = Font(bold=True)
    ws.cell(row=1, column=3, value="Score moyen").font = Font(bold=True)

    source_counter: Counter[str] = Counter()
    source_scores: dict[str, list[int]] = {}
    for o in offers:
        source_counter[o.source] += 1
        source_scores.setdefault(o.source, []).append(o.score)

    row = 2
    for source, count in source_counter.most_common():
        avg = sum(source_scores[source]) / len(source_scores[source])
        ws.cell(row=row, column=1, value=source)
        ws.cell(row=row, column=2, value=count)
        ws.cell(row=row, column=3, value=round(avg, 1))
        row += 1

    # Graphique barres : nombre d'offres par source
    if source_counter:
        chart = BarChart()
        chart.type = "col"
        chart.title = "Offres par source"
        chart.y_axis.title = "Nombre"
        chart.x_axis.title = "Source"
        data_ref = Reference(ws, min_col=2, min_row=1, max_row=row - 1)
        cats_ref = Reference(ws, min_col=1, min_row=2, max_row=row - 1)
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        chart.shape = 4
        ws.add_chart(chart, "E2")

    # Section 2 : Top 5 entreprises
    start_row = row + 2
    ws.cell(row=start_row, column=1, value="Top 5 entreprises").font = Font(bold=True)
    company_counter: Counter[str] = Counter()
    for o in offers:
        if o.entreprise:
            company_counter[o.entreprise] += 1

    for i, (company, cnt) in enumerate(company_counter.most_common(5)):
        ws.cell(row=start_row + 1 + i, column=1, value=company)
        ws.cell(row=start_row + 1 + i, column=2, value=cnt)

    # Section 3 : Distribution des salaires
    sal_row = start_row + 8
    ws.cell(row=sal_row, column=1, value="Distribution des salaires").font = Font(bold=True)
    salary_offers = [o for o in offers if o.salaire]
    ws.cell(row=sal_row + 1, column=1, value="Offres avec salaire affiché")
    ws.cell(row=sal_row + 1, column=2, value=len(salary_offers))
    ws.cell(row=sal_row + 2, column=1, value="Offres sans salaire")
    ws.cell(row=sal_row + 2, column=2, value=len(offers) - len(salary_offers))

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Onglet 3 : Log
# ---------------------------------------------------------------------------

def _fill_log_sheet(
    ws: Any,
    scraper_stats: dict[str, int],
    errors: list[str],
) -> None:
    """Remplit l'onglet de log avec le timestamp et les résultats."""
    ws.cell(row=1, column=1, value="Clé").font = Font(bold=True)
    ws.cell(row=1, column=2, value="Valeur").font = Font(bold=True)

    ws.cell(row=2, column=1, value="Timestamp")
    ws.cell(row=2, column=2, value=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    row = 4
    ws.cell(row=row, column=1, value="Source").font = Font(bold=True)
    ws.cell(row=row, column=2, value="Offres scrapées").font = Font(bold=True)
    row += 1
    for source, count in scraper_stats.items():
        ws.cell(row=row, column=1, value=source)
        ws.cell(row=row, column=2, value=count)
        row += 1

    row += 1
    ws.cell(row=row, column=1, value="Erreurs").font = Font(bold=True, color="FF0000")
    row += 1
    if errors:
        for err in errors:
            ws.cell(row=row, column=1, value=err)
            row += 1
    else:
        ws.cell(row=row, column=1, value="Aucune erreur.")

    _auto_width(ws)


# ---------------------------------------------------------------------------
# Point d'entrée public
# ---------------------------------------------------------------------------

def export_to_excel(
    offers: list[JobOffer],
    scraper_stats: dict[str, int],
    errors: list[str],
    output_dir: str = ".",
) -> str:
    """
    Génère le fichier Excel complet et retourne son chemin.
    Nom : veille_emploi_YYYY-MM-DD_HH-MM.xlsx
    """
    wb = Workbook()

    # Onglet 1 — Top Offres
    ws_offers = wb.active
    ws_offers.title = "🔥 Top Offres"
    _fill_offers_sheet(ws_offers, offers)

    # Onglet 2 — Stats
    ws_stats = wb.create_sheet("📊 Stats")
    _fill_stats_sheet(ws_stats, offers)

    # Onglet 3 — Log
    ws_log = wb.create_sheet("📝 Log")
    _fill_log_sheet(ws_log, scraper_stats, errors)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    filename = f"veille_emploi_{timestamp}.xlsx"
    filepath = os.path.join(output_dir, filename) if output_dir != "." else filename

    wb.save(filepath)
    logger.info("Fichier Excel généré : %s", filepath)
    return filepath
