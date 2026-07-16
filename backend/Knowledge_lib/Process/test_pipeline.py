from pathlib import Path
import json
import sys
import tempfile
import unittest


PROCESS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROCESS_DIR))

from build_knowledge_base import (  # noqa: E402
    aliases_for,
    build,
    cave_ids_for,
    detail_rag_for,
    normalize_title,
    parse_entries,
    related_entries_for,
)
from schemas import DictionaryEntry  # noqa: E402
from validate_output import validate  # noqa: E402


class PipelineTest(unittest.TestCase):
    def test_normalize_title_removes_pinyin_and_spaces(self):
        self.assertEqual(normalize_title("第 38 窟(dì 38 kū)"), "第38窟")
        self.assertEqual(normalize_title("第 38-1窟(dì 38-1 kū)"), "第38-1窟")

    def test_parse_real_dictionary_categories_and_cave_38(self):
        source = PROCESS_DIR.parent / "云冈石窟辞典.md"
        entries = parse_entries(source)
        categories = {entry.category for entry in entries}
        self.assertEqual(len(categories), 15)
        cave_38 = [entry for entry in entries if entry.title == "第38窟"]
        self.assertEqual(len(cave_38), 1)
        self.assertIn("北壁主像为圆拱二佛并坐龛", cave_38[0].text)

    def test_retrieval_metadata_is_derived_from_entry(self):
        text = "又名“释迦佛洞”、“如来殿”。西邻第39-1窟，见“吴天恩造像碑”条。"
        self.assertEqual(cave_ids_for("第38窟", text), ["第38窟", "第39-1窟"])
        self.assertEqual(
            aliases_for("第38窟", text, True),
            ["释迦佛洞", "如来殿", "38窟", "第三十八窟"],
        )
        self.assertEqual(related_entries_for(text), ["吴天恩造像碑"])

    def test_detail_rag_status_uses_cave_38_as_available_system(self):
        self.assertEqual(detail_rag_for("第38窟").status, "available")
        self.assertEqual(detail_rag_for("第38-1窟").name, "第38窟空间级RAG系统")
        self.assertEqual(detail_rag_for("第39窟").status, "planned")

    def test_build_writes_and_validates_only_one_entry_table(self):
        source = PROCESS_DIR.parent / "云冈石窟辞典.md"
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory)
            for obsolete in ("evidence_spatial.jsonl", "manifest.json"):
                (output / obsolete).write_text("obsolete", encoding="utf-8")

            result = build(source, output)
            self.assertEqual(result["entries"], 2444)
            self.assertEqual(sorted(path.name for path in output.iterdir()), ["dictionary_entries.jsonl"])
            self.assertEqual(validate(output)["status"], "ok")

            first_row = json.loads((output / "dictionary_entries.jsonl").read_text(encoding="utf-8").splitlines()[0])
            DictionaryEntry.model_validate(first_row)
            self.assertNotIn("entry_title_raw", first_row)
            self.assertNotIn("entry_type", first_row)
            self.assertNotIn("source_page", first_row)


if __name__ == "__main__":
    unittest.main()
