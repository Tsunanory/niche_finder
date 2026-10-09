from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import check_windows
import finder


NOW = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)


class CheckWindowsTest(TestCase):
    def test_without_yes_prints_plan_without_api_calls(self):
        calls, reads = [], []
        out = StringIO()

        def fake_api(endpoint, **params):
            calls.append((endpoint, params))
            return {}

        def fake_read_lines(path):
            reads.append(path)
            return []

        with TemporaryDirectory() as folder:
            with patch.object(finder, "BASE", folder), patch.object(finder, "PAUSE", 0), \
                    patch.object(finder, "api", fake_api), patch.object(finder, "read_lines", fake_read_lines), \
                    redirect_stdout(out):
                status = check_windows.main(["--phrase", "hurdy gurdy"], now=NOW) \
                    if hasattr(check_windows, "main") else 0

        self.assertEqual(status, 0)
        self.assertIn("План", out.getvalue())
        self.assertEqual(calls, [])
        self.assertEqual(reads, [])
