"""Stable encodings for published cases, exported inputs and file fingerprints."""

import csv
import hashlib
import json
import os
from pathlib import Path


def cases_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def request_json(row):
    if "number_tokens" not in row:
        return json.dumps(row["input"], allow_nan=False)
    tokens = row["number_tokens"]
    fields = (f"{json.dumps(key)}: {tokens[key] if key in tokens else json.dumps(value, allow_nan=False)}"
              for key, value in row["input"].items())
    return "{" + ", ".join(fields) + "}"


def csv_input(inputs):
    return {key: json.dumps(value) if isinstance(value, list) or value is None else value
            for key, value in inputs.items()}


def write_inputs(path, cases):
    if path.suffix.lower() == ".json":
        rows = ('  {"id": ' + json.dumps(row["id"]) + ', "input": ' + request_json(row) + "}" for row in cases)
        path.write_text("[\n" + ",\n".join(rows) + "\n]\n", encoding="utf-8")
    elif path.suffix.lower() == ".csv":
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=["id", *cases[0]["input"]])
            writer.writeheader()
            writer.writerows({"id": row["id"], **csv_input(row["input"]), **row.get("number_tokens", {})} for row in cases)
    else:
        raise ValueError("Input export requires a .json or .csv extension")


def files_fingerprint(root, paths):
    names = sorted({Path(os.path.relpath(path, root)).as_posix() for path in paths})
    digest = hashlib.sha256()
    sizes = {}
    for name in names:
        data = (root / name).read_bytes()
        sizes[name] = (len(data.splitlines()), len(data))
        # A filename cannot contain NUL, and the byte count delimits arbitrary file contents.
        digest.update(name.encode("utf-8") + b"\0" + len(data).to_bytes(8, "big") + data)
    return digest.hexdigest(), sizes
