"""Сбор IT-вакансий из открытых данных портала «Работа России» (trudvsem.ru).

Запуск: python collect_data.py
Результат: data/vacancies_full.csv (все столбцы) и data/vacancies.csv (главные столбцы)
"""

import csv
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

API_URL = "https://opendata.trudvsem.ru/api/v1/vacancies"
PAGE_SIZE = 100
PAUSE_SECONDS = 0.3
DATA_DIR = Path(__file__).parent / "data"
FULL_FILE = DATA_DIR / "vacancies_full.csv"
# Короткая таблица без длинных текстов: такой размер GitHub показывает прямо на странице
SHORT_FILE = DATA_DIR / "vacancies.csv"

# Названия, которые похожи на IT, но к IT не относятся (станки, чертежи и т.п.)
NOT_IT = re.compile(
    r"чпу|станк|наладчик|конструктор|чертеж|чертёж|технолог|пуско|плк|асу ?тп"
    r"|разработчик (проект|докум|нормат|смет)|сварщик|слесарь|электромонт",
    re.IGNORECASE,
)


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)")


def hide_contacts(text):
    """Убирает почты и телефоны, которые работодатели пишут прямо в тексте вакансии."""
    return PHONE.sub("[телефон скрыт]", EMAIL.sub("[почта скрыта]", text))


class Profession:
    """IT-направление: по каким словам искать и как узнать его в названии вакансии."""

    def __init__(self, name, queries, title_pattern):
        self.name = name
        self.queries = queries
        self.title_pattern = re.compile(title_pattern, re.IGNORECASE)

    def matches(self, title):
        return bool(self.title_pattern.search(title)) and not NOT_IT.search(title)


# Порядок важен: вакансия относится к первому подходящему направлению
PROFESSIONS = [
    Profession("Программист 1С", ["программист 1С", "разработчик 1С"], r"1\s*[сc]\b"),
    Profession("DevOps-инженер", ["devops"], r"devops|девопс"),
    Profession("Data Scientist", ["data scientist", "машинное обучение"],
               r"data scien|машинн\w+ обучени|machine learning|\bml\b"),
    Profession("Аналитик данных", ["аналитик данных", "data analyst", "BI аналитик"],
               r"аналитик данных|data analyst|\bbi\b.*аналитик|аналитик.*\bbi\b"),
    Profession("Системный аналитик", ["системный аналитик", "бизнес-аналитик"],
               r"системн\w+ аналитик|бизнес[- ]аналитик"),
    Profession("Тестировщик", ["тестировщик", "QA инженер", "инженер по тестированию"],
               r"тестировщик|\bqa\b|инженер\w* по тестированию|тестированию по"),
    Profession("Специалист по ИБ", ["информационной безопасности"],
               r"информационн\w+ безопасност|кибербезопасност"),
    Profession("Системный администратор", ["системный администратор", "сисадмин"],
               r"системн\w+ администратор|сисадмин|администратор (сети|сетей|баз данных)"),
    Profession("Техподдержка", ["техническая поддержка", "специалист технической поддержки"],
               r"техническ\w+ поддержк|техподдержк|help ?desk"),
    Profession("Веб-дизайнер", ["веб-дизайнер", "UX UI дизайнер"],
               r"веб[- ]дизайнер|web[- ]дизайнер|\bui\b|\bux\b"),
    Profession("Разработчик", ["программист", "разработчик", "frontend", "backend", "python"],
               r"программист|разработчик|frontend|backend|fullstack|developer"),
]


class Vacancy:
    """Одна вакансия. Контакты работодателя намеренно не сохраняются."""

    FIELDS = [
        "id", "profession", "title", "region", "company", "salary_text",
        "salary_min", "salary_max", "experience_years", "education", "employment",
        "schedule", "category", "requirements", "duties", "created", "modified", "url",
    ]
    SHORT_FIELDS = ["profession", "title", "region", "salary_min", "salary_max", "experience_years"]

    def __init__(self, raw, profession):
        requirement = raw.get("requirement") or {}
        self.data = {
            "id": raw.get("id"),
            "profession": profession.name,
            "title": self._clean(raw.get("job-name")),
            "region": (raw.get("region") or {}).get("name", ""),
            "company": self._clean((raw.get("company") or {}).get("name")),
            "salary_text": self._clean(raw.get("salary")),
            "salary_min": raw.get("salary_min") or "",
            "salary_max": raw.get("salary_max") or "",
            "experience_years": requirement.get("experience", ""),
            "education": self._clean(requirement.get("education")),
            "employment": self._clean(raw.get("employment")),
            "schedule": self._clean(raw.get("schedule")),
            "category": (raw.get("category") or {}).get("specialisation", ""),
            "requirements": self._clean(raw.get("requirements")),
            "duties": self._clean(raw.get("duty")),
            "created": raw.get("creation-date", ""),
            "modified": raw.get("date_modify", ""),
            "url": raw.get("vac_url", ""),
        }

    @staticmethod
    def _clean(text):
        """Убирает HTML-теги и лишние пробелы."""
        if not text:
            return ""
        text = re.sub(r"<[^>]+>", " ", html.unescape(str(text)))
        return re.sub(r"\s+", " ", hide_contacts(text)).strip()


class VacancyClient:
    """Скачивает вакансии из API постранично."""

    def fetch_page(self, query, page):
        params = urllib.parse.urlencode({"text": query, "offset": page, "limit": PAGE_SIZE})
        with urllib.request.urlopen(f"{API_URL}?{params}", timeout=60) as response:
            return json.load(response)

    def fetch_all(self, query):
        page = 0
        while True:
            payload = self.fetch_page(query, page)
            items = (payload.get("results") or {}).get("vacancies") or []
            if not items:
                return
            for item in items:
                yield item["vacancy"]
            page += 1
            time.sleep(PAUSE_SECONDS)


class VacancyCollector:
    """Собирает вакансии по всем направлениям, убирает дубли и пишет CSV."""

    def __init__(self, client, professions):
        self.client = client
        self.professions = professions
        self.vacancies = {}

    def classify(self, title):
        for profession in self.professions:
            if profession.matches(title):
                return profession
        return None

    def collect(self):
        for profession in self.professions:
            for query in profession.queries:
                found = 0
                for raw in self.client.fetch_all(query):
                    found += 1
                    matched = self.classify(raw.get("job-name") or "")
                    if matched and raw["id"] not in self.vacancies:
                        self.vacancies[raw["id"]] = Vacancy(raw, matched)
                print(f"{query}: получено {found}, всего подходящих {len(self.vacancies)}", flush=True)

    def save(self, path, fields):
        path.parent.mkdir(parents=True, exist_ok=True)
        # utf-8-sig, чтобы русские буквы правильно открывались в Excel
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for vacancy in self.vacancies.values():
                writer.writerow(vacancy.data)


if __name__ == "__main__":
    collector = VacancyCollector(VacancyClient(), PROFESSIONS)
    collector.collect()
    collector.save(FULL_FILE, Vacancy.FIELDS)
    collector.save(SHORT_FILE, Vacancy.SHORT_FIELDS)
    print(f"Сохранено {len(collector.vacancies)} вакансий в {DATA_DIR}")
