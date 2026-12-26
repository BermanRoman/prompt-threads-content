"""Проверки скрипта постов и целостности библиотеки, без сети."""

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_posts  # noqa: E402


def day(*posts):
    return "# План дня\n\n<!-- комментарий -->\n\n## Состояние\n\n- Этап: текст\n\n" + "\n".join(posts)


def post(n, body, tag="Работа", hyp="гипотеза: проверка | читать по: ответы"):
    service = "> время: 09:00 | плоскость: юзер-юзер\n"
    if hyp:
        service += "> " + hyp + "\n"
    if tag is not None:
        service += "> тег: " + tag + "\n"
    return "## Пост {}\n\n{}\n{}\n".format(n, service, body)


class CheckPosts(unittest.TestCase):
    def test_clean_day(self):
        r = check_posts.check(day(post(1, "Колитесь, какая была первая зарплата?")))
        self.assertEqual(r["errors"], 0)
        self.assertEqual(r["posts"][0]["warnings"], [])

    def test_limit_counts_blank_lines(self):
        body = "а" * 249 + "\n\n" + "б" * 249  # 500 с пустой строкой
        self.assertEqual(check_posts.check(day(post(1, body)))["errors"], 0)
        body = "а" * 250 + "\n\n" + "б" * 249  # 501
        self.assertEqual(check_posts.check(day(post(1, body)))["errors"], 1)

    def test_thread_messages_counted_separately(self):
        body = "а" * 480 + "\n\n---\n\n" + "б" * 480
        r = check_posts.check(day(post(1, body)))
        self.assertEqual(r["errors"], 0)
        self.assertEqual(r["posts"][0]["lengths"], [480, 480])

    def test_service_lines_not_counted(self):
        r = check_posts.check(day(post(1, "Коротко.", hyp="гипотеза: " + "х" * 600)))
        self.assertEqual(r["posts"][0]["lengths"], [8])

    def test_url_is_error(self):
        r = check_posts.check(day(post(1, "Подробнее на example.ru")))
        self.assertTrue(any("ссылка" in e for e in r["posts"][0]["errors"]))

    def test_exactly_one_tag(self):
        self.assertEqual(check_posts.check(day(post(1, "Текст.", tag=None)))["errors"], 1)
        self.assertEqual(check_posts.check(day(post(1, "Текст.", tag="Работа, Бизнес")))["errors"], 1)

    def test_markers_and_patterns_warn(self):
        r = check_posts.check(day(post(1, "Важно отметить, что это не просто работа, а призвание.")))
        self.assertEqual(r["errors"], 0)
        joined = " ".join(r["posts"][0]["warnings"])
        self.assertIn("важно отметить", joined)
        self.assertIn("не X, а Y", joined)

    def test_missing_hypothesis_warns(self):
        r = check_posts.check(day(post(1, "Текст.", hyp=None)))
        self.assertIn("нет строки «гипотеза:»", r["posts"][0]["warnings"])

    def test_heading_inside_post_does_not_truncate(self):
        r = check_posts.check(day(post(1, "Начало.\n#1 в списке\n" + "х" * 600)))
        self.assertEqual(r["errors"], 1)

    def test_pin_is_checked(self):
        pin = "## Закреп\n\n> тег: Работа\n\n" + "х" * 900 + "\n"
        r = check_posts.check(day(post(1, "Текст."), pin))
        self.assertEqual(r["errors"], 1)

    def test_url_variants(self):
        for text in ("Пиши на сайт.рф", "Канал t.me/abc", "Смотри example.pro"):
            with self.subTest(text=text):
                self.assertEqual(check_posts.check(day(post(1, text)))["errors"], 1)
        self.assertEqual(check_posts.check(day(post(1, "Работал в Node.me три года.")))["errors"], 0)

    def test_marker_word_boundaries(self):
        r = check_posts.check(day(post(1, "Появляется сколько знаков признаков.")))
        self.assertEqual(r["posts"][0]["warnings"], [])
        r = check_posts.check(day(post(1, "Это знаковый день.")))
        self.assertTrue(r["posts"][0]["warnings"])

    def test_reverse_contrast_warns(self):
        r = check_posts.check(day(post(1, "Держала договорённость, а не характер.")))
        self.assertIn("не X, а Y", " ".join(r["posts"][0]["warnings"]))

    def test_day_level_warnings(self):
        six = day(*[post(n, "Текст {}.".format(n)) for n in range(1, 7)])
        self.assertEqual(check_posts.check(six)["day_warnings"], [])
        r = check_posts.check(day(post(1, "Текст.")))
        self.assertTrue(any("не меньше 6" in w for w in r["day_warnings"]))
        r = check_posts.check(day(post(1, "Текст.").replace("юзер-юзер", "юзер-игра")))
        self.assertTrue(any("юзер-юзер" in w for w in r["day_warnings"]))

    def test_no_posts_is_error(self):
        self.assertEqual(check_posts.check("# Пусто\n")["errors"], 1)

    def test_template_parses(self):
        r = check_posts.check((ROOT / "templates" / "day.md").read_text(encoding="utf-8"))
        self.assertEqual(r["errors"], 0)
        self.assertEqual(len(r["posts"]), 2)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.md"
            good.write_text(day(post(1, "Текст.")), encoding="utf-8")
            bad = Path(tmp) / "bad.md"
            bad.write_text(day(post(1, "х" * 501)), encoding="utf-8")
            script = str(ROOT / "scripts" / "check_posts.py")
            self.assertEqual(subprocess.run([sys.executable, script, str(good)], capture_output=True).returncode, 0)
            self.assertEqual(subprocess.run([sys.executable, script, str(bad)], capture_output=True).returncode, 1)


class Library(unittest.TestCase):
    def markdown_files(self):
        return [p for p in ROOT.rglob("*.md") if ".git" not in p.parts and "runs" not in p.parts]

    def test_relative_links_exist(self):
        broken = []
        for path in self.markdown_files():
            text = path.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
                if re.match(r"[a-z]+:", target):
                    continue
                if not (path.parent / target).exists():
                    broken.append("{}: {}".format(path.relative_to(ROOT), target))
        self.assertEqual(broken, [])

    def test_roles_listed_in_workflow_exist(self):
        workflow = (ROOT / "workflow.md").read_text(encoding="utf-8")
        for role in ("writer", "editor", "target-reader", "scout", "analyst", "breaker"):
            self.assertIn("roles/{}.md".format(role), workflow)
            self.assertTrue((ROOT / "roles" / (role + ".md")).is_file())

    def test_no_hidden_characters(self):
        bad = re.compile("[\\u200b-\\u200f\\u2060\\ufeff\\u00ad\\u202a-\\u202e]")
        offenders = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*")
                     if p.is_file() and ".git" not in p.parts and p.suffix in (".md", ".py", ".js", ".json")
                     and bad.search(p.read_text(encoding="utf-8"))]
        self.assertEqual(offenders, [])

    def test_methodology_sections(self):
        text = (ROOT / "methodology.md").read_text(encoding="utf-8")
        numbers = [int(n) for n in re.findall(r"^# Раздел (\d+)\.", text, flags=re.M)]
        self.assertEqual(numbers, list(range(1, 13)))


if __name__ == "__main__":
    unittest.main()
