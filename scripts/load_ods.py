import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

DATA_DIR = Path(os.getenv("SAMPLE_DATA_DIR", "/app/sample_data"))
REQUIRED_FIELDS = {"userId", "id", "title", "body"}


def load_batch(batch_id):
    blob = (DATA_DIR / f"{batch_id}.json").read_bytes()
    document = json.loads(blob)
    if document.get("batch_id") != batch_id or not isinstance(document.get("posts"), list):
        raise ValueError("Некорректный пакет")
    snapshot_at = datetime.fromisoformat(document["snapshot_at"].replace("Z", "+00:00"))
    posts = document["posts"]
    if not posts:
        raise ValueError("Пустой пакет")
    post_ids = set()
    rows = []
    for post in posts:
        if set(post) != REQUIRED_FIELDS:
            raise ValueError("Неверная схема записи")
        if type(post["id"]) is not int or type(post["userId"]) is not int:
            raise ValueError("Идентификаторы должны быть целыми")
        if post["id"] <= 0 or post["userId"] <= 0 or not post["title"].strip() or not post["body"].strip():
            raise ValueError("Пустые поля или неположительные идентификаторы")
        if post["id"] in post_ids:
            raise ValueError(f"Повтор post_id={post['id']}")
        post_ids.add(post["id"])
        business_hash = hashlib.md5(
            json.dumps([post["userId"], post["title"].strip(), post["body"]], ensure_ascii=False).encode()
        ).hexdigest()
        rows.append((batch_id, post["id"], post["userId"], post["title"], post["body"], business_hash))

    source_sha256 = hashlib.sha256(blob).hexdigest()
    conn = psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT source_sha256 FROM stg.batches WHERE batch_id = %s", (batch_id,))
                existing = cur.fetchone()
                if existing and existing[0] != source_sha256:
                    raise ValueError("Содержимое принятого batch_id изменилось")
                if not existing:
                    cur.execute("SELECT max(snapshot_at) FROM stg.batches")
                    latest = cur.fetchone()[0]
                    if latest and snapshot_at <= latest:
                        raise ValueError("Новый пакет должен быть новее предыдущего")
                    cur.execute(
                        "INSERT INTO stg.batches (batch_id, snapshot_at, source_sha256, row_count) VALUES (%s, %s, %s, %s)",
                        (batch_id, snapshot_at, source_sha256, len(posts)),
                    )
                inserted = execute_values(
                    cur,
                    """
                    INSERT INTO stg.post_snapshots
                        (batch_id, post_id, user_id, title, body, business_hash)
                    VALUES %s
                    ON CONFLICT (batch_id, post_id) DO NOTHING
                    RETURNING post_id
                    """,
                    rows,
                    fetch=True,
                )
        print(f"batch_id={batch_id}, input={len(rows)}, inserted={len(inserted)}, sha256={source_sha256}")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch_id", choices=["batch_001", "batch_002"])
    args = parser.parse_args()
    load_batch(args.batch_id)
