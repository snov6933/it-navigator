from math import ceil
from pathlib import Path
from urllib.parse import urlencode

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from catalog import (
    EXPERIENCE_OPTIONS,
    MIN_SALARY_SAMPLE,
    SKILL_WORDS,
    number_label,
    optional_int,
    percent_label,
    salary_summary,
    share,
    skill_summary,
)
from database import initialize_database, read_catalog


ROOT = Path(__file__).resolve().parent
PAGE_SIZE = 8
initialize_database()
catalog = read_catalog()

app = FastAPI(title="IT-навигатор")
templates = Jinja2Templates(directory=ROOT / "templates")
templates.env.filters["number"] = number_label
templates.env.filters["percent"] = percent_label
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def validated_filters(catalog, profession, region, experience):
    if experience not in EXPERIENCE_OPTIONS:
        experience = "start"
    return {
        "profession": profession if profession in catalog.professions else "",
        "region": region if region in catalog.regions else "",
        "experience": experience,
    }


def checked_skills(skills):
    return sorted({name for name in skills if name in SKILL_WORDS})


@app.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    profession: str = "",
    region: str = "",
    experience: str = "start",
    page: str = "1",
):
    filters = validated_filters(catalog, profession, region, experience)
    profession, region = filters["profession"], filters["region"]
    params = request.query_params
    scope = catalog.search(profession, region)
    results = catalog.search(profession, region, filters["experience"])
    beginners = sum(item.matches_experience("start") for item in scope)
    total_pages = max(1, ceil(len(results) / PAGE_SIZE))
    page_number = min(max(1, optional_int(page) or 1), total_pages)
    first = (page_number - 1) * PAGE_SIZE
    top_skills, with_text = skill_summary(results)
    selected_skills = checked_skills(params.getlist("skill"))
    comparison_active = params.get("compare") == "1"
    checked_in_top = sum(
        entry["name"] in selected_skills for entry in top_skills
    )
    browse_params = dict(filters, skill=selected_skills)
    if comparison_active:
        browse_params["compare"] = "1"

    browse_query = urlencode(browse_params, doseq=True)
    context = dict(
        filters=filters,
        professions=catalog.professions,
        regions=catalog.regions,
        experience_options=EXPERIENCE_OPTIONS,
        sample_total=len(scope),
        beginners=beginners,
        beginner_share=share(beginners, len(scope)),
        salary=salary_summary(results),
        min_sample=MIN_SALARY_SAMPLE,
        result_count=len(results),
        results=results[first:first + PAGE_SIZE],
        first=first + 1,
        last=min(first + PAGE_SIZE, len(results)),
        page=page_number,
        total_pages=total_pages,
        browse_query=browse_query,
        top_skills=top_skills,
        with_text=with_text,
        selected_skills=selected_skills,
        checked_in_top=checked_in_top,
        comparison_active=comparison_active,
    )
    return templates.TemplateResponse(request=request, name="home.html", context=context)


@app.get("/directions", response_class=HTMLResponse)
def directions(request: Request, region: str = ""):
    if region not in catalog.regions:
        region = ""
    stats = []
    for profession in catalog.professions:
        records = catalog.search(profession, region)
        if not records:
            continue
        beginners = [
            item for item in records if item.matches_experience("start")
        ]
        no_experience = sum(item.matches_experience("zero") for item in records)
        stats.append({
            "profession": profession,
            "total": len(records),
            "beginners": len(beginners),
            "no_experience": no_experience,
            "share": share(len(beginners), len(records)),
            "salary": salary_summary(beginners),
        })
    stats.sort(key=lambda row: (-row["beginners"], row["profession"]))
    return templates.TemplateResponse(
        request=request,
        name="directions.html",
        context={
            "stats": stats,
            "region": region,
            "regions": catalog.regions,
            "min_sample": MIN_SALARY_SAMPLE,
        },
    )


@app.get("/vacancy/{vacancy_id}", response_class=HTMLResponse)
def vacancy(request: Request, vacancy_id: str):
    item = catalog.find(vacancy_id)
    if item is None:
        return templates.TemplateResponse(
            request=request, name="not_found.html", context={}, status_code=404
        )
    return templates.TemplateResponse(
        request=request,
        name="vacancy.html",
        context={"item": item, "collected": catalog.collected},
    )


@app.get("/about", response_class=HTMLResponse)
def about(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="about.html",
        context={"min_sample": MIN_SALARY_SAMPLE},
    )


@app.get("/report", response_class=FileResponse)
def report():
    return FileResponse(ROOT / "analysis" / "vacancy_analysis.pdf", media_type="application/pdf")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
