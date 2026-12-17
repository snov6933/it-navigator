from datetime import date
from time import time

import requests
from sqlalchemy.exc import SQLAlchemyError

from collect_data import API_URL, PAGE_SIZE, PROFESSIONS, VacancyCollector
from database import initialize_database, save_catalog


class VacancyClient:
    def fetch_all(self, query):
        page = 0
        while True:
            params = {"text": query, "offset": page, "limit": PAGE_SIZE}
            response = requests.get(API_URL, params=params, timeout=60)
            response.raise_for_status()
            data = response.json()
            if str(data["status"]) != "200":
                raise ValueError(f"Ошибка при поиске по запросу «{query}»")

            total = int(data["meta"]["total"])
            if total == 0:
                return
            rows = data["results"]["vacancies"]
            expected = min(PAGE_SIZE, total - page * PAGE_SIZE)
            if len(rows) < expected:
                raise ValueError("Портал вернул неполную подборку")
            for row in rows:
                yield row["vacancy"]
            page += 1
            if page * PAGE_SIZE >= total:
                return


def update():
    collector = VacancyCollector(VacancyClient(), PROFESSIONS)
    collector.collect()
    rows = [vacancy.data for vacancy in collector.vacancies.values()]
    count = save_catalog(rows, date.today().strftime("%d.%m.%Y"), time())
    print(f"Сохранено вакансий в SQLite — {count}", flush=True)


if __name__ == "__main__":
    try:
        initialize_database()
        update()
    except (requests.RequestException, SQLAlchemyError, OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Обновление прервано. Возникла ошибка — {error}")
