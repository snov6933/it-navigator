import csv
from pathlib import Path

from sqlalchemy import Column, Float, Integer, String, Text, create_engine, delete, select
from sqlalchemy.orm import declarative_base, sessionmaker

from catalog import Vacancy, VacancyCatalog, optional_int


DATA_DIR = Path(__file__).resolve().parent / "data"
DATABASE = DATA_DIR / "vacancies.db"
Base = declarative_base()
engine = create_engine(f"sqlite:///{DATABASE.as_posix()}")
Session = sessionmaker(bind=engine)


class VacancyRow(Base):
    __tablename__ = "vacancies"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    profession = Column(String, nullable=False)
    region = Column(String, nullable=False)
    company = Column(String, nullable=False)
    salary_min = Column(Integer)
    salary_max = Column(Integer)
    experience_years = Column(Integer)
    requirements = Column(Text, nullable=False)
    duties = Column(Text, nullable=False)
    education = Column(String, nullable=False)
    schedule = Column(String, nullable=False)
    employment = Column(String, nullable=False)
    modified = Column(String, nullable=False)
    url = Column(String, nullable=False)


class CatalogUpdate(Base):
    __tablename__ = "catalog_update"

    id = Column(Integer, primary_key=True)
    collected = Column(String, nullable=False)
    updated_at = Column(Float, nullable=False)


def vacancy_row(row):
    fields = {column.name: row[column.name] for column in VacancyRow.__table__.columns}
    for name in ("salary_min", "salary_max"):
        fields[name] = optional_int(fields[name])
    experience = str(fields["experience_years"]).strip().removeprefix("от ")
    fields["experience_years"] = optional_int(experience)
    for name, value in fields.items():
        if value is None and name not in ("salary_min", "salary_max", "experience_years"):
            fields[name] = ""
    if not fields["id"] or not fields["title"] or not fields["profession"]:
        raise ValueError("У вакансии отсутствует номер, название или направление")
    return VacancyRow(**fields)


def save_catalog(rows, collected, updated_at):
    records = {}
    for row in rows:
        record = vacancy_row(row)
        records[record.id] = record
    if not records:
        raise ValueError("Получена пустая подборка вакансий")

    with Session.begin() as session:
        session.execute(delete(VacancyRow))
        session.add_all(records.values())
        state = session.get(CatalogUpdate, 1)
        if state is None:
            state = CatalogUpdate(id=1)
            session.add(state)
        state.collected = collected
        state.updated_at = updated_at
    return len(records)


def initialize_database():
    Base.metadata.create_all(engine)
    with Session() as session:
        if session.get(CatalogUpdate, 1) is not None:
            return

    previous = DATA_DIR / "site_vacancies.csv"
    if previous.is_file():
        path = previous
        updated_at = previous.stat().st_mtime
    else:
        path = DATA_DIR / "vacancies_full.csv"
        updated_at = 0
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise ValueError("Исходная таблица вакансий пуста")
    collected = rows[0].get("collected", "04.11.2026")
    save_catalog(rows, collected, updated_at)


def read_catalog():
    with Session() as session:
        state = session.get(CatalogUpdate, 1)
        records = session.scalars(select(VacancyRow)).all()
        vacancies = []
        for record in records:
            row = {
                column.name: getattr(record, column.name)
                for column in VacancyRow.__table__.columns
            }
            vacancies.append(Vacancy(row))
        return VacancyCatalog(vacancies, state.collected)
