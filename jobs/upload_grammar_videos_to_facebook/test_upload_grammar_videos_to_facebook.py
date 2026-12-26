from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

JOBS_ROOT = Path(__file__).resolve().parents[1]
JOB_ROOT = Path(__file__).resolve().parent
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))
if str(JOB_ROOT) not in sys.path:
    sys.path.insert(0, str(JOB_ROOT))

import upload_grammar_videos_to_facebook as uploader


class TestGrammarFacebookUploadJob(unittest.TestCase):
    def test_run_uploads_once_and_returns_the_record_link(self) -> None:
        job = object.__new__(uploader.GrammarFacebookUploadJob)
        job.config = {"facebook": {"page_id": "page-1"}}
        job.settings = {}
        job.logger = MagicMock()
        row = {
            "pattern_id": 7,
            "pattern": "Pattern",
            "video_path": "/tmp/grammar.mp4",
        }
        job.claim_next = MagicMock(side_effect=[row, None])
        job.generate_caption = MagicMock(return_value=("Generated caption", "ai"))
        job.upload_options = uploader.GrammarFacebookUploadJob.upload_options.__get__(job)
        job.mark_uploaded = MagicMock(
            return_value={
                "pattern_id": 7,
                "facebook_video_id": "video-7",
                "facebook_video_url": "https://www.facebook.com/page-1/videos/video-7/",
            }
        )
        job.mark_failed = MagicMock()
        facebook = MagicMock()
        facebook.upload_video.return_value = {"id": "video-7"}

        with patch.object(uploader, "FacebookTool", return_value=facebook):
            result = job.run(limit=1, retry_failed=False)

        self.assertTrue(result["success"])
        self.assertEqual(result["uploaded"][0]["pattern_id"], 7)
        self.assertEqual(
            result["uploaded"][0]["facebook_video_url"],
            "https://www.facebook.com/page-1/videos/video-7/",
        )
        facebook.upload_video.assert_called_once_with(
            "/tmp/grammar.mp4",
            title="Pattern",
            description="Generated caption",
        )
        job.claim_next.assert_called_once_with(retry_failed=False)
        job.mark_failed.assert_not_called()

    def test_caption_and_permalink_helpers(self) -> None:
        self.assertEqual(
            uploader._facebook_video_url("page-1", "video-7"),
            "https://www.facebook.com/page-1/videos/video-7/",
        )
        self.assertEqual(
            uploader._chat_text({"choices": [{"message": {"content": "Caption"}}]}),
            "Caption",
        )
        self.assertIn(
            "Pattern",
            uploader._fallback_caption({"pattern": "Pattern", "meaning_ja": "意味"}),
        )

    def test_resolve_video_path_uses_the_configured_legacy_path_mapping(self) -> None:
        job = object.__new__(uploader.GrammarFacebookUploadJob)
        job.logger = MagicMock()
        with tempfile.TemporaryDirectory() as directory:
            mounted_root = Path(directory) / "mounted"
            mapped_video = mounted_root / "20261026" / "grammar.mp4"
            mapped_video.parent.mkdir(parents=True)
            mapped_video.write_bytes(b"video")
            job.settings = {
                "video_path_mappings": {
                    "/old/grammar-output": str(mounted_root),
                }
            }
            self.assertEqual(
                job.resolve_video_path("/old/grammar-output/20261026/grammar.mp4"),
                str(mapped_video),
            )

    def test_persistence_error_does_not_mark_a_uploaded_video_as_retryable(self) -> None:
        job = object.__new__(uploader.GrammarFacebookUploadJob)
        job.config = {"facebook": {"page_id": "page-1"}}
        job.settings = {}
        job.logger = MagicMock()
        row = {
            "pattern_id": 8,
            "pattern": "Pattern",
            "video_path": "/tmp/grammar.mp4",
        }
        job.claim_next = MagicMock(side_effect=[row])
        job.generate_caption = MagicMock(return_value=("Generated caption", "ai"))
        job.upload_options = uploader.GrammarFacebookUploadJob.upload_options.__get__(job)
        job.mark_uploaded = MagicMock(side_effect=RuntimeError("database unavailable"))
        job.mark_failed = MagicMock()
        facebook = MagicMock()
        facebook.upload_video.return_value = {"id": "video-8"}

        with patch.object(uploader, "FacebookTool", return_value=facebook):
            result = job.run(limit=1, retry_failed=False)

        self.assertFalse(result["success"])
        self.assertEqual(result["failed"][0]["pattern_id"], 8)
        job.mark_failed.assert_not_called()


if __name__ == "__main__":
    unittest.main()
