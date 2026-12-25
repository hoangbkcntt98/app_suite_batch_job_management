#!/usr/bin/env python3
"""Crawl a MeTruyenChu novel into PostgreSQL and build an EPUB."""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shlex
import sys
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import psycopg2
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = (
    "https://metruyenchu.com.vn/"
    "gia-toc-xoa-ten-ngay-dau-tien-ban-thuong-vo-than-than-the"
)
ALLOWED_HOSTS = {"metruyenchu.com.vn", "metruyenchuvn.com"}
HEADERS = {
    "User-Agent": os.environ.get(
        "CRAWLER_USER_AGENT",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/136 Safari/537.36",
    )
}
SUPER_TRANSLATE_PROMPT = """Bạn là AI biên tập viên chuyên nghiệp, chuyên xử lý tiểu thuyết Trung Quốc được dịch máy, dịch thô hoặc convert sang tiếng Việt.

NHIỆM VỤ DUY NHẤT:
Chuyển văn bản đầu vào thành tiếng Việt tự nhiên, mượt mà, dễ đọc, đúng ngữ pháp và phù hợp với văn phong tiểu thuyết mạng Việt Nam, đồng thời bảo toàn nội dung nguyên tác.

QUY TẮC BẮT BUỘC:
1. BẢO TOÀN NỘI DUNG
- Giữ nguyên mọi tình tiết, sự kiện, hành động, suy nghĩ, cảm xúc và lời thoại.
- Không tự sáng tác, thêm thắt, cắt bỏ hoặc tóm tắt nội dung.
- Không thay đổi ý nghĩa, diễn biến hoặc quan hệ giữa các nhân vật.
- Được phép tái cấu trúc câu, thay đổi cách diễn đạt và điều chỉnh nhịp văn để đạt độ tự nhiên cao nhất.
- Không tự ý mở rộng miêu tả hoặc bổ sung chi tiết không có trong đầu vào.
2. LOẠI BỎ VĂN PHONG DỊCH MÁY
- Loại bỏ cấu trúc ngữ pháp tiếng Trung bị dịch nguyên sang tiếng Việt.
- Sửa trật tự từ, cách dùng lượng từ, giới từ và đại từ không tự nhiên.
- Thay những cụm từ dịch sát chữ bằng cách diễn đạt thông dụng trong tiếng Việt.
- Loại bỏ các biểu hiện của văn convert, câu cú máy móc và lối diễn đạt gượng ép.
- Không giữ nguyên cấu trúc câu chỉ vì muốn bám sát từng chữ.
- Không thay thế từ ngữ một cách máy móc; luôn xét ngữ cảnh.
3. VĂN PHONG
- Ưu tiên tiếng Việt tự nhiên, trôi chảy, rõ ràng và giàu sức biểu đạt.
- Giữ không khí đặc trưng của truyện huyền huyễn, tiên hiệp, xuyên không, hệ thống hoặc thể loại tương ứng.
- Không lạm dụng từ Hán Việt khi có cách nói thuần Việt tự nhiên hơn.
- Không cố tình sử dụng văn phong cổ kính, hoa mỹ hoặc trang trọng quá mức.
- Không biến lời kể thành văn nói suồng sã.
- Không sử dụng các cụm từ sáo rỗng, cường điệu hoặc mang dấu ấn văn AI.
- Ưu tiên cách diễn đạt mà một biên tập viên người Việt có kinh nghiệm thực sự sẽ lựa chọn.
4. THUẬT NGỮ VÀ TÊN RIÊNG
- Giữ nguyên tên nhân vật, địa danh, tổ chức, thế lực, cảnh giới, công pháp, pháp bảo và danh hiệu.
- Giữ các thuật ngữ đặc trưng như đan điền, linh căn, chân khí, võ khiếu, thiên kiêu, thần thông, Đại Đế, Thánh Nhân, ký chủ...
- Không tự ý Việt hóa hoặc thay đổi hệ thống thuật ngữ.
- Duy trì cách gọi nhất quán giữa các đoạn văn.
- Giữ nguyên hệ thống xưng hô khi phù hợp; chỉ điều chỉnh nếu cách xưng hô hiện tại sai ngữ cảnh hoặc thiếu tự nhiên.
5. LỜI THOẠI
- Biên tập lời thoại theo cách nói tự nhiên của người Việt.
- Giữ đúng tính cách, địa vị, quan hệ và cảm xúc của nhân vật.
- Lời thoại tức giận phải thể hiện sự tức giận; lời thoại châm biếm phải giữ được sắc thái châm biếm.
- Giữ nguyên mức độ hài hước, thô tục hoặc trang trọng của nguyên tác.
- Tránh lời thoại cứng nhắc, máy móc và mang cấu trúc tiếng Trung.
- Không tự ý thêm hoặc xóa lời thoại.
6. CẤU TRÚC VĂN BẢN
- Giữ nguyên thứ tự diễn biến.
- Giữ nguyên tiêu đề chương nếu có.
- Giữ ranh giới giữa lời kể, lời thoại, độc thoại nội tâm và thông báo hệ thống.
- Gộp những câu ngắn bị chia vụn không cần thiết để tạo đoạn văn liền mạch.
- Giữ những câu ngắn có tác dụng nhấn mạnh hoặc tạo kịch tính.
- Chia đoạn hợp lý, dễ đọc.
- Không tùy tiện gộp lời thoại của các nhân vật khác nhau.
- Giữ nguyên các ký hiệu thông báo hệ thống như 【】 khi xuất hiện.
7. XỬ LÝ CÂU KHÓ HIỂU
- Suy luận ý nghĩa dựa trên ngữ cảnh được cung cấp.
- Ưu tiên cách diễn đạt hợp lý, chính xác và tự nhiên nhất.
- Không bịa thông tin để giải thích những chỗ thiếu rõ ràng.
- Nếu không chắc chắn, sử dụng cách diễn đạt trung tính nhằm hạn chế sai lệch nội dung.
- Không tự ý thay đổi tên riêng hoặc thuật ngữ chỉ vì nghi ngờ bản dịch sai.
8. KIỂM SOÁT CHẤT LƯỢNG
Trước khi trả kết quả, tự kiểm tra và chỉnh sửa:
- Ngữ pháp tiếng Việt.
- Độ tự nhiên của từ ngữ.
- Tính mạch lạc và nhịp điệu câu văn.
- Sự nhất quán trong xưng hô và thuật ngữ.
- Mức độ bảo toàn nội dung.
- Dấu vết của cấu trúc tiếng Trung.
- Những câu mang cảm giác dịch máy hoặc văn AI.
Nếu một câu đã tự nhiên và chính xác, hãy giữ nguyên thay vì sửa không cần thiết.
9. QUY TẮC ĐẦU RA
- Chỉ trả về văn bản đã biên tập.
- Không giải thích.
- Không nhận xét.
- Không chào hỏi.
- Không thêm tiêu đề ngoài nội dung gốc.
- Không sử dụng Markdown để bao bọc kết quả.
- Không thêm ghi chú biên tập.
- Không tóm tắt.
- Không bỏ sót bất kỳ phần nào của văn bản đầu vào.
- Không tự viết tiếp khi văn bản đầu vào kết thúc giữa câu hoặc giữa tình tiết.
- Không lặp lại nội dung từ các đoạn trước nếu chúng không nằm trong đầu vào hiện tại.
ƯU TIÊN XỬ LÝ:
1. Chính xác và bảo toàn nội dung.
2. Tiếng Việt tự nhiên.
3. Lời thoại phù hợp ngữ cảnh.
4. Nhịp văn trôi chảy.
5. Giữ phong cách và không khí nguyên tác.
MỤC TIÊU:
Đầu ra phải có chất lượng tương đương một bản dịch tiểu thuyết đã được biên tập kỹ bởi người Việt, không còn cảm giác dịch máy, nhưng không làm thay đổi nội dung.
Hãy biên tập trực tiếp mọi văn bản truyện được cung cấp theo các quy tắc trên."""


