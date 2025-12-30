import json
import sqlite3
from pathlib import Path
import yaml

CONFIG = yaml.safe_load(open("config.yaml"))
DB_PATH = CONFIG["storage"]["db_path"]


def create_tables(conn):
    cur = conn.cursor()
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS papers (
        paper_id TEXT PRIMARY KEY,
        title TEXT,
        abstract TEXT,
        published DATE,
        primary_category TEXT
    );

    CREATE TABLE IF NOT EXISTS authors (
        author_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE
    );

    CREATE TABLE IF NOT EXISTS paper_authors (
        paper_id TEXT,
        author_id INTEGER,
        FOREIGN KEY(paper_id) REFERENCES papers(paper_id),
        FOREIGN KEY(author_id) REFERENCES authors(author_id)
    );
    """)
    conn.commit()


def insert_data(clean_file):
    conn = sqlite3.connect(DB_PATH)
    create_tables(conn)
    cur = conn.cursor()

    papers = json.load(open(clean_file))

    for p in papers:
        cur.execute(
            """
        INSERT OR IGNORE INTO papers VALUES (?, ?, ?, ?, ?)
        """,
            (
                p["paper_id"],
                p["title"],
                p["abstract"],
                p["published"],
                p["primary_category"],
            ),
        )

        for name in p["authors"]:
            cur.execute("INSERT OR IGNORE INTO authors(name) VALUES (?)", (name,))
            cur.execute("SELECT author_id FROM authors WHERE name=?", (name,))
            aid = cur.fetchone()[0]
            cur.execute(
                """
            INSERT INTO paper_authors VALUES (?, ?)
            """,
                (p["paper_id"], aid),
            )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    insert_data("data/processed/papers_clean.json")
    print("[✓] SQLite database created")
