from spaceit import fmt
from spaceit.settings import Settings


def test_saved_and_loaded(tmp_path):
    path = tmp_path / "deep" / "settings.json"
    Settings(language="pl", labels=False).save(path)
    assert Settings.load(path) == Settings(language="pl", labels=False, shading=True)


def test_broken_file_gives_defaults(tmp_path):
    path = tmp_path / "settings.json"
    for text in ("{", "[]", '{"language": "de", "labels": "yes"}'):
        path.write_text(text)
        assert Settings.load(path) == Settings()


def test_numbers():
    assert fmt.size(0) == "0 B" and fmt.size(1536) == "1.5 KB" and fmt.size(3 * 1024 ** 4) == "3.0 TB"
    assert fmt.count(1234567) == "1\u2009234\u2009567"
    assert fmt.date(0) == "–" and fmt.date(1e18) == "–"
