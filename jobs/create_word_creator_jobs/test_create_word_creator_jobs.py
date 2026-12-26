import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from create_word_creator_jobs import WordCreatorJob


class WordCreatorJobTest(unittest.TestCase):
    def test_anki_video_upsert_binds_values_and_table(self):
        job = WordCreatorJob.__new__(WordCreatorJob)
        job.args = SimpleNamespace()
        job.schema_sql = '"app_suite"'
        job.anki_schema = '"app_suite"'
        job.duration = 15
        job.database = MagicMock()
        job.anki_database = MagicMock()
        job.create_answers = MagicMock(return_value=(["a", "b", "c", "d"], 0))
        job.render_html = MagicMock(return_value=Path("/tmp/word.html"))
        job.render_video = MagicMock(return_value=50)

        main_cursor = job.database.cursor.return_value.__enter__.return_value
        anki_cursor = job.anki_database.cursor.return_value.__enter__.return_value
        anki_cursor.rowcount = 0

        with tempfile.TemporaryDirectory() as output_root:
            job.output_root = Path(output_root)
            relative_path = job.generate_one(
                {"anki_note_id": 123, "source": "乏", "vocabulary": "乏しい"}
            )

        update = anki_cursor.execute.call_args_list[0]
        self.assertIn("SET video_path = %s", update.args[0])
        self.assertIn("WHERE anki_note_id = %s", update.args[0])
        self.assertEqual(update.args[1], (relative_path, 123))
        insert = anki_cursor.execute.call_args_list[1]
        self.assertIn("(anki_note_id, anki_table, video_path)", insert.args[0])
        self.assertIn("VALUES (%s, 'anki_kanji', %s)", insert.args[0])
        self.assertEqual(insert.args[1], (123, relative_path))


if __name__ == "__main__":
    unittest.main()
