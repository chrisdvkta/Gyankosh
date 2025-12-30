import datetime
import json
from pathlib import Path
import re
import yaml


CONFIG = yaml.safe_load(open("config.yaml"))
RAW_DIR = Path(CONFIG["storage"]["raw_dir"])


def clean_text(text):
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_entry(entry):
    try:
        paper_id = entry.id.split("/")[-1]
        title = clean_text(entry.title)
        abstract = clean_text(entry.summary)

        if len(abstract) < 100:
            return None

        published = datetime.fromisoformat(entry.published.replace("Z", ""))

        authors = [a.name for a in entry.authors]

        categories = [t["term"] for t in entry.tags]

        return {
            "paper_id": paper_id,
            "title": title,
            "abstract": abstract,
            "published": published.date().isoformat(),
            "authors": authors,
            "categories": categories,
            "primary_category": categories[0],
        }

    except Exception:
        return None


def load_and_clean():
    cleaned = []
    for file in RAW_DIR.glob("*.json"):
        entries = json.load(open(file))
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

    print(f"CLeaned papers : {len(data)}")
