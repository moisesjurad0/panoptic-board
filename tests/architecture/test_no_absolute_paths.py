"""No file of the package may carry a Windows drive path or a user's home path (first barrier against leaks)."""
import re

WINDOWS_DRIVE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/](?![\\/])")
USER_HOME = re.compile(r"(?<![A-Za-z0-9_])/(?:Users|home)/[A-Za-z0-9_.-]+")


def find_absolute_paths(text):
    return [m.group(0) for rx in (WINDOWS_DRIVE, USER_HOME) for m in rx.finditer(text)]


def test_a_windows_drive_path_is_found():
    assert find_absolute_paths(r"root = 'D:\work\repo'")
    assert find_absolute_paths("root = 'C:/Users/x/repo'")


def test_a_user_home_path_is_found():
    assert find_absolute_paths("x = '/Users/ana/board'")
    assert find_absolute_paths("x = '/home/ana/board'")
    assert find_absolute_paths(r"x = 'C:\Users\ana'")


def test_urls_and_ordinary_text_are_not_paths():
    assert not find_absolute_paths("see https://github.com/x/y and http://127.0.0.1:8000/a")
    assert not find_absolute_paths("a ratio of 3:4 and Note: this")
    assert not find_absolute_paths("href='data:image/svg+xml,%3Csvg'")


def test_no_file_of_the_package_has_an_absolute_path(package):
    bad = {}
    for f in package.rglob("*"):
        if f.is_file() and f.suffix in {".py", ".html", ".json", ".js", ".css", ".md", ".toml", ".txt"}:
            hits = find_absolute_paths(f.read_text(encoding="utf-8"))
            if hits:
                bad[str(f.relative_to(package))] = hits
    assert not bad, bad