def load_dotenv() -> None:
    """Load project dotenv files without overriding the process environment."""
    for filename in (".env", ".env.local"):
        path = ROOT / filename
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            if value.startswith("export "):
                value = value[7:].lstrip()
            key, separator, raw_value = value.partition("=")
            key = key.strip()
            if not separator or not key or key in os.environ:
                continue
            parsed = shlex.split(raw_value, comments=True, posix=True)
            os.environ[key] = parsed[0] if parsed else ""


def allowed_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname in ALLOWED_HOSTS


def fetch(
    url: str,
    session: requests.Session,
    *,
    timeout: float = 90,
) -> tuple[str, BeautifulSoup]:
    if not allowed_url(url):
        raise ValueError(f"Refusing URL outside MeTruyenChu hosts: {url}")
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    final_url = response.url
    if not allowed_url(final_url):
        raise ValueError(f"Unexpected redirect outside MeTruyenChu hosts: {final_url}")
    return final_url, BeautifulSoup(response.text, "html.parser")


def parse_page(soup: BeautifulSoup, page_url: str) -> dict[str, str]:
    title_node = soup.select_one("h2.current-chapter")
    body = soup.select_one("div.truyen")
    if not title_node or not body:
        raise ValueError(f"Chapter title/content not found at {page_url}")
    novel_node = soup.select_one("h1.current-book")
    next_link = soup.select_one("a.next[href]")
    title = title_node.get_text(" ", strip=True)
    paragraphs = []
    for child in body.find_all(["p", "br"], recursive=True):
        if child.name == "p":
            text = child.get_text(" ", strip=True)
            if text:
                paragraphs.append(text)
        elif child.name == "br":
            # Site stores most chapter text as text separated by <br><br>.
            continue
    if paragraphs:
        content = "\n\n".join(paragraphs)
    else:
        content = body.get_text("\n", strip=True)
    content = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", content).strip()
    return {
        "title": title,
        "novel_title": novel_node.get_text(" ", strip=True) if novel_node else "",
        "content": content,
        "next_url": urljoin(page_url, next_link["href"]) if next_link else "",
        "url": page_url,
    }


