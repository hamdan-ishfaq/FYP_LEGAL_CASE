"""Named-entity recognition on judgments (Objective 2, D-014).

A RoBERTa token classifier trained on the annotated Pakistan Supreme Court civil appeal
judgments (Zenodo record 21671415, CC BY 4.0), then run over every judgment in the corpus.
The entities go to ``data/build/entities.db``, which the graph reads (Objective 3) and the
app shows, each with the words around it so it can be checked.

    python -m fstlegal.corpus.ner train      # fetches the dataset, trains, scores on its test split
    python -m fstlegal.corpus.ner extract    # tags the corpus -> data/build/entities.db

Training and tagging need torch and transformers (``pip install -e ".[ner]"``, a GPU helps).
Everything else only reads the SQLite file.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import re
import sqlite3
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

from ..retrieval.store import Corpus
from .cases import judge_id
from .citations import citation_key
from .laws import mentions

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "ner"
MODEL_DIR = ROOT / "runtime" / "models" / "ner-roberta-pk"
DEFAULT_PATH = ROOT / "data" / "build" / "entities.db"
REPORT = ROOT / "docs" / "reports" / "ner_eval.json"

DATASET_URL = ("https://zenodo.org/api/records/21671415/files/"
               "Information_Extraction_Pakistan_CourtRoom.zip/content")
DATASET_MD5 = "8c88feb5101bb5f47357415e42875ed0"
BASE_MODEL = "FacebookAI/roberta-base"
WINDOW, STRIDE = 160, 140  # words per model input; windows overlap by 20

# the dataset's labels -> the names used here ("Approved", a reporting stamp, is left out)
TYPES = {"per": "PERSON", "org": "ORG", "loc": "LOCATION", "date": "DATE", "money": "MONEY",
         "caseno": "CASE_NUMBER", "appealcaseno": "LOWER_CASE_NUMBER",
         "appealcourt": "APPEALED_COURT", "ref": "LEGAL_REF", "refcase": "CASE_CITED",
         "refcourt": "COURT_CITED", "resp": "RESPONDENT", "FIRno": "FIR_NUMBER"}
LABELS = ["O"] + [f"{p}-{t}" for t in TYPES.values() for p in "BI"]

# words as the dataset splits them: "No.194" and dates stay whole, other punctuation is separate
_WORD = re.compile(r"No\.\s?\d+|\d+(?:[./-]\d+)*|\w+(?:['’-]\w+)*|[^\w\s]")


# --------------------------------------------------------------------------- data

def fetch_dataset() -> Path:
    """The annotated judgments, downloaded once and checked against the pinned hash."""
    folder = DATA / "zenodo"
    found = list(folder.glob("*/SCP/train.txt"))
    if found:
        return found[0].parent
    with urllib.request.urlopen(DATASET_URL, timeout=300) as r:
        raw = r.read()
    if hashlib.md5(raw).hexdigest() != DATASET_MD5:
        raise RuntimeError("the NER dataset does not match its pinned checksum")
    zipfile.ZipFile(io.BytesIO(raw)).extractall(folder)
    return next(folder.glob("*/SCP/train.txt")).parent


def read_iob(path: Path, window: int = WINDOW) -> list[tuple[list[str], list[str]]]:
    """(words, labels) chunks: the file's sentences packed up to ``window`` words."""
    chunks, words, labels, sent = [], [], [], []

    def close_sentence() -> None:
        nonlocal words, labels
        if words and len(words) + len(sent) > window:
            chunks.append((words, labels))
            words, labels = [], []
        for word, label in sent:
            words.append(word)
            labels.append(label)
        sent.clear()

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 2:
            close_sentence()
            continue
        prefix, _, kind = parts[-1].partition("-")
        name = TYPES.get(kind)
        sent.append((parts[0], f"{prefix}-{name}" if name else "O"))
        if len(sent) >= window:
            close_sentence()
    close_sentence()
    if words:
        chunks.append((words, labels))
    return chunks


