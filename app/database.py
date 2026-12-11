from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from app.config import BASE_DIR, DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER

DATABASE_URL = URL.create(
    "postgresql+psycopg",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=int(DB_PORT),
    database=DB_NAME,
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True, hide_parameters=True)


def create_tables() -> None:
    schema_file = BASE_DIR / "sql" / "schema.sql"
    statements = schema_file.read_text(encoding="utf-8").split(";")
    with engine.begin() as connection:
        for statement in statements:
            if statement.strip():
                connection.execute(text(statement))