"""Build/query the local Sales reference index. Never sends archive text to a provider."""
import argparse
from contextlib import closing
import csv
from io import BytesIO, TextIOWrapper
import json
import logging
from pathlib import Path
import re
import sqlite3
import tempfile
from zipfile import ZipFile

DS_TEXT = (
    ("01_Text/DS01/cleaned_custom_dataset.csv", "synthetic_sales_examples", ("full_text", "conversation")),
    ("01_Text/DS02/bitext-retail-ecommerce-llm-chatbot-training-dataset.csv", "retail_examples", ("instruction", "response")),
)


def sections(text, length=1700):
    # Split on whitespace with small context overlap, rather than cutting mid-word.
    text = " ".join(text.replace("\x00", "").split())
    i = 0
    while i < len(text):
        j = min(len(text), i + length)
        if j < len(text):
            space = text.rfind(" ", i + length // 2, j)
            j = space if space > i else j
        yield text[i:j]
        if j >= len(text):
            break
        i = max(i + 1, j - 120)


def add(db, member, loc, kind, text):
    n = 0
    for part in sections(text):
        db.execute("insert into docs values(?,?,?,?)", (member, str(loc), kind, part))
        n += 1
    return n


def build(archive, destination, include_text):
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    dest = destination.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kb-index-", dir=dest.parent) as workspace:
        scratch = Path(workspace) / "index.sqlite"
        stats = {"pdf_members":0, "pdf_members_indexed":0, "pdf_pages":0, "pdf_pages_with_text":0,
                 "pdf_pages_without_text":[], "pdf_errors":[], "text_rows":{}, "text_errors":[],
                 "searchable_chunks":0, "raw_sent_to_groq":False, "runtime_product_facts":"first-party cards only"}
        with ZipFile(archive) as z, closing(sqlite3.connect(scratch)) as db:
            db.execute("create virtual table docs using fts5(member UNINDEXED, location UNINDEXED, kind UNINDEXED, text, tokenize='unicode61')")
            db.execute("create table metadata (key text primary key, value text not null)")
            names = [x for x in z.infolist() if not x.is_dir()]
            pdfs = sorted((x for x in names if Path(x.filename).suffix.lower() == ".pdf"), key=lambda x:x.filename)
            stats["pdf_members"] = len(pdfs)
            for member in pdfs:
                before = stats["searchable_chunks"]
                if member.file_size > 70_000_000:
                    stats["pdf_errors"].append({"member":member.filename, "reason":"size limit"})
                    continue
                try:
                    reader = PdfReader(BytesIO(z.read(member)), strict=False)
                    for i,page in enumerate(reader.pages, 1):
                        stats["pdf_pages"] += 1
                        text = page.extract_text() or ""
                        count = add(db, member.filename, i, "reference_pdf", text)
                        if count:
                            stats["pdf_pages_with_text"] += 1
                            stats["searchable_chunks"] += count
                        else:
                            stats["pdf_pages_without_text"].append({"member":member.filename,"page":i})
                except Exception as e:
                    stats["pdf_errors"].append({"member":member.filename,"reason":type(e).__name__})
                if stats["searchable_chunks"] > before:
                    stats["pdf_members_indexed"] += 1
            db.commit()
            print(json.dumps({"stage":"pdfs","members":stats["pdf_members_indexed"],"pages_with_text":stats["pdf_pages_with_text"]}), flush=True)
            if include_text:
                csv.field_size_limit(5_000_000)
                for name, kind, cols in DS_TEXT:
                    summary = {"rows_read":0, "rows_indexed":0}
                    stats["text_rows"][kind] = summary
                    if name not in z.namelist():
                        stats["text_errors"].append({"member":name,"reason":"missing"})
                        continue
                    try:
                        with z.open(name) as binary, TextIOWrapper(binary, encoding="utf-8-sig", newline="") as t:
                            reader = csv.reader(t)
                            header = next(reader)
                            indices = [header.index(col) for col in cols]
                            for row in reader:
                                summary["rows_read"] += 1
                                if len(row) != len(header):
                                    continue
                                first, second = (row[i] for i in indices)
                                content = (first or second) if kind == "synthetic_sales_examples" else "\n".join((first,second))
                                count = add(db, name, summary["rows_read"], kind, content)
                                summary["rows_indexed"] += bool(count)
                                stats["searchable_chunks"] += count
                                if summary["rows_read"] % 1000 == 0:
                                    db.commit()
                            db.commit()
                    except (UnicodeError, csv.Error, ValueError, KeyError, StopIteration) as e:
                        stats["text_errors"].append({"member":name,"reason":type(e).__name__})
                    print(json.dumps({"stage":kind,**summary}), flush=True)
            db.execute("insert into metadata values(?,?)", ("inventory",json.dumps(stats)))
            db.commit()
        scratch.replace(dest)
    print(json.dumps(stats, indent=2))


def search(index, query, limit=5, kind='reference_pdf'):
    tokens = re.findall(r"\w{2,}", query.lower())[:12]
    terms = " OR ".join('"' + token + '"' for token in tokens)
    if not terms:
        return []
    with closing(sqlite3.connect(index.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        rows = db.execute(
            "select member, location, kind, snippet(docs,3,'','',' ... ',22) "
            "from docs where docs match ? and kind=? order by bm25(docs) limit ?",
            (terms,kind,limit),
        )
        return [dict(zip(("source","page","status","excerpt"),r)) for r in rows]


TEXT_SUFFIXES = (".md", ".txt", ".jsonl", ".json", ".csv")


def add_all(archive, index, transcripts=None):
    """Owner decision 2026-12-22: every dataset source may be ingested. Adds each remaining text member (kind
    dataset_text) and the local media transcripts (kinds from transcribe_sales_media.py) to an existing index.
    Local only: nothing is sent to a provider."""
    from zipfile import ZipFile
    done = {name for name, _, _ in DS_TEXT}
    stats = {"text_members": 0, "text_chunks": 0, "transcript_members": 0, "transcript_chunks": 0, "skipped": []}
    with closing(sqlite3.connect(index)) as db, ZipFile(archive) as z:
        for m in sorted(z.infolist(), key=lambda x: x.filename):
            if Path(m.filename).suffix.lower() not in TEXT_SUFFIXES or m.filename in done:
                continue
            if m.file_size > 50_000_000:
                stats["skipped"].append({"member": m.filename, "reason": "over 50 MB"})
                continue
            text = z.read(m).decode("utf-8", "replace")
            n = add(db, m.filename, 1, "dataset_text", text)
            stats["text_members"] += bool(n)
            stats["text_chunks"] += n
        if transcripts:
            by_member = {}
            for line in Path(transcripts).read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                by_member.setdefault((row["member"], row["kind"]), []).append(row["text"])
            for (member, kind), parts in sorted(by_member.items()):
                n = add(db, member, "transcript", kind, " ".join(parts))
                stats["transcript_members"] += bool(n)
                stats["transcript_chunks"] += n
        db.commit()
    print(json.dumps(stats, indent=1), flush=True)
    return stats


def main():
    root = argparse.ArgumentParser(description=__doc__)
    modes = root.add_subparsers(dest="mode",required=True)
    write = modes.add_parser("build")
    write.add_argument("archive",type=Path)
    write.add_argument("index",type=Path)
    write.add_argument("--include-text",action="store_true")
    more = modes.add_parser("add-all")
    more.add_argument("archive",type=Path)
    more.add_argument("index",type=Path)
    more.add_argument("--transcripts",type=Path)
    read = modes.add_parser("search")
    read.add_argument("index",type=Path)
    read.add_argument("query")
    read.add_argument("--kind",choices=["reference_pdf","synthetic_sales_examples","retail_examples","dataset_text","purchased_call_transcript","roleplay_call_transcript","video_audio_transcript","dataset_audio_transcript"],default="reference_pdf")
    args = root.parse_args()
    if args.mode=="build":
        build(args.archive,args.index,args.include_text)
    elif args.mode=="add-all":
        add_all(args.archive,args.index,args.transcripts)
    else:
        print(json.dumps(search(args.index,args.query,kind=args.kind),ensure_ascii=True,indent=2))


if __name__=="__main__":
    main()
