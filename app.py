import logging
import os
import time
from services.pdf_service import create_pdf
from pathlib import Path
import json
from fastapi.responses import FileResponse
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from services.llm_service import describe_ai_error, generate_procurement_report
from services.supplier_service import get_all_suppliers
from agents.ranking import rank_suppliers
from Agent1.main import run_agent1
from Agent2.main import run_agent2
from pathlib import Path
import json


logger = logging.getLogger(__name__)

app = FastAPI(
    title="Agent 3 Procurement Recommender",
    version="1.0"
)


frontend_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ImpactReport(BaseModel):
    risk_score: float
    reserve_days: float
    price_increase: float
    required_volume: int
    affected_route: str
    affected_refineries: list[str]


def build_ai_report(impact, ranked):
    """
    Create the AI report and its PDF.

    If Gemini cannot be used (no key, quota used up, service down) the rest of
    the result is still returned: the report and PDF are None and a warning
    explains why.
    """

    try:
        ai_report = generate_procurement_report(
            impact,
            ranked[:3]
        )
    except Exception as error:
        logger.exception("The AI report could not be created.")

        return None, None, [
            f"AI report unavailable: {describe_ai_error(error)}"
        ]

    return ai_report, create_pdf(ai_report), []


@app.get("/")
def home():
    return {
        "message": "Agent 3 Running Successfully"
    }


@app.post("/api/generate")
def generate(report: ImpactReport):

    suppliers = get_all_suppliers()

    impact = report.model_dump()

    ranked = rank_suppliers(
        suppliers,
        impact
    )

    ai_report, pdf_file, warnings = build_ai_report(impact, ranked)

    return {
    "risk_score": report.risk_score,
    "top_suppliers": ranked[:3],
    "ai_report": ai_report,
    "pdf_file": pdf_file,
    "warnings": warnings
}

# =========================================================
# GENERATE FROM AGENT 2
# =========================================================

@app.post("/api/generate-from-agent2")
def generate_from_agent2():

    # Path to Agent 2 output
    base_dir = Path(__file__).resolve().parent

    agent2_output = (
        base_dir
        / "Agent2"
        / "scenario_model_output.json"
    )

    # Check that Agent 2 has produced its output
    if not agent2_output.exists():
        raise HTTPException(
            status_code=404,
            detail="Agent 2 output not found. Run /api/run-pipeline first."
        )

    # Read Agent 2 output
    import json

    with open(
        agent2_output,
        "r",
        encoding="utf-8"
    ) as file:

        agent2_data = json.load(file)

    # Extract scenario
    scenario = agent2_data["scenario"]

    # Convert Agent 2 output into Agent 3 ImpactReport
    report = ImpactReport(
        risk_score=scenario["risk_score"],
        reserve_days=scenario["reserve_days"],
        price_increase=scenario["price_increase_percent"],
        required_volume=scenario["required_volume"],
        affected_route=scenario["affected_route"],
        affected_refineries=scenario["affected_refineries"]
    )

    # Get suppliers
    suppliers = get_all_suppliers()

    # Convert report into dictionary
    impact = report.model_dump()

    # Rank suppliers
    ranked = rank_suppliers(
        suppliers,
        impact
    )

    # Generate the AI procurement recommendation and its PDF
    ai_report, pdf_file, warnings = build_ai_report(impact, ranked)

    return {
        "source": "Agent 2",
        "risk_score": report.risk_score,
        "reserve_days": report.reserve_days,
        "price_increase": report.price_increase,
        "required_volume": report.required_volume,
        "affected_route": report.affected_route,
        "affected_refineries": report.affected_refineries,
        "top_suppliers": ranked[:3],
        "ai_report": ai_report,
        "pdf_file": pdf_file,
        "warnings": warnings
    }

@app.post("/api/run-pipeline")
def run_pipeline():

    started = time.monotonic()

    def log_step(message):
        # flush=True makes the line appear in Render's Logs straight away,
        # so you can see which step a slow request is stuck on.
        print(
            f"[pipeline +{time.monotonic() - started:.0f}s] {message}",
            flush=True
        )

    # -----------------------------
    # AGENT 1
    # -----------------------------
    log_step("Agent 1: fetching news and analysing events")
    agent1_data = run_agent1()

    # -----------------------------
    # AGENT 2
    # -----------------------------
    log_step("Agent 2: modelling the scenario")
    agent2_output = run_agent2()

    scenario = agent2_output["scenario"]

    # -----------------------------
    # CREATE IMPACT REPORT
    # -----------------------------
    report = ImpactReport(
        risk_score=scenario["risk_score"],
        reserve_days=scenario["reserve_days"],
        price_increase=scenario["price_increase_percent"],
        required_volume=scenario["required_volume"],
        affected_route=scenario["affected_route"],
        affected_refineries=scenario["affected_refineries"]
    )

    # -----------------------------
    # AGENT 3 - SUPPLIER RANKING
    # -----------------------------
    suppliers = get_all_suppliers()

    impact = report.model_dump()

    # Current situation from the news: the risk of every corridor Agent 1
    # found, so the ranking can avoid suppliers that depend on risky ones.
    impact["corridor_risks"] = {
        name: data["risk_score"]
        for name, data in agent1_data["corridors"].items()
    }

    ranked = rank_suppliers(
        suppliers,
        impact
    )

    # -----------------------------
    # GEMINI AI REPORT + PDF
    # -----------------------------
    log_step("Agent 3: ranking is done, asking Gemini for the report")
    ai_report, pdf_file, report_warnings = build_ai_report(
        impact,
        ranked
    )

    warnings = agent1_data.get("warnings", []) + report_warnings

    # -----------------------------
    # FINAL RESPONSE
    # -----------------------------
    log_step("Finished")

    return {
        "status": "partial" if warnings else "success",
        "warnings": warnings,
        "agent1": agent1_data,
        "agent2": agent2_output,
        "impact_report": impact,
        "top_suppliers": ranked[:3],
        "ai_report": ai_report,
        "pdf_file": pdf_file
    }

@app.get("/test")
def test():

    suppliers = get_all_suppliers()

    impact = {
        "affected_route": "Hormuz Strait",
        "required_volume": 1500000
    }

    ranked = rank_suppliers(
        suppliers,
        impact
    )

    return ranked[:3]

@app.get("/download/{filename}")
def download_pdf(filename: str):

    reports_dir = Path(__file__).resolve().parent / "reports"
    if Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Report not found.")

    path = reports_dir / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Report not found.")

    return FileResponse(
        path=path,
        filename=filename,
        media_type="application/pdf"
    )