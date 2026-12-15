import os
import sys
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOB_SCRAPER_DIR = os.path.join(PROJECT_ROOT, "job_scraper")
if JOB_SCRAPER_DIR not in sys.path:
    sys.path.insert(0, JOB_SCRAPER_DIR)

from config import CVData, SearchContext, load_context, parse_context_dict  # noqa: E402
from deduplication import deduplicate  # noqa: E402
from scoring import _detect_stack, calculate_score, score_offers  # noqa: E402
from scrapers.apec import ApecScraper  # noqa: E402
from scrapers.base import JobOffer  # noqa: E402
from scrapers.labonnealternance import LaBonneAlternanceScraper  # noqa: E402
from scrapers.lesjeudis import LesJeudisScraper  # noqa: E402
from utils import canonicalize_url  # noqa: E402


def test_parse_context_dict_reads_bac3_companies_and_alternance():
    # Contexte synthétique (ne dépend plus du context.json personnel, gitignoré)
    raw = {
        "recherche": {
            "niveau": "alternant",
            "postes_cibles": ["Assistant Chef de Projet IT"],
            "type_contrat": ["Alternance"],
        },
        "entreprises_bac3_friendly_prioritaires": ["Sopra Steria"]
        + [f"Entreprise prioritaire {i}" for i in range(14)],
        "entreprises_cibles_secondaires": [f"Entreprise secondaire {i}" for i in range(20)],
        "notifications": {"ignorer_offres_sans_mention_alternance": True},
    }
    ctx = parse_context_dict(raw)
    assert ctx.niveau == "alternant"
    assert "Alternance" in ctx.type_contrat
    assert len(ctx.entreprises_cibles) >= 15
    assert "Sopra Steria" in ctx.entreprises_cibles
    assert len(ctx.entreprises_secondaires) >= 20
    assert ctx.ignorer_offres_sans_mention_alternance is True


def test_word_boundary_prevents_false_positive_on_short_tokens():
    matched = _detect_stack(
        "Digitalisation des processus et sécurité bancaire",
        ["IT", "R", "C", "Digital"],
    )
    assert "IT" not in matched
    assert "R" not in matched
    assert "C" not in matched


def test_alternance_scoring_filters_senior_and_stage_offers():
    ctx = parse_context_dict({
        "recherche": {
            "postes_cibles": ["Assistant Chef de Projet IT"],
            "niveau": "alternant",
            "localisation": "France",
            "type_contrat": ["Alternance"],
        },
        "mots_cles_positifs": ["Chef de Projet", "Agile", "Jira", "SQL"],
        "entreprises_bac3_friendly_prioritaires": ["Sopra Steria"],
        "scoring": {
            "score_minimum_affichage": 40,
            "bonus": {"entreprise_bac3_friendly": 20},
            "malus": {"pas_alternance": -100, "poste_senior": -20},
        },
        "notifications": {"ignorer_offres_sans_mention_alternance": True},
    })
    cv = CVData(stack_technique=["python"])

    good = JobOffer(
        titre="Alternance - Assistant Chef de Projet IT (H/F)",
        entreprise="Sopra Steria",
        localisation="Paris",
        description="Agile, Jira, SQL, Python, Bac+3 accepté",
        type_contrat="Alternance",
    )
    senior = JobOffer(
        titre="Consultant Senior Manager Transformation Digitale ERP",
        entreprise="Big4",
        localisation="Paris",
        description="10 ans d'expérience minimum, SQL, Jira",
        type_contrat="",
    )
    stage = JobOffer(
        titre="Stage - Assistant Chef de Projet IT",
        entreprise="Sopra Steria",
        localisation="Paris",
        description="Stage de 6 mois Jira Agile",
        type_contrat="Stage",
    )

    kept = score_offers([good, senior, stage], cv, ctx)
    assert [o.titre for o in kept] == [good.titre]
    assert good.score >= 85
    assert "python" in [s.lower() for s in good.stack_detectee]
    assert senior.score < 40
    assert stage.score < 40


