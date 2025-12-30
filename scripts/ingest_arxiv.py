from email import feedparser
import json
from pathlib import Path
import time
import requests
import tqdm
import yaml


CONFIG = yaml.safe_load(open("config.yaml"))

BASE_URL = "http://export.arxiv.org/api/query"


def fetch_arxiv(category, start=0, max_results=100):
    query = {
        "search_query": f"cat:{category}",
        "start": start,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }

    response = requests.get(BASE_URL, params=query, timeout=30)
    response.raise_for_status()
    return feedparser.parse(response.text)


def ingest_category(category):
    raw_dir = Path(CONFIG["storage"]["raw_dir"])
    raw_dir.mkdir(parents=True, exist_ok=True)
    max_results = CONFIG["arxiv"]["max_results"]
    batch_size = CONFIG["arxiv"]["batch_size"]

    all_entries = []

    for start in tqdm(range(0, max_results, batch_size), desc=f"Ingesting {category}"):
        feed = fetch_arxiv(category, start, batch_size)
        if not feed.entries:
            break
        all_entries.extend(feed.entries)
        time.sleep(3)

    out_file = raw_dir / f"{category.replace('.', '_')}.json"
    with open(out_file, "w") as f:
        json.dump(all_entries, f, indent=2)

    print(f"Saved {len(all_entries)} papers for {category}")


if __name__ == "__main__":
    for cat in CONFIG["arxiv"]["categories"]:
        ingest_category(cat)
