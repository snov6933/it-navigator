from urllib.parse import urlsplit

import numpy as np


EXPERIENCE_OPTIONS = {
    "start": "До года включительно",
    "zero": "Без опыта",
    "all": "Любой опыт",
}
MIN_SALARY_SAMPLE = 30

SKILL_WORDS = {
    "SQL": ("sql",),
    "Python": ("python",),
    "Java": ("java",),
    "JavaScript": ("javascript", "js"),
    "C++": ("c++", "с++"),
    "C#": ("c#", "с#"),
    "Git": ("git",),
    "Linux": ("linux",),
    "Windows": ("windows",),
    "Сети, TCP/IP": (
        "tcp ip", "локальные сети", "локальных сетей", "локальной сети",
        "компьютерные сети", "компьютерных сетей",
    ),
    "Active Directory": ("active directory",),
    "1С": ("1с", "1c", "1 с", "1 c"),
    "PostgreSQL": ("postgres", "postgresql"),
    "Docker": ("docker",),
    "Excel": ("excel",),
    "Microsoft Office": ("microsoft office", "ms office"),
}


def find_skills(requirements):
    text = requirements.lower()
    for symbol in ',.;:!?()[]{}<>/\\-—–"«»„“”\'’…':
        text = text.replace(symbol, " ")
    text = " " + " ".join(text.split()) + " "
    return [
        name for name, variants in SKILL_WORDS.items()
        if any(f" {variant} " in text for variant in variants)
    ]


def number_label(value):
    return f"{value:,.0f}".replace(",", " ")


def share(part, total):
    return round(part * 100 / total, 1) if total else 0


def percent_label(value):
    return f"{value:.1f}".replace(".", ",") + " %"


def optional_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class Vacancy:
    def __init__(self, row):
        self.id = row["id"]
        self.title = row["title"]
        self.profession = row["profession"]
        self.region = row["region"] or ""
        self.company = row["company"]
        self.modified = row["modified"] or ""
        self.requirements = row["requirements"].strip()
        self.duties = row["duties"].strip()
        self.education = row["education"].strip()
        self.schedule = row["schedule"].strip()
        self.employment = row["employment"].strip()
        experience = str(row["experience_years"]).strip().removeprefix("от ")
        self.experience = optional_int(experience)
        self.salary_min = optional_int(row["salary_min"])
        self.salary_max = optional_int(row["salary_max"])
        self.url = self.source_url(row["url"] or "")
        self.skills = find_skills(self.requirements)

    @staticmethod
    def source_url(url):
        try:
            parts = urlsplit(url)
        except ValueError:
            return ""
        if parts.scheme in ("http", "https") and parts.hostname in (
            "trudvsem.ru", "www.trudvsem.ru"
        ):
            return url
        return ""

    def matches_experience(self, level):
        if level == "zero":
            return self.experience == 0
        if level == "start":
            return self.experience in (0, 1)
        return True

    def experience_label(self):
        if self.experience == 0:
            return "Без опыта"
        if self.experience == 1:
            return "1 год опыта"
        if self.experience is not None:
            return f"Опыт от {self.experience} лет"
        return "Опыт не указан"

    def salary_label(self):
        low, high = self.salary_min, self.salary_max
        if low and high and high > low:
            return f"{number_label(low)}–{number_label(high)} ₽"
        if low:
            return f"от {number_label(low)} ₽"
        if high:
            return f"до {number_label(high)} ₽"
        return "Зарплата не указана"


class VacancyCatalog:
    def __init__(self, vacancies, collected):
        self.collected = collected
        self._by_id = {item.id: item for item in vacancies}
        self.vacancies = sorted(
            self._by_id.values(), key=lambda item: item.modified, reverse=True
        )
        self.regions = sorted({
            item.region for item in self.vacancies if item.region
        })
        self.professions = sorted({item.profession for item in self.vacancies})

    def find(self, vacancy_id):
        return self._by_id.get(vacancy_id)

    def search(self, profession="", region="", experience="all"):
        return [
            item for item in self.vacancies
            if (not profession or item.profession == profession)
            and (not region or item.region == region)
            and item.matches_experience(experience)
        ]


def salary_summary(vacancies):
    salaries = [
        item.salary_min for item in vacancies
        if item.salary_min is not None and item.salary_min > 0
    ]
    result = {"count": len(salaries), "median": None, "p25": None, "p75": None}
    if len(salaries) >= MIN_SALARY_SAMPLE:
        p25, median, p75 = np.percentile(salaries, [25, 50, 75])
        result.update(p25=round(p25), median=round(median), p75=round(p75))
    return result


def skill_summary(vacancies):
    counts = {}
    with_text = 0
    for item in vacancies:
        if not item.requirements:
            continue
        with_text += 1
        for skill in item.skills:
            counts[skill] = counts.get(skill, 0) + 1
    top = sorted(counts, key=lambda skill: (-counts[skill], skill.casefold()))[:6]
    rows = [
        {
            "name": skill,
            "count": counts[skill],
            "percent": share(counts[skill], with_text),
        }
        for skill in top
    ]
    return rows, with_text
