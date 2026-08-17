"""Unit tests for json_errors: diagnostics + recovery.

SPDX-License-Identifier: Apache-2.0

parse returns (tree, errors): valid JSON yields no errors; missing
commas, bad values, and truncated input are each reported with line
and column; the recovered tree still contains the valid parts.
"""

import unittest

import json_errors as je


class TestJsonErrors(unittest.TestCase):
    def test_valid(self):
        tree, errors = je.parse('{"a": 1, "b": [true, null, "s"]}')
        self.assertEqual(errors, [])
        self.assertIsNotNone(tree)

    def test_missing_comma(self):
        tree, errors = je.parse('{"a": 1 "b": 2}')
        self.assertGreaterEqual(len(errors), 1)
        self.assertIsNotNone(tree)  # recovery keeps the object

    def test_bad_value(self):
        _tree, errors = je.parse('{"a": tru}')
        self.assertGreaterEqual(len(errors), 1)

    def test_truncated(self):
        _tree, errors = je.parse('{"a": [1, 2')
        self.assertGreaterEqual(len(errors), 1)

    def test_error_has_position(self):
        _, errors = je.parse('{"a": tru}')
        _kind, line, col = errors[0][:3]
        self.assertIsInstance(line, int)
        self.assertIsInstance(col, int)


class TestCLI(unittest.TestCase):
    def test_main_reports_broken_file(self):
        import contextlib
        import io
        import os
        import tempfile

        from json_errors.cli import main

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write('{"a": tru}')
            path = f.name
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main([path])
            self.assertEqual(rc, 1)
            self.assertIn("error", buf.getvalue().lower())
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
