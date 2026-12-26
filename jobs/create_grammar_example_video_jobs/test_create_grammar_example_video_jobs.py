import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_grammar_example_video_jobs as job_module


def script():
    return {
        "scene_context": "A quiet station.",
        "character_description": "One traveler.",
        "video_prompt": "One continuous 20-second anime scene.",
        "dialogue": "例文です。",
        "subtitle": "例文です。",
    }


class GrammarExampleVideoJobTest(unittest.TestCase):
    def test_parse_script_requires_single_video_prompt(self):
        response = {
            "choices": [
                {"message": {"content": json.dumps(script(), ensure_ascii=False)}}
            ]
        }
        parsed = job_module._parse_script(response, "例文です。")
        self.assertEqual(parsed["video_prompt"], script()["video_prompt"])
        self.assertNotIn("video_prompt_1", parsed)
        self.assertNotIn("video_prompt_2", parsed)

    def test_make_video_sends_one_twenty_second_request(self):
        job = job_module.GrammarExampleVideoJob.__new__(job_module.GrammarExampleVideoJob)
        job.config = {"ai": {"video": {"request_options": {"duration": 10}}}}
        job.max_retries = 1
        job.logger = MagicMock()
        job.set_progress = MagicMock()
        job._video_config = MagicMock(return_value=job.config)

        with tempfile.TemporaryDirectory() as temp_name:
            output = Path(temp_name) / "video.mp4"
            with patch.object(job_module, "text_to_video") as text_to_video:
                text_to_video.side_effect = lambda *args, **kwargs: output.write_bytes(b"video")
                job._make_video(script(), output)

        self.assertEqual(text_to_video.call_count, 1)
        options = text_to_video.call_args.kwargs["options"]
        self.assertEqual(options["duration"], 20)
        self.assertEqual(options["aspect_ratio"], "9:16")
        prompt = text_to_video.call_args.args[0]
        self.assertIn("One single continuous video, exactly 20 seconds", prompt)
        self.assertIn(script()["video_prompt"], prompt)

    def test_normalize_and_final_render_use_single_twenty_second_video(self):
        job = job_module.GrammarExampleVideoJob.__new__(job_module.GrammarExampleVideoJob)
        job.ffmpeg = "ffmpeg"
        job.logger = MagicMock()
        job.current_example_id = 1

        with patch.object(job_module.subprocess, "run") as run:
            job._normalize_video(Path("raw.mp4"), Path("normalized.mp4"))
        normalize_command = run.call_args.args[0]
        self.assertTrue(any("trim=duration=20" in part for part in normalize_command))
        self.assertEqual(normalize_command[normalize_command.index("-t") + 1], "20")

        with tempfile.TemporaryDirectory() as temp_name:
            destination = Path(temp_name) / "final.mp4"
            with patch.object(job_module.subprocess, "run") as run:
                job._render_final(
                    script(), Path("normalized.mp4"), Path("audio.mp3"), destination
                )
        self.assertEqual(run.call_count, 1)
        render_command = run.call_args.args[0]
        self.assertNotIn("concat", render_command)
        self.assertIn("normalized.mp4", render_command)
        self.assertEqual(render_command[render_command.index("-t") + 1], "20")


if __name__ == "__main__":
    unittest.main()