def test_deduplication_strips_linkedin_tracking_and_keeps_distinct_cities():
    o1 = JobOffer(
        titre="Alternant Chef de Projet IT (H/F)",
        entreprise="Alten",
        localisation="Paris",
        url="https://fr.linkedin.com/jobs/view/123?refId=aaa&trackingId=bbb",
        score=70,
    )
    o2 = JobOffer(
        titre="Alternant Chef de Projet IT (F/H)",
        entreprise="Alten",
        localisation="Paris",
        url="https://fr.linkedin.com/jobs/view/123?refId=ccc&position=2",
        description="Description complète",
        score=80,
    )
    o3 = JobOffer(
        titre="Alternant Chef de Projet IT (H/F)",
        entreprise="Alten",
        localisation="Lyon",
        url="https://fr.linkedin.com/jobs/view/999",
        score=75,
    )

    res = deduplicate([o1, o2, o3])
    assert len(res) == 2
    urls = {r.url for r in res}
    assert "https://fr.linkedin.com/jobs/view/123" in urls
    assert "https://fr.linkedin.com/jobs/view/999" in urls
    paris = next(r for r in res if r.localisation == "Paris")
    assert paris.score == 80


def test_canonicalize_url():
    clean = canonicalize_url(
        "https://fr.linkedin.com/jobs/view/abc?refId=xyz&trackingId=123&keep=1"
    )
    assert clean == "https://fr.linkedin.com/jobs/view/abc?keep=1"


def test_apec_and_lesjeudis_parse_and_url_fixes():
    apec = ApecScraper("Chef de projet", "Paris", contract_filter="Alternance")
    offers = apec.parse([{"titre": "Alternant PMO", "entreprise": "Capgemini", "contrat": "Alternance"}])
    assert len(offers) == 1
    assert offers[0].type_contrat == "Alternance"

    lesjeudis = LesJeudisScraper("Data Analyst", "Paris", contract_filter="Alternance")
    parsed = lesjeudis.parse([{"titre": "Data Analyst Alternance", "url": "https://www.lesjeudis.com/offres/1"}])
    assert parsed[0].url == "https://www.lesjeudis.com/offres/1"


def test_labonnealternance_api_parsing():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "matchas": {
            "results": [
                {
                    "id": "job-1",
                    "title": "Alternant Business Analyst IT",
                    "company": {"name": "Devoteam"},
                    "place": {"city": "Paris"},
                    "contact": {"email": "rh@devoteam.example"},
                    "job": {"description": "SQL Jira Agile", "contractType": "Apprentissage"},
                }
            ]
        }
    }
    scraper = LaBonneAlternanceScraper("Business Analyst", "Paris")
    with patch("scrapers.labonnealternance.requests.get", return_value=mock_resp):
        raw = scraper._search_api()
    assert len(raw) == 1
    offers = scraper.parse(raw)
    assert offers[0].recruiter_email == "rh@devoteam.example"
    assert offers[0].entreprise == "Devoteam"
    assert "Apprentissage" in offers[0].type_contrat


def test_web_search_parses_duckduckgo_html_and_unwraps_redirect():
    from scrapers.web_search import parse_duckduckgo_html

    html = """
    <html><body>
      <div class="result">
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fcarres.example.com%2Fjobs%2F42&amp;rut=abc">Chef de projet alternance | Capgemini</a>
        <a class="result__snippet">Poste en alternance, Python et Agile requis.</a>
      </div>
      <div class="result">
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fduckduckgo.com%2Finternal&amp;rut=xyz">Bruit interne</a>
        <a class="result__snippet">ignoré</a>
      </div>
    </body></html>
    """
    results = parse_duckduckgo_html(html)
    assert len(results) == 1
    assert results[0]["url"] == "https://carres.example.com/jobs/42"
    assert results[0]["titre"] == "Chef de projet alternance"
    assert results[0]["entreprise"] == "Capgemini"
    assert "Python" in results[0]["description"]


