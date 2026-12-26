export type PythonParam = {
  key: string;
  kind?: "value" | "flag";
  required?: boolean;
  defaultValue?: string;
  falseKey?: string;
};

export type JobExample = { params: PythonParam[]; hint?: string };
export type PythonArgRow = PythonParam & { id: string; key: string; value: string };

let nextRowId = 0;
const rowId = () => `python-arg-${++nextRowId}`;
const param = (key: string, defaultValue?: string, required = false): PythonParam => ({
  key, defaultValue, required,
});
const flag = (key: string, defaultValue = "false", falseKey?: string): PythonParam => ({
  key, kind: "flag", defaultValue, falseKey,
});

const crawlerParams = [
  param("--manga-id"), param("--max-chapters"), flag("--skip-title-list"),
  param("--chapter-id"), flag("--crawl-images"), flag("--reset"),
];
const crawlerHint = "Config file được truyền riêng, không nhập --site-key cùng lúc. --reset=true sẽ xóa toàn bộ dữ liệu crawler.";

const examples = new Map<string, JobExample>([
  ["jobs/create-question-banks/create-question-banks.py", {
    params: [param("-n", "10"), param("-limit", "1000"), param("-topic"), param("-cert"),
      param("-section"), param("-ai_base_url"), param("-ai_api_key")],
    hint: "Nên đặt API key trong config, không lưu khóa thật vào lịch chạy.",
  }],
  ["jobs/create_all_word_creator_jobs/create_all_word_creator_jobs.py", {
    params: [param("--duration"), param("--fps"), flag("--fixed-fps", "false", "--no-fixed-fps"),
      param("--step"), param("--schema")],
  }],
  ["jobs/create_grammar_example_video_jobs/create_grammar_example_video_jobs.py", {
    params: [param("--schema"), param("--pattern-id"), param("--example-id"), param("--limit"),
      param("--step", "1"), flag("--force")],
  }],
  ["jobs/create_grammar_video_jobs/create_grammar_video_jobs.py", {
    params: [param("--schema"), param("--pattern-id"), flag("--force"), flag("--sync-example"),
      flag("--generate_content"), param("--facebook"), param("--youtube"), flag("--verbose")],
    hint: "--facebook và --youtube nhận JSON. --generate_content=true cần --pattern-id.",
  }],
  ["jobs/create_word_creator_jobs/create_word_creator_jobs.py", {
    params: [param("--source", undefined, true), param("--duration", "10"), param("--fps", "25"),
      flag("--fixed-fps"), param("--anki-schema")],
  }],
  ["jobs/generate_game_resource/generate_game_resource.py", {
    params: [param("--limit"), flag("--setup-only")],
  }],
  ["jobs/generate_image_from_prompt/generate_image_from_prompt.py", {
    params: [param("--schema"), param("--provider", "oci"), param("--oci-url"), param("--drive-url"),
      param("--database", undefined, true), param("--table", undefined, true),
      param("--image-col", undefined, true), param("--prompt-col", undefined, true),
      flag("--remove-local", "true", "--no-remove-local")],
    hint: "OCI cần --oci-url; Google Drive cần --provider=google-drive và --drive-url. --remove-local=false giữ ảnh local.",
  }],
  ["jobs/manga_crawler/manga_crawler.py", { params: crawlerParams, hint: crawlerHint }],
  ["jobs/manga_crawler_jobs/manga_crawler_jobs.py", {
    params: [param("--env-file"), param("--python-bin"), param("--log-file"), ...crawlerParams],
    hint: crawlerHint,
  }],
  ["jobs/metruyenchu_epub_job/metruyenchu_epub_job.py", {
    params: [param("--url"), param("--max-chapters", "0"), param("--delay", "0.5"),
      param("--request-timeout", "90"), param("--output-dir", "jobs/outputs/ebooks"),
      flag("--epub"), flag("--super-translate")],
  }],
  ["jobs/sync_anki_to_database/sync_anki_to_database.py", {
    params: [], hint: "Job chỉ nhận --config từ ô Config file.",
  }],
  ["jobs/upload_grammar_videos_to_facebook/upload_grammar_videos_to_facebook.py", {
    params: [param("--schema"), param("--limit", "1"), flag("--retry-failed"), flag("--verbose")],
  }],
]);

export function getJobExample(scriptPath: string) {
  return examples.get(scriptPath);
}

export function exampleArgRows(example: JobExample): PythonArgRow[] {
  return example.params.map(item => ({ ...item, id: rowId(), value: "" }));
}

export function emptyArgRow(): PythonArgRow {
  return { id: rowId(), key: "", value: "" };
}

export function argsToRows(args: string[], scriptPath: string): PythonArgRow[] {
  const params = new Map(getJobExample(scriptPath)?.params.map(item => [item.key, item]));
  const rows: PythonArgRow[] = [];
  for (let index = 0; index < args.length; index += 1) {
    const token = args[index];
    const equalAt = token.startsWith("-") ? token.indexOf("=") : -1;
    let key = equalAt > 0 ? token.slice(0, equalAt) : token;
    let definition = params.get(key);
    let value = equalAt > 0 ? token.slice(equalAt + 1) : "";
    if (definition?.falseKey === key) {
      definition = params.get([...params.values()].find(item => item.falseKey === key)!.key);
    }
    if (!definition && equalAt < 0 && !token.startsWith("-")) {
      rows.push({ id: rowId(), key: "", value: token });
      continue;
    }
    if (!definition) {
      definition = { key, kind: value || args[index + 1]?.startsWith("-") || index === args.length - 1
        ? "flag" : "value" };
    }
    if (definition.kind === "flag" && equalAt < 0) value = "true";
    else if (equalAt < 0 && index + 1 < args.length) value = args[++index];
    if (definition.falseKey && key === definition.falseKey) {
      key = definition.key;
      value = "false";
    }
    rows.push({ ...definition, id: rowId(), key, value });
  }
  return rows;
}

export function argsFromRows(rows: PythonArgRow[]): string[] {
  const args: string[] = [];
  rows.forEach((row, index) => {
    const key = row.key.trim();
    const value = row.value.trim();
    if (!key && !value) return;
    if (!key) {
      args.push(row.value);
      return;
    }
    if (key === "--config" || key.startsWith("--config=")) {
      throw new Error(`Dòng ${index + 1}: không nhập --config; dùng ô Config file.`);
    }
    if (row.kind === "flag") {
      if (!value) return;
      if (value === "true") args.push(key);
      else if (value === "false" && row.falseKey) args.push(row.falseKey);
      else if (value !== "false") throw new Error(`Dòng ${index + 1}: ${key} chỉ nhận true hoặc false.`);
      return;
    }
    if (!value) {
      if (row.required) throw new Error(`Dòng ${index + 1}: ${key} bắt buộc nhập value.`);
      return;
    }
    args.push(key, row.value);
  });
  return args;
}
