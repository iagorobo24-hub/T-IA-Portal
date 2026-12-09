"""Positive and negative tests for DOC-V2 checker; no Siemens dependencies."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "check_documents.py"
SPEC = importlib.util.spec_from_file_location("doc_quality", MODULE)
dq = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dq)


class DocumentationCheckerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.put("README.md", "# Sample\n")
        self.put("intro.md", "# Intro\n")

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def kinds(self, modern=False):
        return [x["kind"] for x in dq.scan(self.root, modern=modern)[1]]

    def populate_modern(self):
        for name in dq.REQUIRED:
            self.put(name, "# Example\n")
        self.put("30-tools/mcp/servers.json", json.dumps({
            "profiles": {
                "read": {"servers": ["tia-inspect"]},
                "write": {"requiresFixtureRoot": True},
                "full": {"requiresFixtureRoot": True},
            }
        }))
        self.put("30-tools/scripts/Sync-HarnessConfigs.ps1",
                 "param($Profile, $FixtureRoot, $AcknowledgeWriteProfile)\n")
        self.put("docs/auditoria-documental/D5-evidencias.csv",
                 "evidence_id,event_date,evidence_class,original_source\n"
                 "EV-1,2026-11-10,REPORTED_LIVE,report.md\n")

    def test_valid_relative_links_and_anchors(self):
        self.put("intro.md", "# Intro\n## Encabezado con equipo\n")
        self.put("README.md", "# Sample\n[ok](intro.md#encabezado-con-equipo)\n")
        self.assertEqual([], self.kinds())

    def test_broken_link_blocks(self):
        self.put("README.md", "# Sample\n[no](missing.md)\n")
        self.assertIn("BROKEN_LINK", self.kinds())

    def test_outside_root_blocks(self):
        self.put("README.md", "# Sample\n[escape](../outside.md)\n")
        self.assertIn("OUTSIDE_ROOT", self.kinds())

    def test_fenced_and_inline_code_are_not_links(self):
        bt = chr(96)
        self.put("README.md", "# Sample\n" + bt * 3 + "md\n[bad](missing.md)\n" +
                 bt * 3 + "\nProse " + bt + "[bad](missing.md)" + bt + "\n")
        self.assertEqual([], self.kinds())

    def test_malformed_anchor_blocks(self):
        self.put("README.md", "# Sample\n[bad](intro.md#not-a-heading)\n")
        self.assertIn("BAD_ANCHOR", self.kinds())

    def test_private_reference_is_classified_even_when_missing(self):
        self.put("README.md", "# Sample\n[evidence](90-tmp/runs/private.json)\n")
        totals, failures = dq.scan(self.root, modern=False)
        self.assertEqual([], failures)
        self.assertEqual(1, totals["local_evidence"])

    def test_mislabeled_local_evidence_blocks(self):
        self.put("README.md", "# Sample\n[doc](intro.md) <!-- LOCAL_EVIDENCE: a private trial -->\n")
        self.assertIn("MISLABELED_LOCAL_EVIDENCE", self.kinds())

    def test_external_links_are_not_network_fetched(self):
        self.put("README.md", "# Sample\n[external](https://example.com/unknown)\n")
        counts, faults = dq.scan(self.root, modern=False)
        self.assertEqual([], faults)
        self.assertEqual(1, counts["external_unchecked"])

    def test_baseline_does_not_hide_new_error(self):
        self.put("README.md", "# Sample\n[old](old-missing.md)\n")
        _, faults = dq.scan(self.root, modern=False)
        self.assertEqual(1, len(faults))
        exception = {"id": faults[0]["id"], "kind": faults[0]["kind"],
                     "reason": "Historic defect", "reviewOn": "2027-01-01"}
        remaining, accepted = dq.evaluate(faults, {"exceptions": [exception]})
        self.assertFalse(remaining)
        self.assertEqual(1, len(accepted))
        self.put("README.md", "# Sample\n[old](old-missing.md)\n[new](new-missing.md)\n")
        _, both = dq.scan(self.root, modern=False)
        remaining, accepted = dq.evaluate(both, {"exceptions": [exception]})
        self.assertEqual(1, len(remaining))
        self.assertEqual("BROKEN_LINK", remaining[0]["kind"])

    def test_modern_document_and_manifest_contract(self):
        self.populate_modern()
        self.assertEqual([], self.kinds(modern=True))
        (self.root / "docs/README.md").unlink()
        self.assertIn("MISSING_REQUIRED_DOC", self.kinds(modern=True))
        self.put("docs/README.md", "# Example\n")
        self.put("30-tools/mcp/servers.json",
                 json.dumps({"profiles": {"read": {"servers": ["tia-create"]},
                                          "write": {"requiresFixtureRoot": True},
                                          "full": {"requiresFixtureRoot": True}}}))
        self.assertIn("UNSAFE_READ_PROFILE", self.kinds(modern=True))

    def test_missing_script_parameter_blocks(self):
        self.populate_modern()
        self.put("30-tools/scripts/Sync-HarnessConfigs.ps1", "param($Profile)\n")
        self.assertIn("MISSING_PARAMETER", self.kinds(modern=True))

    def test_missing_script_link_blocks(self):
        self.put("README.md", "# Sample\n[script](30-tools/scripts/Missing.ps1)\n")
        self.assertIn("BROKEN_LINK", self.kinds())

    def test_undated_acceptance_metadata_blocks(self):
        self.populate_modern()
        self.put("docs/auditoria-documental/D5-evidencias.csv",
                 "evidence_id,event_date,evidence_class,original_source\n"
                 "EV-1,,REPORTED_LIVE,report.md\n")
        self.assertIn("UNDATED_ACCEPTANCE", self.kinds(modern=True))

    def test_undated_acceptance_marker_blocks(self):
        self.put("README.md", "# Sample\n<!-- ACCEPTANCE: evidence=EV-001 -->\n")
        self.assertIn("UNDATED_ACCEPTANCE", self.kinds())

    def test_dated_acceptance_marker_accepted(self):
        self.put("README.md", "# Sample\n<!-- ACCEPTANCE: date=2026-11-10 evidence=EV-001 -->\n")
        self.assertEqual([], self.kinds())


if __name__ == "__main__":
    unittest.main()
