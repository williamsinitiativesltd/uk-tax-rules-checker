# UK tax rules checker

Check tax software against published test cases for two UK tax rules: the
income tax personal allowance (Income Tax Act 2007 s35) and the standard
residential rates of Stamp Duty Land Tax. Every expected answer cites the
provision it rests on.

This is a prototype by Williams Initiatives Ltd. It is not HMRC software and
not tax advice, and the cases have not yet been reviewed by a tax professional.

## How it fits together

```mermaid
flowchart TD
  P["Your program<br/>(any language)"]
  C["conformance.py<br/>the checker"]
  K["Published cases<br/>each with its provision"]
  G["2,000 generated inputs<br/>fixed seed"]
  R["Python calculator<br/>reads the dated rule data"]
  L["Lean proof model<br/>proofs checked by Lean"]
  O["Report<br/>out.json and out.html"]
  K --> C
  G --> C
  R -- "expected answers<br/>for generated inputs" --> C
  C -- "one JSON request<br/>per input" --> P
  P -- "one JSON reply" --> C
  C --> O
  L -. "compiled and run through<br/>this checker: same answers" .-> R
```

Each rule lives in its own folder under `areas/`, and everything else is shared:

```mermaid
flowchart TD
  D["rules.json<br/>dated figures, each with a citation"]
  PY["calculator.py"]
  TS["calculator.ts"]
  CS["cases.json<br/>with input and output schemas"]
  LN["lean/<br/>proof model and proofs"]
  EX["examples/<br/>correct.py and buggy.py"]
  D --> PY
  D --> TS
  PY --> CS
  LN -. "agrees on every<br/>input tried" .-> PY
  EX -. "try the checker" .-> CS
```

## What is here

Shared:

- `conformance.py`: the checker. It runs your software on every published case
  and on generated inputs, many at or one pound either side of a band boundary,
  and reports each difference with its provision.
- `ts/`: the shared TypeScript code (exact decimals, the in-page calculator and
  a runner for the TypeScript calculators).
- The other Python files support the checker and its report.

For each rule, in `areas/<rule>/`:

- `rules.json`: the dated rule data.
- `calculator.py` and `calculator.ts`: the reference calculators, which agree.
- `cases.json`, `input.schema.json`, `output.schema.json`: the published cases
  and the request and reply formats.
- `lean/`: the proof model, its proofs, the record of their check, and a small
  program that runs the model on one JSON request.
- `examples/`: a correct example program and one with a deliberate mistake.

See LICENSE: MIT for the code, the Open Government Licence for the rule data
and cases.

## Run it

Keep the directory layout. From this directory, use Python 3.10 or later with
its standard library. That is all the checker needs. Lean is optional.
Try both correct programs:

```sh
python3 -I conformance.py personal_allowance --cmd "python3 -I areas/personal_allowance/examples/correct.py" --code areas/personal_allowance/examples/correct.py --samples 12 --report pa.json
python3 -I conformance.py sdlt --cmd "python3 -I areas/sdlt/examples/correct.py" --code areas/sdlt/examples/correct.py --samples 12 --report sdlt.json
```

`--samples 12` keeps this first try quick: it adds 12 generated inputs to the
published cases, and the checker says it is not the full published check.
Replace both occurrences of `correct.py` with `buggy.py` to see a failure.

For your own program, pass its command to `--cmd` and the files that do the
calculation to `--code`, and leave out `--samples` and `--seed`. That runs the
full published check: every published case and 2,000 generated inputs chosen
by the published seed, so every supplier is checked on the same inputs. The
checker prints "Full published check." and the report records
`"full_check": true`. With `--code`, the report also records a SHA-256 fingerprint
of the selected files' relative paths, sizes and contents, so it says exactly
which code passed. The checker sends one JSON request per process and expects
one JSON reply. A pass exits 0. A mismatch exits 1 and appears in both the
JSON report and the HTML report beside it.

The SDLT command and HTTP checks also send prices with trailing fractional zeros (`234567.000`),
as negative zero (`-0.0`) and in exponent notation (`25000001e-2`), each an exact number of pence.
Allowance requests use JSON integers for the year and income.

With the correct example programs, the full personal allowance check takes
about 40 seconds on a laptop. The full SDLT check takes about 45 seconds on a laptop.

Use `--report <name>.json` to keep `<name>.json` and `<name>.html` in the
chosen directory. The defaults are `<area>-conformance.json` and
`<area>-conformance.html`. Each report also fingerprints the inputs and expected
replies in run order so you can tell whether two checks used the same cases.

Two other ways to connect:

- `--url URL` sends each input as JSON to your web service.
  The checker sends one HTTP POST per case as UTF-8 `application/json`.
  For SDLT-001 it sends `{"effective_date": "2014-12-03", "price_pounds": 124999}`.
  The service replies with `{"tax_pounds": 0}`.
- `--export-inputs inputs.json` writes every input for a seed, and
  `--answers answers.json` compares your answers. A file of answers shows
  nothing about which code produced it, and the report says so.
  Read each exported `id` and `input`. Write one UTF-8 JSON object keyed by
  every exported ID, with the reply as its value. For SDLT-001 alone the entry
  looks like `{"SDLT-001": {"tax_pounds": 0}}`.

See `areas/<area>/input.schema.json` for each input and
`areas/<area>/output.schema.json` for each reply. The checker accepts whole
numbers such as `0.0` as integers in replies. It refuses fractions.

Use the same area, `--samples` and `--seed` for both commands:

```sh
python3 -I conformance.py sdlt --export-inputs inputs.json --samples 12 --seed 42
# Run your software on inputs.json to produce answers.json.
python3 -I conformance.py sdlt --answers answers.json --samples 12 --seed 42
```

## Recheck the proofs

To rebuild the proofs, install elan. Each area's `lean-toolchain` pins
`leanprover/lean4:v4.36.0`.

With Lake and each area's pinned Lean toolchain, this checks every proof and
builds the model program:

```sh
(cd areas/personal_allowance/lean && lake build)
(cd areas/sdlt/lean && lake build)
```

The model program reads one JSON request and replies like any supplier
program, so you can run the proof model itself through the checker:

```sh
python3 -I conformance.py personal_allowance --cmd areas/personal_allowance/lean/.lake/build/bin/model --report model.json
```

It gives the same answer as the Python calculator on every published case and
generated input.

## Fingerprint

Kit fingerprint (SHA-256): `e166d01d705c1d1d385c24900719fa11a097174709c219c393c130a082e84d2e`

The fingerprint covers every supplied file except this README, which contains
the digest. In sorted relative path order, hash each UTF-8 path with forward
slashes, a zero byte, its eight-byte big-endian file size and the file bytes.

## Rebuild the publication

Publishers can rebuild the site and kit from `hmrc-prototype/` in the source
repository with `python3 make_page.py --index <output>/`. Replace `<output>`
with the directory for the publication.