def test_web_search_parses_bing_html():
    from scrapers.web_search import parse_bing_html

    html = """
    <html><body><ol>
      <li class="b_algo">
        <h2><a href="https://jobs.example.com/123">Data Analyst Alternance - Sopra Steria</a></h2>
        <p>SQL, Power BI, Excel. Paris hybride.</p>
      </li>
      <li class="b_algo">
        <h2><a href="https://www.bing.com/search?q=test">Bing interne</a></h2>
        <p>ignoré</p>
      </li>
    </ol></body></html>
    """
    results = parse_bing_html(html)
    assert len(results) == 1
    assert results[0]["titre"] == "Data Analyst Alternance"
    assert results[0]["entreprise"] == "Sopra Steria"
    assert results[0]["url"] == "https://jobs.example.com/123"


def test_web_search_query_split_title_and_registry():
    from scrapers.web_search import build_search_query, split_title_company

    q = build_search_query("Chef de projet IT", "Paris", "Alternance")
    assert "Chef de projet IT" in q and "Paris" in q and "Alternance" in q

    titre, company = split_title_company("Poste simple sans séparateur")
    assert titre == "Poste simple sans séparateur"
    assert company == ""

    from scraper_worker import _SCRAPER_REGISTRY

    assert "web_search" in dict(_SCRAPER_REGISTRY)


def test_web_search_parses_duckduckgo_lite_html():
    from scrapers.web_search import parse_duckduckgo_lite_html

    html = """
    <table>
      <tr><td><a class="result-link" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fjobs.example.com%2F77">Alternance PMO | Devoteam</a></td></tr>
      <tr><td class="result-snippet">Agile, Jira, SQL. Paris hybride.</td></tr>
    </table>
    """
    results = parse_duckduckgo_lite_html(html)
    assert len(results) == 1
    assert results[0]["url"] == "https://jobs.example.com/77"
    assert results[0]["entreprise"] == "Devoteam"
    assert "Agile" in results[0]["description"]


def test_web_search_parses_new_bing_markup_without_h2():
    from scrapers.web_search import parse_bing_html

    html = """
    <ol>
      <li class="b_algo">
        <span class="b_caption"><cite>jobs.example.com</cite></span>
        <a href="https://jobs.example.com">jobs.example.com https://jobs.example.com</a>
        <a href="https://jobs.example.com/9">Analyste Data Alternance - Capgemini</a>
        <p>Power BI et Excel.</p>
      </li>
    </ol>
    """
    results = parse_bing_html(html)
    assert len(results) == 1
    assert results[0]["titre"] == "Analyste Data Alternance"
    assert results[0]["entreprise"] == "Capgemini"
    assert results[0]["url"] == "https://jobs.example.com/9"


def test_web_search_parses_brave_json():
    from scrapers.web_search import parse_brave_json

    data = {
        "web": {
            "results": [
                {
                    "title": "Chef de projet IT (H/F) | Sopra Steria",
                    "url": "https://soprasteria.example/jobs/1",
                    "description": "Alternance 24 mois, Scrum.",
                },
                {"title": "", "url": "https://ignored.example", "description": "sans titre"},
            ]
        }
    }
    results = parse_brave_json(data)
    assert len(results) == 1
    assert results[0]["entreprise"] == "Sopra Steria"
    assert "Scrum" in results[0]["description"]


def test_web_search_relevance_filter_drops_noise():
    from scrapers.web_search import WebSearchScraper

    scraper = WebSearchScraper("Chef de projet IT alternance", "Paris", contract_filter="Alternance")
    offers = scraper.parse([
        {"titre": "Chef à domicile : 403 chefs vérifiés", "entreprise": "", "url": "https://getchef.example", "description": "Peut-on engager un chef à domicile ?"},
        {"titre": "Dictionnaire : chef", "entreprise": "", "url": "https://larousse.example", "description": "Définitions du mot chef."},
        {"titre": "Chef de projet IT", "entreprise": "Capgemini", "url": "https://jobs.example/1", "description": "Scrum, Agile."},
        {"titre": "Alternance PMO", "entreprise": "Devoteam", "url": "https://jobs.example/2", "description": "Jira."},
    ])
    titres = [o.titre for o in offers]
    assert titres == ["Chef de projet IT", "Alternance PMO"]


