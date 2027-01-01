import json
from pathlib import Path
import runpy
import tempfile
import unittest

SARIF = runpy.run_path(str(Path(__file__).with_name("check-sarif.py")))["sarif"]

class Gates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def report(self, severity="6.9", results=True):
        return {"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "CodeQL"}, "extensions": [
            {"rules": [{"id": "sample/rule", "properties": {"security-severity": severity}}]}]},
            "results": [{"ruleId": "sample/rule", "ruleIndex": 0, "rule": {"index": 0, "toolComponent": {"index": 0}}, "level": "warning"}] if results else []}]}

    def scan(self, doc):
        (self.folder / "result.sarif").write_text(json.dumps(doc))
        SARIF(self.folder)

    def test_sarif_empty_results(self):
        self.scan(self.report(results=False))

    def test_sarif_nonblocking_finding(self):
        self.scan(self.report())

    def test_sarif_high_warning(self):
        with self.assertRaises(ValueError):
            self.scan(self.report("7.0"))

    def test_sarif_no_report(self):
        with self.assertRaises(ValueError):
            SARIF(self.folder)

    def test_sarif_malformed(self):
        with self.assertRaises(ValueError):
            self.scan({"version": "2.1.0", "runs": []})

    def test_sarif_missing_rule(self):
        doc = self.report()
        doc["runs"][0]["results"][0]["ruleId"] = "not-analyzed"
        with self.assertRaises(ValueError):
            self.scan(doc)

    def test_sarif_failing_invocation(self):
        doc = self.report()
        doc["runs"][0]["invocations"] = [{"executionSuccessful": False}]
        with self.assertRaises(ValueError):
            self.scan(doc)

    def test_sarif_explicit_extension_cannot_be_shadowed(self):
        doc=self.report("8.1")
        tool=doc["runs"][0]["tool"]
        tool["driver"]["rules"]=[{"id":"sample/rule","properties":{"security-severity":"2.0"}}]
        tool["extensions"].append({"rules":[{"id":"sample/rule","properties":{"security-severity":"1.0"}}]})
        with self.assertRaises(ValueError):
            self.scan(doc)
        # Driver result resolves to the driver, not to a similarly named extension.
        doc["runs"][0]["results"]=[{"ruleId":"sample/rule","ruleIndex":0}]
        self.scan(doc)

    def test_sarif_strict_references(self):
        doc=self.report()
        result=doc["runs"][0]["results"][0]
        for field,bad in (("index",7),("index",-2),("id","other/rule")):
            old=result["rule"].get(field)
            result["rule"][field]=bad
            with self.assertRaises(ValueError):
                self.scan(doc)
            if old is None:
                result["rule"].pop(field)
            else:
                result["rule"][field]=old
        result["rule"]["toolComponent"]["index"]=5
        with self.assertRaises(ValueError):
            self.scan(doc)

    def test_sarif_guid_reference_and_ambiguity(self):
        doc=self.report("8.0")
        run=doc["runs"][0]
        extension=run["tool"]["extensions"][0]
        extension["guid"]="synthetic-pack-guid"
        extension["rules"][0]["guid"]="synthetic-rule-guid"
        run["results"]=[{"rule":{"guid":"synthetic-rule-guid","toolComponent":{"guid":"synthetic-pack-guid"}}}]
        with self.assertRaises(ValueError):
            self.scan(doc)
        extension["rules"][0]["properties"]["security-severity"]="6.0"
        self.scan(doc)
        run["tool"]["extensions"].append(extension)
        with self.assertRaises(ValueError):
            self.scan(doc)

    def test_sarif_error_level_even_if_pass(self):
        doc=self.report()
        result=doc["runs"][0]["results"][0]
        result["level"]="error"
        for kind in ("fail","pass","notApplicable"):
            result["kind"]=kind
            with self.assertRaises(ValueError):
                self.scan(doc)

    def test_sarif_unscored_security_result_fails(self):
        doc=self.report()
        tool=doc["runs"][0]["tool"]
        tool["driver"]["rules"]=[{"id":"other","properties":{"security-severity":"6.0"}}]
        tool["extensions"][0]["rules"][0]["properties"]={"tags":["security"]}
        with self.assertRaises(ValueError):
            self.scan(doc)

    def test_sarif_no_results_collection_fails(self):
        doc=self.report()
        del doc["runs"][0]["results"]
        with self.assertRaises(ValueError):
            self.scan(doc)

    def test_sarif_legacy_driver_and_unknown_extension(self):
        doc=self.report()
        run=doc["runs"][0]
        run["results"]=[{"ruleId":"sample/rule"}]
        with self.assertRaises(ValueError):
            self.scan(doc)
        run["tool"]["driver"]["rules"]=run["tool"]["extensions"][0]["rules"]
        self.scan(doc)


if __name__ == "__main__":
    unittest.main()
