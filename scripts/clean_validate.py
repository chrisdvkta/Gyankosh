import datetime
import json
from pathlib import Path
import re
import yaml

CONFIG = yaml.safe_load(open("config.yaml"))
RAW_DIR = Path(CONFIG["storage"]["raw_dir"])


def clean_text(text):
    if not text:
        return ""
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_entry(entry):
    try:
        paper_id = entry["id"].split("/")[-1]
        title = clean_text(entry["title"])
        abstract = clean_text(entry["summary"])

        if len(abstract) < 100:
            return None

        published_str = entry["published"].replace("Z", "")
        published = datetime.datetime.fromisoformat(published_str)

        # Extracting from the list of dicts: [{'name': 'Author A'}, ...]
        authors = [a["name"] for a in entry.get("authors", [])]

        # Extracting categories: [{'term': 'cs.AI'}, ...]
        categories = [t["term"] for t in entry.get("tags", [])]

        return {
            "paper_id": paper_id,
            "title": title,
            "abstract": abstract,
            "published": published.date().isoformat(),
            "authors": authors,
            "categories": categories,
            "primary_category": categories[0] if categories else "unknown",
        }

    except Exception as e:
        print(f"Error parsing: {e}")
        return None


def load_and_clean():
    cleaned = []
    for file in RAW_DIR.glob("*.json"):
        with open(file, "r") as f:
            entries = json.load(f)
            for e in entries:
                parsed = parse_entry(e)
                if parsed:
                    cleaned.append(parsed)
    return cleaned


if __name__ == "__main__":
    data = load_and_clean()
    out = Path(CONFIG["storage"]["processed_dir"])
    out.mkdir(parents=True, exist_ok=True)

    with open(out / "papers_clean.json", "w") as f:
        json.dump(data, f, indent=2)

    print(f"Cleaned papers: {len(data)}")
