import importlib.util
import io
from pathlib import Path
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "package_release.py"
SPEC = importlib.util.spec_from_file_location("indus_package_release", SCRIPT)
package_release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package_release)


def test_web_text_assets_are_normalized_but_binary_assets_are_preserved(tmp_path, monkeypatch):
    monkeypatch.setattr(package_release, "ROOT", tmp_path)
    bundle = tmp_path / "frontend" / "dist" / "assets" / "app.js"
    bundle.parent.mkdir(parents=True)
    bundle.write_bytes(b"const app = 1;\r\nstart(app);\r\n")
    page = tmp_path / "frontend" / "dist" / "index.html"
    page.write_bytes(b"<html>\r\n<body></body>\r\n</html>")
    packages = tmp_path / "os" / "debian" / "packages.list.chroot"
    packages.parent.mkdir(parents=True)
    packages.write_bytes(b"base-files\r\npython3\r\n")
    font = tmp_path / "frontend" / "dist" / "assets" / "font.woff2"
    font.write_bytes(b"\x00\r\n\xff")

    assert package_release.read(bundle) == b"const app = 1;\nstart(app);\n"
    assert package_release.read(page) == b"<html>\n<body></body>\n</html>"
    assert package_release.read(packages) == b"base-files\npython3\n"
    assert package_release.read(font) == b"\x00\r\n\xff"


def test_archive_bytes_are_stable_and_do_not_depend_on_compression():
    payload = {"branding/logo.svg": b"<svg/>\n", "frontend/app.js": b"start();\n"}
    first = package_release.archive_bytes(payload)
    second = package_release.archive_bytes(payload)

    assert first == second
    with zipfile.ZipFile(io.BytesIO(first)) as built:
        assert all(item.compress_type == zipfile.ZIP_STORED for item in built.infolist())
