"""Compare supplier answers with the published cases and the reference calculator."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from html import escape
from http.client import HTTPException
from itertools import islice
import json
import math
from pathlib import Path
import random
import re
import shlex
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from checker_formats import cases_json, files_fingerprint, request_json, write_inputs
from checker_inputs import load_inputs
from presentation import document, table

DEFAULT_SAMPLES = 2000
DEFAULT_SEED = 20261126
# Every report carries this, and the pack's pages show it. It lives here so the supplier kit needs no content folder.
SCOPE = ("Each expected answer comes from the prototype's calculator. The build checks that calculator against the "
         "Acts, and against every figure in the mathematical proofs; if any check fails, nothing is published. A pass "
         "means your program gave the expected answer for every case and every extra input the checker tried. It does "
         "not prove your program is right for inputs nobody tried: that would need your program itself to be written "
         "in, or checked by, a proof checker.")


class VendorError(ValueError):
    def __init__(self, reason, actual=None):
        super().__init__(reason)
        self.actual = actual


class ReplyError(VendorError):
    """A supplier reply could not be read in the expected format."""


def vendor_call(command, request, output, timeout):
    try:
        proc = subprocess.run(command, input=request.encode(), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise VendorError(f"timed out after {timeout:g} s") from exc
    except OSError as exc:
        raise VendorError(f"could not start command: {exc}") from exc
    if proc.returncode:
        raise VendorError(f"exit {proc.returncode}: {proc.stderr.decode(errors='replace').strip()}",
                          proc.stdout.decode(errors="replace"))

    return decode_reply(proc.stdout, output)


class ReplyNumber(Decimal):
    """Keep the spelling of a supplier number for the failure report."""

    def __init__(self, token):
        self.token = token


def reply_integer(token):
    try:
        return int(token)
    except ValueError:
        # Decimal can retain integers beyond Python's int-to-string conversion limit.
        return ReplyNumber(token)


def decode_reply(data, output):
    try:
        answer = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields,
                            parse_int=reply_integer, parse_float=ReplyNumber, parse_constant=invalid_constant)
    except (ValueError, InvalidOperation, RecursionError) as exc:
        raise ReplyError("invalid JSON", data.decode(errors="replace")) from exc
    return checked_answer(answer, output, data.decode(errors="replace"))


def invalid_constant(token):
    raise ValueError(token)


def output_fields(output):
    return (output,) if isinstance(output, str) else output


def checked_answer(answer, output, raw):
    fields = output_fields(output)
    if isinstance(answer, dict) and answer.keys() == set(fields):
        def valid(key, value):
            integer = type(value) is int or isinstance(value, ReplyNumber) and value == value.to_integral_value()
            minimum = fields[key].get("minimum") if isinstance(fields, dict) else 0
            return integer and (minimum is None or value >= minimum)

        if all(valid(key, value) for key, value in answer.items()):
            return answer[output] if isinstance(output, str) else answer
    kind = "integer" if isinstance(fields, dict) else "non-negative integer"
    raise ReplyError(f"expected {kind} fields {', '.join(fields)}", raw)


def post_input(url, body, output, timeout):
    request = Request(url, data=body.encode(), headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as reply:
            return decode_reply(reply.read(), output)
    except HTTPError as exc:
        with exc:
            raise VendorError(f"HTTP {exc.code}: {exc.reason}", exc.read().decode(errors="replace")) from exc
    except (TimeoutError, URLError, HTTPException, OSError) as exc:
        if isinstance(getattr(exc, "reason", exc), TimeoutError):
            raise VendorError(f"timed out after {timeout:g} s") from exc
        raise VendorError(f"HTTP request failed: {exc}") from exc


def unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def read_answers(path, cases):
    data = path.read_bytes()
    text = data.decode("utf-8")
    whitespace = re.compile(r"[ \t\r\n]*").match
    decoder = json.JSONDecoder(object_pairs_hook=unique_fields, parse_int=reply_integer,
                               parse_float=ReplyNumber, parse_constant=invalid_constant)
    pos = whitespace(text).end()
    if not text.startswith("{", pos):
        raise ValueError("the top-level value must be an object")
    pos = whitespace(text, pos + 1).end()
    replies = {}
    # Decode each value separately so even a syntax error can identify its case.
    if not text.startswith("}", pos):
        while True:
            if not text.startswith('"', pos):
                raise json.JSONDecodeError("Expected a quoted case ID", text, pos)
            case, pos = decoder.raw_decode(text, pos)
            if case in replies:
                raise ValueError(f"Duplicate case ID: {case}")
            pos = whitespace(text, pos).end()
            try:
                if not text.startswith(":", pos):
                    raise json.JSONDecodeError("Expected ':'", text, pos)
                start = whitespace(text, pos + 1).end()
                answer, pos = decoder.raw_decode(text, start)
                replies[case] = answer, text[start:pos]
                pos = whitespace(text, pos).end()
                if text.startswith("}", pos):
                    break
                if not text.startswith(",", pos):
                    raise json.JSONDecodeError("Expected ',' or '}'", text, pos)
            except (ValueError, InvalidOperation, RecursionError) as exc:
                raise ValueError(f"case {case!r}: {exc}") from exc
            pos = whitespace(text, pos + 1).end()
    pos = whitespace(text, pos + 1).end()
    if pos != len(text):
        raise json.JSONDecodeError("Unexpected text after answers object", text, pos)
    unexpected = replies.keys() - {row["id"] for row in cases}
    if unexpected:
        raise ValueError(f"Unexpected case ID: {min(unexpected)}")
    return replies, sha256(data).hexdigest()


def code_fingerprint(command, code):
    if not code:
        executable = Path(command[0])
        if not executable.is_file():
            return None
        code = [executable]
    files = []
    for path in map(Path, code):
        if path.is_dir():
            files.extend(child for child in path.rglob("*") if child.is_file())
        elif path.is_file():
            files.append(path)
        else:
            raise ValueError(f"Code path is not a file or directory: {path}")
    if not files:
        raise ValueError("No files in the specified code paths")
    return files_fingerprint(Path.cwd(), files)[0]


def input_set(area, rules, suite, samples, seed):
    sampled = area.law.conformance.sample(rules, random.Random(seed))
    return [*suite["cases"], *(dict(id=f"Sample {i}", **row)
                               for i, row in enumerate(islice(sampled, samples), 1))]


def run(area, rules, suite, command, samples, seed, timeout, workers=1, *, code=(), answers=None, url=None):
    adapter = area.law.conformance
    pending = getattr(adapter, "PENDING", None)
    fields = output_fields(adapter.OUTPUT)
    version = sha256((area.folder / "rules.json").read_bytes() + cases_json(suite).encode("utf-8")
                     + (b"" if pending else (area.folder / "lean/checked.json").read_bytes())).hexdigest()
    run_cases = input_set(area, rules, suite, samples, seed)
    fingerprint = sha256(cases_json([(request_json(r), r["expected"]) for r in run_cases]).encode("utf-8")).hexdigest()
    report = dict(area=area.folder.name, suite_version=version, seed=seed, published=len(suite["cases"]),
                  differential=samples, full_check=seed == DEFAULT_SEED and samples == DEFAULT_SAMPLES,
                  noncanonical_requests=sum("number_tokens" in r for r in run_cases) if answers is None else 0,
                  case_fingerprint=fingerprint, code_fingerprint=None,
                  scope=pending or SCOPE, failures=[])

    reply_schema = f"areas/{area.folder.name}/output.schema.json"
    reply_hint = f"See {reply_schema} for the required fields: {', '.join(fields)}"
    if answers is not None:
        try:
            replies, report["answers_sha256"] = read_answers(answers, run_cases)
        except ValueError as exc:
            raise ValueError(f"{answers}: {exc}. Expected a UTF-8 JSON object keyed by case ID. {reply_hint}.") from exc
        report["provenance"] = "A file of answers shows nothing about which code produced them."
        report["scope"] = "A pass means the supplied answers match the reference answers for the tested cases."

        def get_answer(row):
            if row["id"] not in replies:
                raise ReplyError("missing answer")
            reply, raw = replies[row["id"]]
            return checked_answer(reply, fields, raw)
    elif url is not None:
        endpoint = urlsplit(url)
        if endpoint.scheme not in ("http", "https") or not endpoint.hostname:
            raise ValueError("Expected an HTTP or HTTPS endpoint URL")
        report["url"] = url

        def get_answer(row):
            return post_input(url, request_json(row), fields, timeout)
    else:
        report["code_fingerprint"] = code_fingerprint(command, code)

        def get_answer(row):
            return vendor_call(command, request_json(row), fields, timeout)

    def failure(row):
        try:
            actual = get_answer(row)
            if actual == row["expected"]:
                return None
            actual = {k: v.token if isinstance(v, ReplyNumber) else v for k, v in actual.items()}
            reason = "result differs"
        except VendorError as error:
            actual, reason = error.actual, str(error)
            if isinstance(error, ReplyError) and (answers is not None or url is not None):
                reason += f". {reply_hint}"
        return dict(case=row["id"], input=row["input"], request_json=request_json(row),
                    expected=row["expected"], actual=actual, reason=reason, provision=row["provision"])

    with ThreadPoolExecutor(workers) as pool:
        report["failures"] = [f for f in pool.map(failure, run_cases) if f]
    return report


def summary(report):
    failures = report["failures"]
    check = ("Full published check." if report["full_check"] else
             f"Not the full published check: {report['differential']} generated inputs with seed {report['seed']}. "
             f"The full check uses {DEFAULT_SAMPLES} with seed {DEFAULT_SEED}. Use this run for testing only.")
    lines = [f"{'FAIL' if failures else 'PASS'} {report['area']}: {report['published']} published cases, "
             f"{report['differential']} extra inputs, {len(failures)} failed (seed {report['seed']})",
             check,
             f"{report['noncanonical_requests']} requests with non-canonical number spellings sent.",
             "Case set fingerprint (SHA-256): " + report["case_fingerprint"]]
    if "answers_sha256" in report:
        lines.extend([report["provenance"], "Answers file SHA-256: " + report["answers_sha256"]])
    if "url" in report:
        lines.append("Supplier URL: " + report["url"])
    if report["code_fingerprint"] is None:
        lines.append("No code fingerprint was recorded.")
    else:
        lines.append(f"This result applies to the code with fingerprint {report['code_fingerprint']}.")
    if failures:
        f = failures[0]
        reason = f["reason"]
        lines.append(f"First failure, case {f['case']}: {f['request_json']}\n"
                     f"Expected {json.dumps(f['expected'])}, actual {json.dumps(f['actual'])}. "
                     f"{reason[:1].upper()}{reason[1:]}. {f['provision']}")
    return "\n".join(lines)


def write_report(path, report):
    data = cases_json(report)
    slot = "<!-- supplier results -->"
    html = document("Conformance report", slot, escape(report["scope"]), {},
                    description=report["scope"].split(". ")[0] + ".")
    body = "<pre>" + escape(summary(report)) + "</pre>"
    if report["failures"]:
        keys = ("case", "request_json", "expected", "actual", "reason", "provision")
        body += table(("Case", "Input", "Expected", "Actual", "Reason", "Provision"),
                      ([f[key] for key in keys] for f in report["failures"]))
    html = html.replace(slot, body)
    path.with_suffix(".json").write_text(data, encoding="utf-8")
    path.with_suffix(".html").write_text(html, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("area", help="rule area, e.g. personal_allowance or sdlt")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--export-inputs", type=Path, metavar="FILE",
                      help="write all selected inputs to FILE (.json for id/input objects, .csv for rows) and exit")
    mode.add_argument("--answers", type=Path, metavar="FILE",
                      help="read a UTF-8 JSON object with one entry per exported case ID. "
                           "Each value is a reply object matching areas/<area>/output.schema.json")
    mode.add_argument("--url", metavar="URL",
                      help="POST one UTF-8 application/json object matching areas/<area>/input.schema.json "
                           "per case to an HTTP(S) URL. Return one JSON object matching areas/<area>/output.schema.json")
    mode.add_argument("--cmd", metavar="COMMAND",
                      help="run this quoted command per input, passing JSON on stdin and reading one JSON reply on stdout")
    parser.add_argument("--code", type=Path, metavar="PATH", action="append",
                        help="fingerprint a supplier file or directory used by --cmd (repeatable)")
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES, metavar="COUNT",
                        help="number of generated inputs to add to the published cases (default %(default)s)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, metavar="INTEGER",
                        help="seed for repeatable generated inputs (default %(default)s)")
    parser.add_argument("--timeout", type=float, default=5, metavar="SECONDS",
                        help="time limit for each command or HTTP call (default %(default)s seconds)")
    parser.add_argument("--report", type=Path, metavar="FILE",
                        help="write JSON and HTML reports with this file stem (default <area>-conformance.json)")
    args = parser.parse_args()
    if args.samples < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("samples must be non-negative and timeout must be positive and finite")
    try:
        if args.code and args.cmd is None:
            parser.error("--code requires --cmd")
        command = shlex.split(args.cmd) if args.cmd is not None else None
        if command == []:
            parser.error("empty vendor command")
        area, rules, suite = load_inputs(args.area)
        if args.export_inputs:
            cases = input_set(area, rules, suite, args.samples, args.seed)
            write_inputs(args.export_inputs, cases)
            print(f"Wrote {len(cases)} inputs to {args.export_inputs}")
            return 0
        report = run(area, rules, suite, command, args.samples, args.seed,
                     args.timeout, code=args.code, answers=args.answers, url=args.url)
        write_report(args.report or Path(f"{area.folder.name}-conformance.json"), report)
        print(summary(report))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Conformance check failed: {exc}\n")
    return int(bool(report["failures"]))


if __name__ == "__main__":
    sys.exit(main())