def spans(labels: list[str]) -> list[tuple[str, int, int]]:
    """(type, first word, one past last) for each entity in an IOB label list. An I- with a
    new type starts a new entity, so a slightly wrong tagging still yields spans."""
    out, start, kind = [], None, None
    for i, label in enumerate([*labels, "O"]):
        prefix, _, name = label.partition("-")
        if start is not None and (prefix != "I" or name != kind):
            out.append((kind, start, i))
            start = None
        if prefix in ("B", "I") and start is None:
            start, kind = i, name
    return out


def scores(gold: list[list[str]], predicted: list[list[str]]) -> dict:
    """Exact-span precision, recall and F1, per type and overall (micro)."""
    hit, found, true = Counter(), Counter(), Counter()
    for g, p in zip(gold, predicted, strict=True):
        gs, ps = set(spans(g)), set(spans(p))
        for counter, items in ((hit, gs & ps), (found, ps), (true, gs)):
            counter.update(kind for kind, _, _ in items)

    def prf(h: int, f: int, t: int) -> dict:
        precision, recall = h / f if f else 0.0, h / t if t else 0.0
        f1 = 2 * precision * recall / (precision + recall) if h else 0.0
        return {"precision": round(precision, 3), "recall": round(recall, 3),
                "f1": round(f1, 3), "support": t}

    types = {k: prf(hit[k], found[k], true[k]) for k in sorted(true)}
    return {"overall": prf(sum(hit.values()), sum(found.values()), sum(true.values())),
            "types": types}


# --------------------------------------------------------------------------- model

def _encode(tokenizer, chunks: list[list[str]]):
    return tokenizer(chunks, is_split_into_words=True, truncation=True, max_length=512,
                     padding=True, return_tensors="pt")


def predict(model, tokenizer, chunks: list[list[str]], batch: int = 32) -> list[list[str]]:
    """A label for every word of every chunk (the label of its first sub-token)."""
    import torch

    out: list[list[str]] = []
    model.eval()
    for i in range(0, len(chunks), batch):
        part = chunks[i:i + batch]
        enc = _encode(tokenizer, part)
        with torch.inference_mode(), torch.autocast("cuda", enabled=model.device.type == "cuda"):
            best = model(**enc.to(model.device)).logits.argmax(-1).cpu()
        for row, words in enumerate(part):
            labels, seen = ["O"] * len(words), set()
            for pos, word in enumerate(enc.word_ids(row)):
                if word is not None and word not in seen:
                    seen.add(word)
                    labels[word] = model.config.id2label[int(best[row, pos])]
            out.append(labels)
    return out


