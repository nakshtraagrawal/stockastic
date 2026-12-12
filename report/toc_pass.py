"""Fill the static TOC / LOF / LOT with page numbers read from a LibreOffice render.

pass 1: build with placeholder numbers -> PDF -> find each entry's page
pass 2: build with those numbers -> PDF -> check every entry is still on the same page
Then copies the final PDF next to the docx in report/.

Usage (from anywhere, with a Python that has python-docx, pillow and pymupdf):
    python report/toc_pass.py
Needs LibreOffice (macOS: brew install --cask libreoffice); set SOFFICE to override its path.
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import pymupdf

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
BUILD = HERE / "build_report.py"
BATCH_NO = re.search(r'^BATCH_NO = "(.*?)"', BUILD.read_text(), re.M).group(1)
NAME = f"{BATCH_NO or 'BatchNo'}_Stockastic_Report"
DOCX = str(HERE / f"{NAME}.docx")
SOFFICE = os.environ.get("SOFFICE", "/Applications/LibreOffice.app/Contents/MacOS/soffice")
S = tempfile.mkdtemp(prefix="stockastic_toc_")
OUTDIR = f"{S}/lo"
PAGES_JSON = f"{S}/pages.json"
ENTRIES_JSON = f"{S}/entries.json"
LEADER = re.compile(r"\.{4,}\s*\d+\s*$", re.M)


def build(pages):
    json.dump(pages, open(PAGES_JSON, "w"))
    env = dict(os.environ, PAGES_JSON=PAGES_JSON, ENTRIES_JSON=ENTRIES_JSON)
    subprocess.run([sys.executable, str(BUILD)], cwd=REPO, env=env, check=True,
                   stdout=subprocess.DEVNULL)
    return json.load(open(ENTRIES_JSON))


def render():
    os.makedirs(OUTDIR, exist_ok=True)
    subprocess.run([SOFFICE, "--headless", "-env:UserInstallation=file://" + S + "/lo_profile",
                    "--convert-to", "pdf", "--outdir", OUTDIR, DOCX], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"{OUTDIR}/{NAME}.pdf"


def norm(t):
    t = t.replace("­", "").replace("‑", "-")
    return re.sub(r"\s+", "", t)  # drop all whitespace: line wraps can fall anywhere


def locate(pdf, entries):
    doc = pymupdf.open(pdf)
    texts = [d.get_text() for d in doc]
    list_pages = {i for i, t in enumerate(texts) if len(LEADER.findall(t)) >= 3}
    # drop only the list entries themselves (text blocks with dot leaders), keep the rest of the page
    body = ["".join(norm(b[4]) for b in d.get_text("blocks") if not re.search(r"\.{4,}", b[4]))
            for d in doc]
    pages = {}
    for kind in ("toc", "lof", "lot"):
        cur = 0
        for text, _lvl in entries[kind]:
            key = norm(text)[:40]
            hit = next((i for i in range(cur, len(body)) if key in body[i]), None)
            if hit is None:
                sys.exit(f"not found in render: {text!r}")
            pages[text] = str(hit + 1)  # footer PAGE numbering starts at 1 on the cover
            cur = hit
    return pages, sorted(p + 1 for p in list_pages), len(doc)


entries = build({})
p1, lp1, n1 = locate(render(), entries)
build(p1)
p2, lp2, n2 = locate(render(), entries)
diff = {k: (p1[k], p2[k]) for k in p1 if p1[k] != p2[k]}
print("pages", n1, "->", n2, "| list pages", lp1, "->", lp2, "| changed", diff)
if diff:
    build(p2)
    p3, _, _ = locate(render(), entries)
    assert p3 == p2, "page numbers did not settle"
shutil.copy(f"{OUTDIR}/{NAME}.pdf", HERE / f"{NAME}.pdf")
print("wrote", DOCX, "and", HERE / f"{NAME}.pdf")
for kind in ("toc", "lof", "lot"):
    for text, lvl in entries[kind]:
        print(f"{kind}  {'  ' * (lvl - 1)}{text[:70]:<72} {p2[text]}")