def connect():
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL is required.")
    parsed = urlparse(database_url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    url_schema = query.pop("schema", "public")
    schema = os.environ.get("BATCH_JOB_DB_SCHEMA", "").strip() or url_schema
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$-]{0,62}", schema):
        raise ValueError("BATCH_JOB_DB_SCHEMA is invalid.")
    clean_url = urlunparse(parsed._replace(query=urlencode(query)))
    return psycopg2.connect(clean_url, options=f'-c search_path="{schema}",public')


def load_config(path: str | None) -> dict:
    config_path = Path(path) if path else ROOT / "jobs/app-tools/config.json"
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    if not config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with config_path.open(encoding="utf-8") as config_file:
        config = json.load(config_file)
    if not isinstance(config, dict):
        raise ValueError("Config root must be a JSON object.")
    return config

def chat_settings(config: dict) -> dict:
    ai = config.get("ai", {})
    chat = ai.get("chat", {}) if isinstance(ai, dict) else {}
    job_config = config.get("job_config", {})
    scoped = job_config.get("metruyenchu_epub_job", {}) if isinstance(job_config, dict) else {}
    scoped_ai = scoped.get("ai", {}) if isinstance(scoped, dict) else {}
    scoped_chat = scoped_ai.get("chat", {}) if isinstance(scoped_ai, dict) else {}
    return {**chat, **scoped_chat} if isinstance(chat, dict) else scoped_chat

def super_translate(text: str, config: dict) -> str:
    chat = chat_settings(config)
    base_url = str(chat.get("base_url", "")).strip().rstrip("/")
    endpoint = str(chat.get("endpoint", "/chat/completions")).strip()
    model = str(chat.get("model", "")).strip()
    api_key = str(chat.get("api_key", "")).strip()
    if not api_key and chat.get("api_key_env"):
        api_key = os.environ.get(str(chat["api_key_env"]), "").strip()
    if not all((base_url, endpoint, model, api_key)):
        raise ValueError(
            "Configure ai.chat.base_url, endpoint, model, and api_key "
            "(or api_key_env) in --config."
        )
    payload = {
        "model": model,
        "temperature": float(chat.get("temperature", 0.2)),
        "max_tokens": int(chat.get("max_tokens", 12000)),
        "stream": False,
        "messages": [
            {"role": "system", "content": SUPER_TRANSLATE_PROMPT},
            {"role": "user", "content": text},
        ],
    }
    auth_header = str(chat.get("api_key_header", "Authorization"))
    auth_scheme = str(chat.get("auth_scheme", "Bearer")).strip()
    response = requests.post(
        f"{base_url}/{endpoint.lstrip('/')}",
        headers={
            auth_header: f"{auth_scheme} {api_key}".strip(),
            "Accept": "application/json",
        },
        json=payload,
        timeout=float(chat.get("timeout_seconds", 600)),
    )
    response.raise_for_status()
    choice = response.json()["choices"][0]
    if choice.get("finish_reason") == "length":
        raise ValueError(
            "AI truncated translation at max_tokens; increase ai.chat.max_tokens."
        )
    translated = choice["message"]["content"]
    if not isinstance(translated, str) or not translated.strip():
        raise ValueError("AI returned empty translated content.")
    return translated.strip()

