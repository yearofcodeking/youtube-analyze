# -*- coding: utf-8 -*-
"""Собирает контекст автора из Claude Code и OpenCode на этом компьютере: память и его прошлые сообщения.

Только чтение, ничего не отправляет в сеть. Вывод — markdown в stdout.
Запуск: python3 context_scan.py [--days 120] [--limit 60] [--chars 350] [--words "ютуб,ролик"]
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path.home() / ".claude"
PROJECTS = ROOT / "projects"
OPENCODE = Path.home() / ".config" / "opencode"

# Слова, по которым сообщение считается полезным для идей роликов
WORDS = ("youtube", "ютуб", "канал", "ролик", "видео", "шортс", "shorts", "рилс", "превью", "просмотр",
         "подписчик", "telegram", "телеграм", "тгк", "пост", "воронк", "лид-магнит", "лидмагнит", "клиент",
         "продаю", "продать", "продукт", "услуг", "курс", "аудитори", "ниша", "идея", "идеи", "снять",
         "снимать", "сценари", "контент", "блог", "заработ", "разбор")

# Похоже на ключ или токен — такие строки вырезаем
SECRET = re.compile(r"(AIza[\w-]{20,}|sk-[\w-]{20,}|gsk_[\w-]{20,}|ghp_\w{20,}|\d{8,10}:[\w-]{30,}|"
                    r"(?i:password|пароль|token|токен)\s*[:=]\s*\S+)")
TAGS = re.compile(r"<([a-z_-]+)[^>]*>.*?</\1>", re.S)
SKIP_START = ("This session is being continued", "Caveat:", "[Request interrupted", "<command-")


def user_text(rec):
    if rec.get("type") != "user" or rec.get("isSidechain") or rec.get("isMeta"):
        return None
    content = (rec.get("message") or {}).get("content")
    if isinstance(content, list):
        content = "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    if not isinstance(content, str):
        return None
    text = TAGS.sub(" ", content).strip()
    if not text or text.startswith(SKIP_START):
        return None
    return SECRET.sub("[скрыто]", " ".join(text.split()))


def project_name(path):
    name = path.parent.name
    return "временная папка" if "scratch-workspaces" in name else name.replace("--", ":\\").replace("-", "\\")[:60]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--chars", type=int, default=350)
    ap.add_argument("--words", default="", help="дополнительные слова через запятую (тема, имя канала)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    words = WORDS + tuple(w.strip().lower() for w in a.words.split(",") if w.strip())
    since = datetime.now(timezone.utc) - timedelta(days=a.days)

    print("# Контекст автора из Claude Code и OpenCode\n")
    print("## Память\n")
    found = False
    indexes = (sorted(PROJECTS.glob("*/memory/MEMORY.md"))
               + [ROOT / "CLAUDE.md", OPENCODE / "memory" / "MEMORY.md", OPENCODE / "AGENTS.md"])
    for idx in indexes:
        if idx.is_file() and idx.stat().st_size:
            found = True
            lines = idx.read_text(encoding="utf-8", errors="replace").splitlines()[:80]
            print(f"### {idx}\n")
            print(SECRET.sub("[скрыто]", "\n".join(lines)), "\n")
    if not found:
        print("Памяти нет.\n")

    hits, seen = [], set()
    files = [p for p in PROJECTS.glob("*/*.jsonl")
             if datetime.fromtimestamp(p.stat().st_mtime, timezone.utc) >= since]
    for path in files:
        try:
            lines = path.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        with lines:
            for line in lines:
                if '"type":"user"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                text = user_text(rec)
                if not text or len(text) < 25:
                    continue
                low = text.lower()
                score = sum(w in low for w in words)
                if not score:
                    continue
                key = low[:120]
                if key in seen:
                    continue
                seen.add(key)
                ts = rec.get("timestamp") or ""
                hits.append((score, ts, project_name(path), text))

    # Сначала самые насыщенные по теме, внутри — свежие
    hits.sort(key=lambda h: (h[0] >= 3, h[1]), reverse=True)
    top = sorted(hits[:a.limit], key=lambda h: h[1], reverse=True)
    print(f"## Прошлые сообщения автора из сессий Claude ({len(top)} из {len(hits)} подходящих, за {a.days} дней)\n")
    for _, ts, proj, text in top:
        cut = text if len(text) <= a.chars else text[:a.chars].rsplit(" ", 1)[0] + " …"
        print(f"- {ts[:10]} · {proj}: {cut}")
    if not top:
        print("Подходящих сообщений нет.")


if __name__ == "__main__":
    main()
