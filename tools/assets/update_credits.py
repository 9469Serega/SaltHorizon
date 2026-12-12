"""Rebuild the third-party model credits from the assets actually in SourceArt.

Every SourceArt/Models/**/asset.json whose "source" names an open-source origin
("Poly Haven: <title> (<author>), CC0, <url>" or "Sketchfab: <title> (<author>), CC-BY 4.0, <url>")
becomes one line in:
  - Content/SaltHorizon/Data/Credits.json, section "Модели из открытых источников" (the in-game credits);
  - Docs/CREDITS.md, the table between the <!-- models:begin --> / <!-- models:end --> markers.

Usage:  python -I tools/assets/update_credits.py
"""
import glob
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CREDITS_JSON = os.path.join(ROOT, "Content", "SaltHorizon", "Data", "Credits.json")
CREDITS_MD = os.path.join(ROOT, "Docs", "CREDITS.md")
SECTION = "Модели из открытых источников"
SOURCE_RE = re.compile(r"^(Poly Haven|Sketchfab|Fab): (.+?) \((.+?)\), (CC0|CC-BY[^,]*), (https://\S+)$")


def collect():
    rows = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "SourceArt", "Models", "*", "*", "asset.json"))):
        with open(path, encoding="utf-8") as f:
            meta = json.load(f)
        m = SOURCE_RE.match(meta.get("source", "").strip())
        if not m:
            continue
        site, title, author, lic, url = m.groups()
        if "NC" in lic or "ND" in lic:
            raise SystemExit(f"{path}: licence {lic} is not allowed (CC0 / CC-BY only)")
        key = url
        row = rows.setdefault(key, {"site": site, "title": title, "author": author, "license": lic, "url": url, "used": []})
        row["used"].append(f"{meta.get('category', '')}/{meta.get('name', '')}")
    return sorted(rows.values(), key=lambda r: (r["site"], r["title"]))


def main():
    rows = collect()
    with open(CREDITS_JSON, encoding="utf-8") as f:
        credits = json.load(f)
    lines = [f"«{r['title']}» — {r['author']} ({r['site']}, {r['license']})" for r in rows]
    if not lines:
        lines = ["Список пополняется: каждый автор (CC-BY и CC0) указан здесь с названием модели и лицензией."]
    sections = [s for s in credits["sections"] if s["title"] != SECTION]
    sections.append({"title": SECTION, "lines": lines})
    credits["sections"] = sections
    with open(CREDITS_JSON, "w", encoding="utf-8", newline="\n") as f:
        json.dump(credits, f, ensure_ascii=False, indent=2)
        f.write("\n")

    with open(CREDITS_MD, encoding="utf-8") as f:
        md = f.read()
    table = ["<!-- models:begin -->", "| Модель | Автор | Источник | Лицензия | Где используется |", "|---|---|---|---|---|"]
    for r in rows:
        table.append(f"| {r['title']} | {r['author']} | [{r['site']}]({r['url']}) | {r['license']} | {', '.join('`' + u + '`' for u in r['used'])} |")
    table.append("<!-- models:end -->")
    block = "\n".join(table)
    if "<!-- models:begin -->" in md:
        md = re.sub(r"<!-- models:begin -->.*?<!-- models:end -->", lambda _: block, md, flags=re.S)
    else:
        md = md.rstrip("\n") + "\n\n## Модели из открытых источников\n\n" + block + "\n"
    with open(CREDITS_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    print(f"credits: {len(rows)} models")


if __name__ == "__main__":
    main()