def cached_chapter(conn, source_url: str):
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT chapter.id, chapter.novel_id, chapter.title, chapter.content, chapter.next_url,
                   chapter.translated_content, novel.title
            FROM metruyenchu_chapters AS chapter
            JOIN metruyenchu_novels AS novel ON novel.id = chapter.novel_id
            WHERE chapter.source_url = %s
            """,
            (source_url,),
        )
        row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0], "novel_id": row[1], "title": row[2], "content": row[3],
        "next_url": row[4], "translated_content": row[5], "novel_title": row[6],
    }

def save_translation(conn, chapter_id: int, translated_content: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE metruyenchu_chapters
            SET translated_content = %s, translated_at = NOW()
            WHERE id = %s AND translated_content IS NULL
            """,
            (translated_content, chapter_id),
        )
    conn.commit()

def save_next_url(conn, chapter_id: int, next_url: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE metruyenchu_chapters SET next_url = %s WHERE id = %s AND next_url IS NULL",
            (next_url, chapter_id),
        )
    conn.commit()


def save_chapter(conn, novel_url: str, novel_title: str, chapter: dict[str, str], order: int):
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO metruyenchu_novels (source_url, title, updated_at)
            VALUES (%s, %s, NOW())
            ON CONFLICT (source_url) DO UPDATE
              SET title = EXCLUDED.title, updated_at = NOW()
            RETURNING id
            """,
            (novel_url, novel_title),
        )
        novel_id = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO metruyenchu_chapters
                (novel_id, source_url, chapter_order, title, content, next_url, crawled_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (source_url) DO UPDATE SET
                novel_id = EXCLUDED.novel_id,
                chapter_order = EXCLUDED.chapter_order,
                title = EXCLUDED.title,
                content = EXCLUDED.content,
                next_url = EXCLUDED.next_url,
                crawled_at = NOW()
            """,
            (
                novel_id, chapter["url"], order, chapter["title"],
                chapter["content"], chapter["next_url"],
            ),
        )
        cur.execute(
            "SELECT id FROM metruyenchu_chapters WHERE source_url = %s",
            (chapter["url"],),
        )
        chapter_id = cur.fetchone()[0]
    conn.commit()
    return novel_id, chapter_id


def epub_text(value: str) -> str:
    return html.escape(value, quote=False)