def train(epochs: int = 4, batch: int = 16, seed: int = 1) -> dict:
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    torch.manual_seed(seed)
    rng = random.Random(seed)
    folder = fetch_dataset()
    splits = {s: read_iob(folder / f"{s}.txt") for s in ("train", "valid", "test")}
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, add_prefix_space=True)
    ids = {label: i for i, label in enumerate(LABELS)}
    model = AutoModelForTokenClassification.from_pretrained(
        BASE_MODEL, num_labels=len(LABELS), id2label=dict(enumerate(LABELS)),
        label2id=ids).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-5, weight_decay=0.01)
    data = splits["train"]
    steps = epochs * ((len(data) + batch - 1) // batch)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, 3e-5, total_steps=steps,
                                                   pct_start=0.1, anneal_strategy="linear")
    scaler = torch.amp.GradScaler(enabled=device == "cuda")

    def evaluate(name: str) -> dict:
        words = [w for w, _ in splits[name]]
        return scores([g for _, g in splits[name]], predict(model, tokenizer, words))

    best = -1.0
    for epoch in range(1, epochs + 1):
        model.train()
        order = rng.sample(range(len(data)), len(data))
        total = 0.0
        for i in range(0, len(order), batch):
            part = [data[j] for j in order[i:i + batch]]
            enc = _encode(tokenizer, [w for w, _ in part])
            target = torch.full(enc["input_ids"].shape, -100)
            for row, (_, labels) in enumerate(part):
                previous = None
                for pos, word in enumerate(enc.word_ids(row)):
                    if word is not None and word != previous:
                        target[row, pos] = ids[labels[word]]
                    previous = word
            with torch.autocast("cuda", enabled=device == "cuda"):
                loss = model(**enc.to(device), labels=target.to(device)).loss
            optimizer.zero_grad()
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            schedule.step()
            total += loss.item()
        valid = evaluate("valid")["overall"]
        print(f"epoch {epoch}: loss {total / (len(order) / batch):.3f}, "
              f"valid F1 {valid['f1']:.3f}", flush=True)
        if valid["f1"] > best:  # keep the epoch that does best on the validation split
            best = valid["f1"]
            model.save_pretrained(MODEL_DIR)
            tokenizer.save_pretrained(MODEL_DIR)
    model = AutoModelForTokenClassification.from_pretrained(MODEL_DIR).to(device)
    report = {"model": BASE_MODEL, "dataset": "zenodo 21671415 (SCP)", "epochs": epochs,
              "seed": seed, "chunks": {k: len(v) for k, v in splits.items()},
              "valid": evaluate("valid"), "test": evaluate("test")}
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


# --------------------------------------------------------------------------- the corpus

