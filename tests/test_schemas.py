import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"


class SchemaTests(unittest.TestCase):
    def test_all_schema_files_are_valid_json_objects(self):
        files = sorted(SCHEMA_DIR.glob("*.schema.json"))
        self.assertGreaterEqual(len(files), 3)
        for path in files:
            with self.subTest(schema=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(data["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertEqual(data["type"], "object")
                self.assertIn("properties", data)
                self.assertIn("required", data)


if __name__ == "__main__":
    unittest.main()
