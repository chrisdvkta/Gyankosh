import asyncio
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

from backend.app.db.models import Paper
from backend.app.db.session import AsyncSessionLocal

CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def load_config():
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)


def parse_arxiv_entry(entry):
    try:
        id_url = entry.find("{http://www.w3.org/2005/Atom}id").text
        paper_id = id_url.split("/")[-1]
        paper_id = paper_id.split("v")[0]

        title = entry.find("{http://www.w3.org/2005/Atom}title").text.strip()
        summary = entry.find("{http://www.w3.org/2005/Atom}summary").text.strip()
        published_str = entry.find("{http://www.w3.org/2005/Atom}published").text
        published = datetime.strptime(published_str, "%Y-%m-%dT%H:%M:%SZ").date()

        category = entry.find("{http://arxiv.org/schemas/atom}primary_category").attrib[
            "term"
        ]

        return {
            "paper_id": paper_id,
            "title": title,
            "abstract": summary,
            "published": published,
            "primary_category": category,
        }
    except Exception as e:
        print(f"Error parsing entry: {e}")
        return None


async def ingest_arxiv():
    config = load_config()
    # Handle typo in config.yaml if present, fallback to correct spelling
    arxiv_conf = config.get("arvix", config.get("arxiv", {}))

    categories = arxiv_conf.get("categories", ["cs.AI"])
    max_results = arxiv_conf.get("max_results", 100)
    batch_size = arxiv_conf.get("batch_size", 100)

    # Construct query
    cat_query = "+OR+".join([f"cat:{c}" for c in categories])
    base_url = "http://export.arxiv.org/api/query"

    print(f"Fetching up to {max_results} papers for {categories}...")

    async with AsyncSessionLocal() as db:
        total_ingested = 0
        start = 0

        while start < max_results:
            # arXiv API max_results per request is limited, so we paginate
            current_batch_size = min(batch_size, max_results - start)
            query_url = f"{base_url}?search_query={cat_query}&start={start}&max_results={current_batch_size}&sortBy=submittedDate&sortOrder=descending"

            try:
                with urllib.request.urlopen(query_url) as url:
                    data = url.read()
            except Exception as e:
                print(f"Error fetching batch starting at {start}: {e}")
                break

            root = ET.fromstring(data)
            entries = root.findall("{http://www.w3.org/2005/Atom}entry")

            if not entries:
                break

            batch_count = 0
            for entry in entries:
                parsed = parse_arxiv_entry(entry)
                if not parsed:
                    continue

                # Check if exists
                result = await db.execute(
                    select(Paper).where(Paper.paper_id == parsed["paper_id"])
                )
                existing = result.scalar_one_or_none()

                if not existing:
                    paper = Paper(**parsed)
                    db.add(paper)
                    batch_count += 1

            await db.commit()
            total_ingested += batch_count
            print(
                f"  Batch {start}-{start + len(entries)}: Ingested {batch_count} new papers."
            )

            start += len(entries)
            if len(entries) < current_batch_size:
                break  # No more results

            await asyncio.sleep(1)  # Rate limit

    print(f"Total ingested: {total_ingested}")


if __name__ == "__main__":
    asyncio.run(ingest_arxiv())
