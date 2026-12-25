type JobExample = { lines: string[]; hint?: string };

const crawlerLines = [
  "--manga-id", "1", "--max-chapters", "1", "--skip-title-list", "--crawl-images",
  "# --chapter-id=1", "# --reset",
];
const crawlerHint = "Chọn JSON cấu hình site trong ô Config file. Không dùng --site-key cùng --config. Chỉ bật --reset nếu muốn xóa toàn bộ dữ liệu crawler.";

const examples = new Map<string, JobExample>([
  ["jobs/create-question-banks.py", {
    lines: ["-n", "10", "-limit", "1000", "-topic", "1", "-cert", "1", "-section", "1",
      "# -ai_base_url=https://ai.example.com/v1", "# -ai_api_key=YOUR_API_KEY"],
    hint: "Nên đặt API key trong config, không lưu khóa thật vào tham số của lịch chạy.",
  }],
  ["jobs/create_all_word_creator_jobs.py", {
    lines: ["--duration", "10", "--fps", "25", "--fixed-fps", "--step", "1"],
  }],
  ["jobs/create_grammar_example_video_jobs.py", {
    lines: ["--schema", "openclaw", "--pattern-id", "42", "--example-id", "1",
      "--limit", "1", "--step", "1", "# --force"],
  }],
  ["jobs/create_grammar_video_jobs.py", {
    lines: ["--schema", "openclaw", "--pattern-id", "42", "--verbose",
      "# --force", "# --sync-example", "# --generate_content",
      '# --facebook={"description":"Grammar lesson"}', '# --youtube={"title":"Grammar lesson"}'],
    hint: "Chọn một chế độ: tạo video, --sync-example hoặc --generate_content. Chỉ bật Facebook/YouTube khi muốn đăng video.",
  }],
  ["jobs/create_word_creator_jobs.py", {
    lines: ["--source", "生", "--duration", "10", "--fps", "25", "--fixed-fps"],
  }],
  ["jobs/generate_game_resource.py", { lines: ["--limit", "1", "# --setup-only"] }],
  ["jobs/generate_image_from_prompt.py", {
    lines: ["--schema", "public", "--provider", "oci", "--oci-url",
      "https://objectstorage.example.com/p/REPLACE_WITH_PAR_TOKEN/n/NAMESPACE/b/BUCKET/o/",
      "# --drive-url=https://drive.google.com/drive/folders/FOLDER_ID",
      "--database", "YOUR_DATABASE", "--table", "YOUR_TABLE", "--image-col", "YOUR_IMAGE_COLUMN",
      "--prompt-col", "YOUR_PROMPT_COLUMN", "--remove-local", "# --no-remove-local"],
    hint: "Mẫu dùng OCI. Nếu dùng Drive, đổi --provider thành google-drive, bỏ --oci-url và bật --drive-url. Dùng --no-remove-local để giữ ảnh.",
  }],
  ["jobs/manga_crawler.py", { lines: crawlerLines, hint: crawlerHint }],
  ["jobs/manga_crawler_jobs.py", {
    lines: ["--env-file", ".env", "--python-bin", "jobs/app-tools/.venv/bin/python",
      "--log-file", "jobs/logs/manga-crawler.log", ...crawlerLines],
    hint: crawlerHint,
  }],
  ["jobs/metruyenchu_epub_job.py", {
    lines: ["--url", "https://metruyenchu.com.vn/gia-toc-xoa-ten-ngay-dau-tien-ban-thuong-vo-than-than-the",
      "--max-chapters", "1", "--delay", "0.5", "--request-timeout", "90",
      "--output-dir", "jobs/outputs/ebooks", "# --epub", "# --super-translate"],
  }],
  ["jobs/sync_anki_to_database.py", {
    lines: [], hint: "Job chỉ nhận --config. Để trống ô Tham số Python.",
  }],
  ["jobs/upload_grammar_videos_to_facebook.py", {
    lines: ["--schema", "app_suite", "--limit", "1", "--verbose", "# --retry-failed"],
  }],
]);

export function getJobExample(scriptPath: string) {
  return examples.get(scriptPath);
}

export function formArgs(text: string, fromExample: boolean): string[] {
  return text.split("\n").map(line => line.trim())
    .filter(line => line !== "" && !(fromExample && line.startsWith("# ")));
}
