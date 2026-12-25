import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mk_edb_validation_claim_audit.audit import (  # noqa: E402
    NEGATIVE_ID,
    POSITIVE_ID,
    audit_path,
    main,
)

ROOT = Path(__file__).resolve().parents[1]


def write(root, name, text):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class AuditTests(unittest.TestCase):
    def test_self_audit_clean(self):
        findings, scanned = audit_path(ROOT)
        self.assertEqual(findings, [])
        self.assertGreater(scanned["python"], 0)

    def test_positive_claim_without_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "This library validates North Macedonia EDB numbers.\n")
            write(tmp, "app.py", "x = 1\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [POSITIVE_ID])
            self.assertEqual(findings[0]["severity"], "high")

    def test_negative_claim_with_production_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "It does not validate North Macedonia EDB numbers.\n")
            write(tmp, "app.py",
                  "from stdnum.mk import edb\n\ndef f(n):\n    return edb.validate(n)\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [NEGATIVE_ID])
            self.assertEqual(findings[0]["severity"], "high")

    def test_alias_import_evidence_and_test_only_medium(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "No North Macedonia EDB validation is provided.\n")
            write(tmp, "tests/test_x.py",
                  "from stdnum.mk.edb import is_valid as check_it\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [NEGATIVE_ID])
            self.assertEqual(findings[0]["severity"], "medium")

    def test_generic_function_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "Supports North Macedonia EDB validation.\n")
            write(tmp, "app.py", "def validate_mk_edb(n):\n    return True\n")
            findings, _ = audit_path(tmp)
            self.assertEqual(findings, [])

    def test_negative_modules_and_bare_subjects(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md",
                  "This validates EDB and tax number values.\n"
                  "It validates North Macedonia EDB numbers.\n")
            write(tmp, "app.py",
                  "from stdnum.me.pib import validate as pib_validate\n"
                  "from stdnum.md.idno import validate as idno_validate\n"
                  "from stdnum.luhn import validate as luhn_validate\n"
                  "from stdnum.vatin import validate as vatin_validate\n"
                  "from stdnum.mk.edb import compact, format, calc_check_digit\n")
            findings, _ = audit_path(tmp)
            self.assertEqual([f["id"] for f in findings], [POSITIVE_ID])
            self.assertEqual(findings[0]["line"], 2)

    def test_fenced_block_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md",
                  "Example:\n\n```\nvalidates North Macedonia EDB\n```\n")
            findings, _ = audit_path(tmp)
            self.assertEqual(findings, [])

    def test_cli_exit_json_ignore_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "README.md", "North Macedonia EDB validation is supported.\n")
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["audit", tmp, "--json", "--verbose"])
            self.assertEqual(code, 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["findings"][0]["id"], POSITIVE_ID)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(["audit", tmp, "--ignore", POSITIVE_ID]), 0)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["audit", str(Path(tmp) / "missing")]), 2)
                self.assertEqual(main([]), 2)
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    main(["--version"])
            self.assertEqual(ctx.exception.code, 0)


class StdnumFactsTests(unittest.TestCase):
    def test_live_stdnum_mk_edb_facts(self):
        try:
            from stdnum.mk import edb
        except ImportError:
            self.skipTest("python-stdnum not installed")
        from stdnum.exceptions import (
            InvalidChecksum,
            InvalidFormat,
            InvalidLength,
        )
        for number, expected in (("4030000375897", "4030000375897"),
                                 ("MK4057009501106", "4057009501106"),
                                 ("0000000000000", "0000000000000")):
            self.assertEqual(edb.validate(number), expected)
            self.assertTrue(edb.is_valid(number))
        self.assertEqual(edb.compact(" мк ４０３-００００３７５８９７ "), "4030000375897")
        for text in ("abc", "403_000", "403.000", "403\t000"):
            self.assertEqual(edb.format(text), edb.compact(text))
        self.assertEqual(edb.format("abc"), "ABC")
        self.assertEqual(edb.calc_check_digit(""), "0")
        self.assertEqual(edb.calc_check_digit("403000037589"), "7")
        self.assertEqual(edb.calc_check_digit("403000037589x"), "7")
        with self.assertRaises(ValueError):
            edb.calc_check_digit("a")
        with self.assertRaises(InvalidChecksum):
            edb.validate("4030000375890")
        with self.assertRaises(InvalidFormat):
            edb.validate("403000037589a")
        for bad in ("", "12a", "403_0000375897", "403.0000375897",
                    "403\t0000375897", "MKMK4030000375897"):
            with self.assertRaises(InvalidLength, msg=bad):
                edb.validate(bad)
        for name in ("compact", "calc_check_digit", "validate", "is_valid", "format"):
            self.assertTrue(hasattr(edb, name), name)
        for absent in ("checksum", "calc_check_digits", "info", "split",
                       "mask", "get_type", "convert", "to_vat"):
            self.assertFalse(hasattr(edb, absent), absent)



if __name__ == "__main__":
    unittest.main()