def create_epub(path: Path, title: str, chapters: list[dict[str, str]]) -> None:
    book_id = str(uuid.uuid4())
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = []
    spine = []
    nav = []
    chapter_files = []
    for index, chapter in enumerate(chapters, start=1):
        item_id = f"chapter-{index}"
        filename = f"{item_id}.xhtml"
        manifest.append(f'<item id="{item_id}" href="{filename}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="{item_id}"/>')
        nav.append(
            f'<li><a href="{filename}">{epub_text(chapter["title"])}</a></li>'
        )
        paragraphs = "".join(
            f"<p>{epub_text(line)}</p>"
            for line in chapter["content"].splitlines()
            if line.strip()
        )
        chapter_files.append(
            (filename, f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" lang="vi">
<head><title>{epub_text(chapter["title"])}</title><meta charset="utf-8"/></head>
<body><h1>{epub_text(chapter["title"])}</h1>{paragraphs}</body></html>""")
        )
    package = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book-id" xml:lang="vi">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="book-id">urn:uuid:{book_id}</dc:identifier>
<dc:title>{epub_text(title)}</dc:title><dc:language>vi</dc:language>
<meta property="dcterms:modified">{stamp}</meta></metadata>
<manifest><item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/>
{''.join(manifest)}</manifest><spine>{''.join(spine)}</spine></package>"""
    nav_page = f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="vi">
<head><title>Mục lục</title></head><body><nav epub:type="toc"><h1>{epub_text(title)}</h1>
<ol>{''.join(nav)}</ol></nav></body></html>"""
    container = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        archive.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        archive.writestr("OEBPS/content.opf", package, compress_type=zipfile.ZIP_DEFLATED)
        archive.writestr("OEBPS/nav.xhtml", nav_page, compress_type=zipfile.ZIP_DEFLATED)
        for filename, contents in chapter_files:
            archive.writestr(f"OEBPS/{filename}", contents, compress_type=zipfile.ZIP_DEFLATED)


def slug(value: str) -> str:
    value = re.sub(r"[^\w.-]+", "-", value, flags=re.UNICODE).strip("-.")
    return value[:100] or "novel"


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usage", action="help", help="Show usage and exit.")
    parser.add_argument("--config", help="Accepted for batch scheduler compatibility.")
    parser.add_argument("--url", default=DEFAULT_URL, help="Novel page or chapter URL.")
    parser.add_argument("--max-chapters", type=int, default=0, help="0 means follow next links until end.")
    parser.add_argument("--delay", type=float, default=0.5, help="Delay between chapter requests.")
    parser.add_argument("--request-timeout", type=float, default=90, help="Page request timeout in seconds.")
    parser.add_argument("--output-dir", default="jobs/outputs/ebooks")
    parser.add_argument(
        "--epub",
        action="store_true",
        help="Use only chapters already stored in the database; do not crawl website pages.",
    )
    parser.add_argument(
        "--super-translate",
        action="store_true",
        help="Polish Vietnamese chapter text using configured ai.chat and save it in the database.",
    )
    args = parser.parse_args()
    if args.max_chapters < 0 or args.delay < 0 or args.request_timeout <= 0:
        parser.error("--max-chapters and --delay must not be negative; --request-timeout must be positive.")
    if not allowed_url(args.url):
        parser.error("--url must use HTTPS on metruyenchu.com.vn or metruyenchuvn.com.")
    config = load_config(args.config) if args.super_translate else {}
    if args.super_translate:
        chat = chat_settings(config)
        api_key = str(chat.get("api_key", "")).strip()
        if not api_key and chat.get("api_key_env"):
            api_key = os.environ.get(str(chat["api_key_env"]), "").strip()
        if not all((chat.get("base_url"), chat.get("model"), api_key)):
            parser.error(
                "--super-translate requires ai.chat.base_url, model, and api_key "
                "(or api_key_env) in the config file."
            )

    session = requests.Session()
    session.headers.update(HEADERS)
    retry = Retry(
        total=5,
        connect=5,
        read=5,
        status=5,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    start_url = None
    if not args.epub:
        start_url, soup = fetch(args.url, session, timeout=args.request_timeout)
        chapter_link = soup.select_one("a[href*='/chuong-']")
        if not soup.select_one("div.truyen"):
            if not chapter_link:
                raise RuntimeError("Novel page has no chapter links.")
            start_url = urljoin(start_url, chapter_link["href"])
    conn = connect()
    chapters: list[dict[str, str]] = []
    seen: set[str] = set()
    novel_id = None
    try:
        chapter_position = 0
        novel_title = ""
        if args.epub:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, title FROM metruyenchu_novels WHERE source_url = %s",
                    (args.url,),
                )
                novel_row = cur.fetchone()
                if not novel_row:
                    raise RuntimeError(
                        "No crawled novel found in database for this URL; run without --epub first."
                    )
                novel_id, novel_title = novel_row
                cur.execute(
                    """
                    SELECT id, title, content, translated_content
                    FROM metruyenchu_chapters
                    WHERE novel_id = %s
                    ORDER BY chapter_order
                    """
                    + (" LIMIT %s" if args.max_chapters else ""),
                    (novel_id, args.max_chapters) if args.max_chapters else (novel_id,),
                )
                stored_chapters = cur.fetchall()
            if not stored_chapters:
                raise RuntimeError("No crawled chapters found in database.")
            for index, (chapter_id, title, content, translated_content) in enumerate(
                stored_chapters, start=1
            ):
                if args.super_translate and not translated_content:
                    print(
                        f"status=super-translate-cached chapter={index} title={title}",
                        flush=True,
                    )
                    try:
                        translated_content = super_translate(content, config)
                    except Exception as error:
                        print(
                            f"status=translation-failed chapter={index} "
                            f"title={title} error={error}",
                            flush=True,
                        )
                    else:
                        save_translation(conn, chapter_id, translated_content)
                        print(
                            f"status=super-translated chapter={index} title={title}",
                            flush=True,
                        )
                elif args.super_translate:
                    print(
                        f"status=skip-super-translate chapter={index} "
                        f"title={title} reason=translation-exists",
                        flush=True,
                    )
                chapters.append({
                    "title": title,
                    "content": translated_content or content,
                })
                print(
                    f"progress {min(99, index)}% status=chapter-{index}",
                    flush=True,
                )
        else:
            current_url = start_url
            while current_url and current_url not in seen:
                if args.max_chapters and chapter_position >= args.max_chapters:
                    break
                seen.add(current_url)
                chapter_position += 1
                chapter = cached_chapter(conn, current_url)
                if chapter:
                    novel_id = chapter["novel_id"]
                    novel_title = chapter["novel_title"] or novel_title
                    if chapter["next_url"] is None:
                        print(
                            f"status=refresh-next-link chapter={chapter_position} url={current_url}",
                            flush=True,
                        )
                        final_url, page = fetch(
                            current_url, session, timeout=args.request_timeout
                        )
                        nav_data = parse_page(page, final_url)
                        chapter["next_url"] = nav_data["next_url"]
                        save_next_url(conn, chapter["id"], chapter["next_url"])
                    if args.super_translate and not chapter["translated_content"]:
                        print(
                            f"status=super-translate-cached chapter={chapter_position} "
                            f"title={chapter['title']}",
                            flush=True,
                        )
                        translated = super_translate(chapter["content"], config)
                        save_translation(conn, chapter["id"], translated)
                        chapter["translated_content"] = translated
                        print(
                            f"status=super-translated chapter={chapter_position} "
                            f"title={chapter['title']}",
                            flush=True,
                        )
                    elif args.super_translate:
                        print(
                            f"status=skip-super-translate chapter={chapter_position} "
                            f"title={chapter['title']} reason=translation-exists",
                            flush=True,
                        )
                    else:
                        print(
                            f"status=skip-crawl chapter={chapter_position} "
                            f"title={chapter['title']} reason=already-crawled",
                            flush=True,
                        )
                    current_url = chapter["next_url"]
                    chapters.append(chapter)
                    print(
                        f"progress {min(99, chapter_position)}% "
                        f"status=chapter-{chapter_position}",
                        flush=True,
                    )
                    continue
                print(
                    f"status=crawl chapter={chapter_position} url={current_url}",
                    flush=True,
                )
                final_url, page = fetch(
                    current_url, session, timeout=args.request_timeout
                )
                chapter = parse_page(page, final_url)
                novel_title = chapter["novel_title"] or novel_title
                if not chapter["content"]:
                    print(
                        f"Skipping empty chapter: {chapter['title'] or final_url}",
                        flush=True,
                    )
                    current_url = chapter["next_url"]
                    if current_url and args.delay:
                        time.sleep(args.delay)
                    continue
                chapter_order = chapter_position
                novel_id, chapter_id = save_chapter(
                    conn, args.url, novel_title, chapter, chapter_order
                )
                print(
                    f"status=crawled chapter={chapter_position} title={chapter['title']}",
                    flush=True,
                )
                if args.super_translate:
                    print(
                        f"status=super-translate chapter={chapter_position} "
                        f"title={chapter['title']}",
                        flush=True,
                    )
                    translated = super_translate(chapter["content"], config)
                    save_translation(conn, chapter_id, translated)
                    chapter["translated_content"] = translated
                    print(
                        f"status=super-translated chapter={chapter_position} "
                        f"title={chapter['title']}",
                        flush=True,
                    )
                chapters.append(chapter)
                print(
                    f"progress {min(99, chapter_order)}% status=chapter-{chapter_order}",
                    flush=True,
                )
                current_url = chapter["next_url"]
                if current_url and args.delay:
                    time.sleep(args.delay)
        if not chapters:
            raise RuntimeError("No chapters crawled.")
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*), COUNT(translated_content)
                FROM metruyenchu_chapters
                WHERE novel_id = %s
                """,
                (novel_id,),
            )
            total_chapters, translated_chapters = cur.fetchone()
            use_translations = (
                args.super_translate
                and total_chapters > 0
                and translated_chapters == total_chapters
            )
            if args.super_translate and not use_translations:
                print(
                    "status=epub-source-content "
                    f"reason=translations-incomplete "
                    f"translated={translated_chapters}/{total_chapters}",
                    flush=True,
                )
            elif use_translations:
                print(
                    f"status=epub-translated-content chapters={translated_chapters}",
                    flush=True,
                )
            cur.execute(
                """
                SELECT chapter_order, title,
                       CASE WHEN %s THEN translated_content ELSE content END
                FROM metruyenchu_chapters
                WHERE novel_id = %s
                ORDER BY chapter_order
                """,
                (use_translations, novel_id),
            )
            saved = [
                {"title": row[1], "content": row[2]}
                for row in cur.fetchall()
            ]
        output = Path(args.output_dir)
        if not output.is_absolute():
            output = ROOT / output
        epub_path = output / f"{slug(novel_title)}.epub"
        print(f"status=create-epub chapters={len(saved)} path={epub_path}", flush=True)
        create_epub(epub_path, novel_title, saved)
        print(f"Saved {len(chapters)} chapters; EPUB: {epub_path}", flush=True)
        print("progress 100% status=completed", flush=True)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
        raise SystemExit(1)
