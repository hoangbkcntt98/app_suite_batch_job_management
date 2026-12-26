import argparse
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_all_word_creator_jobs as job


def cli_args(**overrides):
    values = {
        "duration": None,
        "fps": None,
        "fixed_fps": None,
        "step": None,
        "limit": None,
        "anki_schema": None,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class CreateAllWordCreatorJobsTest(unittest.TestCase):
    def test_options_come_from_config_when_cli_is_empty(self):
        config = {
            "job_config": {
                job.JOB_ID: {
                    "duration": 12.5,
                    "fps": 30,
                    "fixed_fps": True,
                    "step": 3,
                    "limit": 5,
                    "schema": "custom_schema",
                }
            }
        }
        self.assertEqual(
            job.resolve_options(cli_args(), config),
            {
                "duration": 12.5,
                "fps": 30,
                "fixed_fps": True,
                "step": 3,
                "limit": 5,
                "anki_schema": "custom_schema",
            },
        )

    def test_cli_options_override_config(self):
        config = {
            "job_config": {
                job.JOB_ID: {
                    "duration": 12,
                    "fps": 30,
                    "fixed_fps": True,
                    "step": 3,
                    "schema": "config_schema",
                }
            }
        }
        options = job.resolve_options(
            cli_args(
                duration=8,
                fps=24,
                fixed_fps=False,
                step=2,
                limit=1,
                anki_schema="cli_schema",
            ),
            config,
        )
        self.assertEqual(options["duration"], 8)
        self.assertEqual(options["fps"], 24)
        self.assertFalse(options["fixed_fps"])
        self.assertEqual(options["step"], 2)
        self.assertEqual(options["limit"], 1)
        self.assertEqual(options["anki_schema"], "cli_schema")

    def test_limit_must_be_positive(self):
        config = {"job_config": {job.JOB_ID: {}}}
        for limit in (0, -1):
            with self.subTest(limit=limit), self.assertRaisesRegex(
                ValueError, "limit must be a positive integer"
            ):
                job.resolve_options(cli_args(limit=limit), config)

    def test_source_query_uses_validated_dynamic_schema(self):
        database = MagicMock()
        database.__enter__.return_value = database
        database.execute.return_value.fetchall.return_value = [{"source": "生"}]
        config = {"database": {"host": "localhost", "dbname": "app_suite_db"}}
        with (
            patch.object(job.psycopg, "connect", return_value=database) as connect,
            patch.dict(os.environ, {"DATABASE_URL": "", "VIDEO_ANKI_DATABASE_URL": ""}),
        ):
            sources = job.get_anki_sources(config, "custom_schema")
        connect_options = connect.call_args.kwargs
        self.assertEqual(connect_options["dbname"], "app_suite_db")
        query = database.execute.call_args.args[0]
        self.assertEqual(sources, ["生"])
        self.assertIn('FROM "custom_schema".anki_kanji', query)
        self.assertIn('FROM "custom_schema".anki_videos', query)
        self.assertNotIn("public.anki_", query)
        with self.assertRaises(ValueError):
            job.get_anki_sources(config, "public; DROP TABLE anki_kanji")

    def test_child_receives_resolved_config_and_options(self):
        command = job.build_child_command(
            "/tmp/parent-config.json",
            "生",
            {
                "duration": 12.5,
                "fps": 30,
                "fixed_fps": True,
                "step": 3,
                "anki_schema": "custom_schema",
            },
        )
        self.assertIn("/tmp/parent-config.json", command)
        self.assertEqual(command[command.index("--duration") + 1], "12.5")
        self.assertEqual(command[command.index("--fps") + 1], "30")
        self.assertEqual(command[command.index("--anki-schema") + 1], "custom_schema")
        self.assertIn("--fixed-fps", command)


if __name__ == "__main__":
    unittest.main()
