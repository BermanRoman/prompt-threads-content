#!/usr/bin/env python3
"""Проверка файла дня Threads: символы, ссылки, теги, маркеры. Python 3.9+, без сети.

Формат файла — templates/day.md: посты — разделы «## Пост N» и «## Закреп», служебные строки
начинаются с «>», сообщения одной ветки разделяются строкой «---». Пост заканчивается на следующем
заголовке уровня 1–2; строки «###…» и «#1» внутри поста считаются текстом. HTML-комментарии игнорируются.

Ошибки (код выхода 1): сообщение длиннее лимита, URL в тексте, у поста не ровно один тег, пустой пост.
Предупреждения (код 0): маркеры из словаря нейропаттерн-чека, «не X, а Y» и «X, а не Y», избыток тире,
посты без гипотезы, в дне меньше 6 постов или нет поста юзер-юзер. Длина — в кодовых точках Python;
эмодзи на площадке могут считаться иначе. Живость текста скрипт не оценивает.
"""

import argparse
import json
import re
import sys
from pathlib import Path

LIMIT = 500
MIN_POSTS = 6

URL = re.compile(
    r"(https?://|www\.|\bt\.me/|\b[\w-]+\.(?:ru|рф|su|com|net|org|io|pro|app|site|online|info|kz|by|ua)\b)",
    re.I)

# Словарь из methodology.md, Раздел 7 (проход 1); основы слов с границей слова в начале.
MARKER_STEMS = [
    "ключев", "кроме того", "более того", "подчёркивая", "демонстрируя", "свидетельствуя",
    "способствуя", "непреходящ", "ценн", "ярк", "взаимодействи", "ландшафт", "палитр",
    "важно отметить", "стоит отметить", "необходимо подчеркнуть", "нельзя не обратить",
    "следует упомянуть", "давайте разбер", "осуществл", "реализовыва", "обеспечива",
    "функционир", "в рамках", "данный", "данная", "данное", "является", "выступает в роли",
    "представляет собой", "в целях", "на основании", "с одной стороны", "знаменует",
    "неоценимый вклад", "играет важную роль", "краеугольн", "в определённой степени",
    "в некотором смысле", "своего рода", "так или иначе", "можно сказать", "уникальн",
    "неповторим", "поистине", "непревзойдённ", "захватывающ", "для того чтобы",
    "в настоящий момент", "надеюсь, это поможет", "дайте знать", "безусловно", "конечно!",
    "потенциально", "отличный вопрос", "многообещающ", "динамично развива", "в мире",
    "в сфере", "в области", "на арене",
]
MARKERS = [(stem, re.compile(r"(?<!\w)" + re.escape(stem), re.I)) for stem in MARKER_STEMS]
MARKERS.append(("знаковый", re.compile(r"(?<!\w)знаков(?:ый|ая|ое|ые|ого|ой|ую|ых|ым|ыми)(?!\w)", re.I)))
NOT_X_BUT_Y = re.compile(r"(?<!\w)не (?:просто |только )?[^.!?\n,]{1,40}, а(?!\w)|, а не(?!\w)", re.I)


def strip_comments(text):
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def parse(text):
    """Вернуть список постов: {"title", "service": [строки], "messages": [текст]}."""
    posts, current = [], None
    for line in strip_comments(text).splitlines():
        if line.startswith("## ") or line.startswith("# "):
            title = line.lstrip("#").strip()
            low = title.lower()
            is_post = line.startswith("## ") and (low.startswith("пост") or low.startswith("закреп"))
            current = {"title": title, "service": [], "lines": []} if is_post else None
            if current is not None:
                posts.append(current)
            continue
        if current is None:
            continue
        if line.startswith(">"):
            current["service"].append(line[1:].strip())
        else:
            current["lines"].append(line)
    for post in posts:
        chunks, buf = [], []
        for line in post.pop("lines"):
            if line.strip() == "---":
                chunks.append(buf)
                buf = []
            else:
                buf.append(line)
        chunks.append(buf)
        post["messages"] = [m for m in ("\n".join(c).strip("\n") for c in chunks) if m.strip()]
    return posts


def tags(service):
    found = []
    for line in service:
        for part in line.split("|"):
            key, _, value = part.partition(":")
            if key.strip().lower() == "тег":
                found.extend(v.strip() for v in re.split(r"[,;]", value) if v.strip())
    return found


def has_hypothesis(service):
    return any(part.partition(":")[0].strip().lower() == "гипотеза" and part.partition(":")[2].strip()
               for line in service for part in line.split("|"))


def check(text, limit=LIMIT):
    report = {"posts": [], "day_warnings": [], "errors": 0, "warnings": 0}
    posts = parse(text)
    if not posts:
        report["posts"].append({"title": "-", "errors": ["нет разделов «## Пост N»"], "warnings": []})
        report["errors"] = 1
        return report
    for post in posts:
        errors, warnings, lengths = [], [], []
        if not post["messages"]:
            errors.append("пустой пост")
        for i, msg in enumerate(post["messages"], 1):
            n = len(msg)
            lengths.append(n)
            if n > limit:
                errors.append("сообщение {}: {} символов, лимит {}".format(i, n, limit))
            if URL.search(msg):
                errors.append("сообщение {}: ссылка в тексте — только «по ссылке в шапке профиля»".format(i))
            hits = sorted({name for name, rx in MARKERS if rx.search(msg)})
            if hits:
                warnings.append("сообщение {}: маркеры {}".format(i, ", ".join(hits)))
            if NOT_X_BUT_Y.search(msg):
                warnings.append("сообщение {}: конструкция «не X, а Y»".format(i))
            dashes = msg.count("—")
            sentences = max(1, len(re.findall(r"[.!?…]", msg)))
            if dashes >= 3 and dashes > sentences / 2:
                warnings.append("сообщение {}: тире в {} местах".format(i, dashes))
        t = tags(post["service"])
        if len(t) != 1:
            errors.append("тегов {}: нужен ровно один".format(len(t)))
        if post["title"].lower().startswith("пост") and not has_hypothesis(post["service"]):
            warnings.append("нет строки «гипотеза:»")
        report["posts"].append({"title": post["title"], "lengths": lengths, "errors": errors, "warnings": warnings})
        report["errors"] += len(errors)
        report["warnings"] += len(warnings)
    day_posts = [p for p in posts if p["title"].lower().startswith("пост")]
    if day_posts:
        if len(day_posts) < MIN_POSTS:
            report["day_warnings"].append("постов в дне {}, норма — не меньше {}".format(len(day_posts), MIN_POSTS))
        if not any("юзер-юзер" in line.lower() for p in day_posts for line in p["service"]):
            report["day_warnings"].append("нет поста плоскости юзер-юзер")
    report["warnings"] += len(report["day_warnings"])
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--limit", type=int, default=LIMIT)
    parser.add_argument("--json", action="store_true", help="вывести отчёт JSON")
    args = parser.parse_args(argv)
    try:
        text = args.file.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print("не удалось прочитать файл: {}".format(exc), file=sys.stderr)
        return 2
    report = check(text, args.limit)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for post in report["posts"]:
            sizes = "/".join(str(n) for n in post.get("lengths", []))
            print("{} [{}]".format(post["title"], sizes))
            for e in post["errors"]:
                print("  ОШИБКА: " + e)
            for w in post["warnings"]:
                print("  внимание: " + w)
        for w in report["day_warnings"]:
            print("День — внимание: " + w)
        print("Итого: ошибок {}, предупреждений {}. Живость текста скрипт не проверяет.".format(
            report["errors"], report["warnings"]))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