_SCHEMA = """
CREATE TABLE entities (judgment_id TEXT, type TEXT, text TEXT, norm TEXT, mentions INTEGER,
                       role TEXT, context TEXT, PRIMARY KEY (judgment_id, type, norm));
CREATE TABLE links (judgment_id TEXT, rel TEXT, target TEXT,
                    PRIMARY KEY (judgment_id, rel, target));
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""

_COUNSEL = re.compile(r"\b(advocate|counsel|ASC|AOR|attorney|D\.?A\.?G|A\.?A\.?G|A\.?G\.?P|"
                      r"departmental representative)\b", re.I)
_JUDGE = re.compile(r"\b(justice|chairman|member|J\.)", re.I)
_CITATION = re.compile(r"\b(?:(?:19|20)\d\d\s+[A-Z][A-Za-z.() ]{1,14}?\s?\d+|"
                       r"(?:PLD|NLR)\s+(?:19|20)\d\d\s+[A-Za-z. ]{1,20}?\d+)\b")


# one of these words on its own is a piece of a name that the model cut, not an entity
_FRAGMENTS = frozenset(
    "a an and act appeal article civil constitution court criminal federal high in mr mrs "
    "mst muhammad of order petition rule rules section service supreme the tribunal writ".split())


def norm(kind: str, text: str) -> str:
    """One key for the spellings of one entity."""
    if kind == "PERSON":
        return judge_id(text).removeprefix("JUDGE:")
    key = " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())
    return key.removeprefix("the ")


def role_of(kind: str, name: str, context: str, bench: set[str]) -> str:
    """What a person is in this judgment: judge, counsel or other."""
    if kind != "PERSON":
        return ""
    if name in bench:
        return "judge"
    if _COUNSEL.search(context):
        return "counsel"
    return "judge" if _JUDGE.search(context) else "other"


def merge(judgment: dict, found: list[tuple[str, int, int]], text: str,
          citations: dict[str, str]) -> tuple[list[tuple], list[tuple]]:
    """Entity rows and graph links for one judgment from its character spans."""
    bench = {norm("PERSON", n) for n in judgment["bench"]}
    rows: dict[tuple[str, str], list] = {}
    links: set[tuple[str, str]] = set()
    for kind, start, end in found:
        value = " ".join(text[start:end].split()).strip(" ,.;:()\"'-")
        key = norm(kind, value)
        if len(key) < 3 or len(value) > 200 or key in _FRAGMENTS:
            continue
        context = " ".join(text[max(0, start - 80):end + 80].split())
        row = rows.get((kind, key))
        if row:
            row[4] += 1
        else:
            rows[kind, key] = [judgment["id"], kind, value, key, 1,
                               role_of(kind, key, context, bench), context]
        if kind == "LEGAL_REF":
            links.update(("REFERS_TO", unit) for unit in mentions(value))
        elif kind == "CASE_CITED":
            for cite in _CITATION.findall(value):
                target = citations.get(citation_key(cite))
                if target and target != judgment["id"]:
                    links.add(("CITES_TEXT", target))
        elif kind == "ORG":
            links.add(("MENTIONS_ORG", f"ORG:{key}"))
        elif kind == "RESPONDENT":
            links.add(("HAS_RESPONDENT", f"ORG:{key}"))
    links.update(("HAS_COUNSEL", f"PERSON:{r[3]}") for r in rows.values() if r[5] == "counsel")
    return ([tuple(r) for r in rows.values()],
            [(judgment["id"], rel, target) for rel, target in sorted(links)])


def keep_longest(found: set, kind: str, start: int, end: int) -> None:
    """Add a span unless a longer one of its type overlaps it. An entity cut at one window's
    edge is seen whole by the next, and the whole one must win."""
    same = {s for s in found if s[0] == kind and s[1] < end and start < s[2]}
    if all(end - start > e - b for _, b, e in same):
        found -= same
        found.add((kind, start, end))


def windows(text: str) -> list[list[re.Match]]:
    words = list(_WORD.finditer(text))
    return [words[i:i + WINDOW] for i in range(0, max(1, len(words) - (WINDOW - STRIDE)), STRIDE)
            if words]


def extract(collections: tuple[str, ...] = ("fst", "referred", "sc"),
            path: Path = DEFAULT_PATH, batch: int = 64) -> Counter:
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    corpus = Corpus()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModelForTokenClassification.from_pretrained(MODEL_DIR).to(device)
    citations = corpus.citation_index()
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(_SCHEMA)
    counts: Counter = Counter()
    ids = [j for c in collections for j in corpus.judgment_ids(c)]
    for at in range(0, len(ids), 200):  # a couple of hundred judgments at a time
        docs = [corpus.judgment(j) for j in ids[at:at + 200]]
        parts = [(d, w) for d in docs for w in windows(d["full_text"])]
        tagged = predict(model, tokenizer, [[m.group(0) for m in w] for _, w in parts], batch)
        found: dict[str, set] = {d["id"]: set() for d in docs}
        for (doc, words), labels in zip(parts, tagged, strict=True):
            for kind, a, b in spans(labels):
                keep_longest(found[doc["id"]], kind, words[a].start(), words[b - 1].end())
        for d in docs:
            rows, links = merge(d, sorted(found[d["id"]], key=lambda x: x[1]), d["full_text"],
                                citations)
            con.executemany("INSERT INTO entities VALUES (?,?,?,?,?,?,?)", rows)
            con.executemany("INSERT INTO links VALUES (?,?,?)", links)
            counts["judgments"] += 1
            counts.update(f"entities:{r[1]}" for r in rows)
            counts.update(f"links:{rel}" for _, rel, _ in links)
        con.commit()
        if at % 2000 == 0:
            print(f"{counts['judgments']:,} judgments", flush=True)
    con.execute("INSERT INTO meta VALUES ('corpus_hash', ?)", (corpus.content_hash,))
    con.commit()
    con.close()
    tmp.replace(path)
    return counts


def load(path: Path = DEFAULT_PATH):
    """Read-only access for the app and the graph; None until ``extract`` has run."""
    if not path.exists():
        return None
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("train", "extract"))
    args = parser.parse_args()
    if args.command == "train":
        print(json.dumps(train()["test"], indent=2))
    else:
        counts = extract()
        for key in sorted(counts):
            print(f"{key:36s} {counts[key]:>10,}")


if __name__ == "__main__":
    main()
