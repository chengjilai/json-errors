# json-errors

A JSON parser with **precise error positions and recovery**, in pure
stdlib Python.

Python's `json` reports one error at a time, with a message that names
the token but not the fix. This parser is built for diagnostics instead:

* the lexer reports bad tokens (unterminated strings, invalid escapes,
  malformed numbers, illegal characters) and skips them;
* the parser recovers with panic mode (skip to the next `,` `}` `]`, or
  insert the missing `,`/`:`) so **one pass reports many errors**;
* every error carries `(line, col, span)`; `render_errors` prints
  compiler-style diagnostics — the source line and a caret at the exact
  column of the problem.

```
$ json-errors examples/broken.json
error: expected a JSON value, found identifier 'tru'
    4 |   "debug": tru,
      |           ^^^
error: expected a JSON value, found ','
    5 |   "retries": ,
      |             ^
error: expected ',' between array elements, found string 'deploy'
    6 |   "labels": ["build", "test" "deploy"],
      |                        ^^^^^^^^^^^^^^^^
error: invalid escape sequence '\q'
    7 |   "greeting": "hello\qworld",
      |               ^^
error: trailing comma before '}'
    8 |   "timeout": 30,
      |               ^
```

## Usage

CLI:

```sh
json-errors file.json            # report every error; exit 1 if any
json-errors --dump file.json     # ... plus the recovered (partial) tree
json-errors --tokens file.json   # dump the token stream
```

Library:

```python
from json_errors import loads, parse, render_errors

tree, errors = parse(text)  # never raises
if errors:
    print(render_errors(errors, text))
    # or: raise JSONError via loads()

value = loads(text)  # raises JSONError on any error
```

`JSONError` is a `ValueError` (like `json.JSONDecodeError`), so existing
`except ValueError` code keeps working. It carries `errors` (the raw
`(message, line, col, span)` list) and `text`, and its `str()` is the
rendered report.

## Project layout

- `json_errors/parser.py` — lexer, recursive-descent parser with
  panic-mode recovery, `parse`/`loads`/`render_errors`/`dump_tokens`
- `json_errors/cli.py` — the command-line front end
- `examples/` — `valid.json` and `broken.json` (five different mistakes)
- `tests/` — 7 tests: valid input, missing commas, bad values, truncated
  input, error positions, the CLI

## Verifying

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
ruff check .
ty check json_errors
```

## License

Apache-2.0. SPDX headers in every source file.
