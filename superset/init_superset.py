import os
import subprocess

import psycopg2
from psycopg2 import sql

conn = psycopg2.connect(
    host="postgres",
    dbname="postgres",
    user=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
)
conn.autocommit = True
with conn.cursor() as cur:
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", ("superset",))
    if cur.fetchone() is None:
        cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier("superset")))
conn.close()

subprocess.run(["superset", "db", "upgrade"], check=True)
subprocess.run(["superset", "init"], check=True)

from superset import security_manager
from superset.app import create_app

app = create_app()
with app.app_context():
    username = os.environ["SUPERSET_ADMIN_USERNAME"]
    if security_manager.find_user(username=username):
        print(f"Пользователь {username} уже существует")
    else:
        user = security_manager.add_user(
            username=username,
            first_name="Local",
            last_name="Admin",
            email=os.environ["SUPERSET_ADMIN_EMAIL"],
            role=security_manager.find_role("Admin"),
            password=os.environ["SUPERSET_ADMIN_PASSWORD"],
        )
        if not user:
            raise RuntimeError("Не удалось создать администратора")
        print(f"Создан пользователь: {username}")
print("Superset готов")