def test_page_extract_jsonld_jobposting():
    from scrapers.page_extract import extract_job_posting

    html = """
    <html><head>
      <script type="application/ld+json">
      {"@context":"https://schema.org","@type":"JobPosting","title":"Data Analyst Alternance",
       "hiringOrganization":{"@type":"Organization","name":"Capgemini"},
       "jobLocation":{"@type":"Place","address":{"addressLocality":"Paris","addressCountry":"FR"}},
       "employmentType":"FULL_TIME","description":"<p>SQL et Power BI requis.</p>"}
      </script>
    </head><body><h1>Titre ignoré</h1></body></html>
    """
    out = extract_job_posting(html, "https://jobs.example/1")
    assert out["titre"] == "Data Analyst Alternance"
    assert out["entreprise"] == "Capgemini"
    assert "Paris" in out["localisation"]
    assert "SQL" in out["description"]


def test_page_extract_og_fallback():
    from scrapers.page_extract import extract_job_posting

    html = """
    <html><head>
      <meta property="og:title" content="PMO Alternance - Devoteam">
      <meta property="og:site_name" content="Devoteam Careers">
      <meta name="description" content="Rejoignez l'équipe PMO en alternance à Paris.">
    </head><body><h1>PMO Alternance</h1><p>placeholder</p></body></html>
    """
    out = extract_job_posting(html)
    assert out["titre"] == "PMO Alternance"
    assert out["entreprise"] == "Devoteam Careers"
    assert "alternance" in out["description"]


def test_smartrecruiters_fetch_and_parse():
    from scrapers.open_web import OpenWebScraper

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "totalFound": 2,
        "content": [
            {
                "name": "Chef de projet alternance",
                "refNumber": "REF42",
                "company": {"name": "Thales"},
                "location": {"fullLocation": "Paris, France"},
                "typeOfEmployment": {"label": "Alternance"},
                "releasedDate": "2026-01-15T08:00:00.000Z",
            },
            {
                "name": "Comptable confirmé",
                "refNumber": "REF99",
                "company": {"name": "Thales"},
                "location": {"fullLocation": "Lyon, France"},
                "typeOfEmployment": {"label": "CDI"},
                "releasedDate": "2026-01-10T08:00:00.000Z",
            },
        ],
    }
    scraper = OpenWebScraper("Chef de projet", "Paris")
    with patch("scrapers.open_web.requests.get", return_value=mock_resp):
        offers = scraper._fetch_smartrecruiters_company("Thales", "Thales")
    assert len(offers) == 1
    assert offers[0].titre == "Chef de projet alternance"
    assert offers[0].entreprise == "Thales"
    assert offers[0].url == "https://jobs.smartrecruiters.com/Thales/REF42"
    assert offers[0].type_contrat == "Alternance"
    assert offers[0].source == "SmartRecruiters"


def test_web_search_enrichment_fetches_job_page(monkeypatch):
    from scrapers.web_search import WebSearchScraper

    page_html = """
    <html><head>
      <script type="application/ld+json">
      {"@type":"JobPosting","title":"Chef de projet IT alternance (page réelle)",
       "hiringOrganization":{"name":"Sopra Steria"},
       "jobLocation":{"address":{"addressLocality":"Paris"}},
       "employmentType":"Alternance",
       "description":"Scrum, Jira, SQL — description complète de la page."}
      </script>
    </head><body></body></html>
    """
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = page_html

    scraper = WebSearchScraper("Chef de projet IT", "Paris", contract_filter="Alternance")
    monkeypatch.setattr(
        WebSearchScraper,
        "_fetch_engine",
        lambda self, engine, query: [
            {"titre": "Snippet moteur", "entreprise": "", "url": "https://jobs.example/5",
             "description": "court snippet", "engine": engine}
        ] if engine == "duckduckgo_lite" else [],
    )
    monkeypatch.setattr("scrapers.web_search.requests.get", lambda *a, **k: mock_resp)

    raw = scraper.search()
    assert len(raw) == 1
    assert raw[0]["titre"] == "Chef de projet IT alternance (page réelle)"
    assert raw[0]["entreprise"] == "Sopra Steria"
    assert "description complète" in raw[0]["description"]
