import os

import psycopg
from fastapi import FastAPI

app = FastAPI()


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ["DATABASE_URL"])


with connect() as setup:
    setup.execute("CREATE TABLE IF NOT EXISTS visits (id serial PRIMARY KEY)")


@app.get("/")
def visit() -> dict[str, str | int]:
    """Každé otevření přidá řádek, je tak vidět, jestli data přežijí restart."""
    with connect() as connection:
        connection.execute("INSERT INTO visits DEFAULT VALUES")
        row = connection.execute("SELECT count(*) FROM visits").fetchone()
    return {"message": "Ahoj z Pythonu", "visits": row[0]}
