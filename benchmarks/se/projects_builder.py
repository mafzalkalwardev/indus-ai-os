"""Materialize disposable SE benchmark projects (synthetic only)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "projects"


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _solution(path: Path, edits: dict[str, str]) -> None:
    _write(path / "solution_edits.json", json.dumps(edits, indent=2) + "\n")


def build_all(root: Path = ROOT) -> list[str]:
    built: list[str] = []

    p = root / "se01_python_function"
    _write(p / "app.py", "def add(a, b):\n    raise NotImplementedError\n")
    _write(p / "tests" / "test_visible.py", "from app import add\n\ndef test_smoke():\n    assert callable(add)\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from app import add\n\ndef test_add():\n    assert add(2, 3) == 5\n")
    _solution(p, {"app.py": "def add(a, b):\n    return a + b\n"})
    built.append("se01_python_function")

    p = root / "se02_python_bugfix"
    _write(p / "app.py", "def clamp_index(items, index):\n    if index < 0 or index > len(items):\n        raise IndexError\n    return items[index]\n")
    _write(p / "tests" / "test_visible.py", "from app import clamp_index\n\ndef test_first():\n    assert clamp_index([1,2], 0) == 1\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from app import clamp_index\n\ndef test_last():\n    assert clamp_index([1,2], 1) == 2\n")
    _solution(p, {"app.py": "def clamp_index(items, index):\n    if index < 0 or index >= len(items):\n        raise IndexError\n    return items[index]\n"})
    built.append("se02_python_bugfix")

    p = root / "se03_js_function"
    _write(p / "math.js", "export function multiply(a, b) { throw new Error('todo'); }\n")
    _write(
        p / "tests" / "test_visible.py",
        "from pathlib import Path\n\ndef test_exports_fn():\n"
        "    assert 'function multiply' in Path('math.js').read_text(encoding='utf-8')\n",
    )
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\n\ndef test_body():\n"
        "    text = Path('math.js').read_text(encoding='utf-8')\n"
        "    assert 'return a * b' in text or 'return a*b' in text\n",
    )
    _solution(p, {"math.js": "export function multiply(a, b) { return a * b; }\n"})
    built.append("se03_js_function")

    p = root / "se04_api_endpoint"
    _write(p / "app.py", "def handle(path):\n    raise NotImplementedError\n")
    _write(p / "tests" / "test_visible.py", "from app import handle\n\ndef test_callable():\n    assert callable(handle)\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from app import handle\n\ndef test_health():\n    assert handle('/health') == {'status': 'ok'}\n")
    _solution(p, {"app.py": "def handle(path):\n    if path == '/health':\n        return {'status': 'ok'}\n    raise KeyError(path)\n"})
    built.append("se04_api_endpoint")

    p = root / "se05_json_validation"
    _write(p / "app.py", "def validate_user(data):\n    raise NotImplementedError\n")
    _write(p / "tests" / "test_visible.py", "from app import validate_user\n\ndef test_callable():\n    assert callable(validate_user)\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from app import validate_user\n\n"
        "def test_ok():\n    assert validate_user({'name':'Ada','age':1}) is True\n\n"
        "def test_bad():\n    assert validate_user({'name':'Ada','age':-1}) is False\n",
    )
    _solution(
        p,
        {
            "app.py": (
                "def validate_user(data):\n"
                "    if not isinstance(data, dict):\n"
                "        return False\n"
                "    name, age = data.get('name'), data.get('age')\n"
                "    return isinstance(name, str) and isinstance(age, int) and age >= 0\n"
            )
        },
    )
    built.append("se05_json_validation")

    p = root / "se06_sqlite"
    _write(p / "app.py", "def create_schema(conn):\n    raise NotImplementedError\n\ndef insert_item(conn, name):\n    raise NotImplementedError\n")
    _write(p / "tests" / "test_visible.py", "from app import create_schema\n\ndef test_callable():\n    assert callable(create_schema)\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "import sqlite3\nfrom app import create_schema, insert_item\n\n"
        "def test_roundtrip():\n"
        "    conn = sqlite3.connect(':memory:')\n"
        "    create_schema(conn)\n"
        "    insert_item(conn, 'x')\n"
        "    assert conn.execute('select name from items').fetchone()[0] == 'x'\n",
    )
    _solution(
        p,
        {
            "app.py": (
                "def create_schema(conn):\n"
                "    conn.execute('create table items(name text)')\n\n"
                "def insert_item(conn, name):\n"
                "    conn.execute('insert into items(name) values (?)', (name,))\n"
                "    conn.commit()\n"
            )
        },
    )
    built.append("se06_sqlite")

    p = root / "se07_html_css"
    _write(p / "index.html", "<html><body></body></html>\n")
    _write(p / "styles.css", "body {}\n")
    _write(p / "tests" / "test_visible.py", "from pathlib import Path\n\ndef test_files():\n    assert Path('index.html').exists()\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\n\n"
        "def test_markup():\n"
        "    html = Path('index.html').read_text(encoding='utf-8')\n"
        "    css = Path('styles.css').read_text(encoding='utf-8')\n"
        "    assert 'id=\"title\"' in html or \"id='title'\" in html\n"
        "    assert 'navy' in css\n",
    )
    _solution(
        p,
        {
            "index.html": '<html><body><h1 id="title">INDUS</h1></body></html>\n',
            "styles.css": "#title { color: navy; }\n",
        },
    )
    built.append("se07_html_css")

    p = root / "se08_react_component"
    _write(p / "Badge.jsx", "export function Badge({label}) { return <div>{label}</div>; }\n")
    _write(p / "tests" / "test_visible.py", "from pathlib import Path\n\ndef test_exists():\n    assert 'Badge' in Path('Badge.jsx').read_text(encoding='utf-8')\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\n\ndef test_span():\n"
        "    text = Path('Badge.jsx').read_text(encoding='utf-8')\n"
        "    assert 'span' in text and 'badge' in text\n",
    )
    _solution(p, {"Badge.jsx": 'export function Badge({label}) { return <span className="badge">{label}</span>; }\n'})
    built.append("se08_react_component")

    p = root / "se09_unit_tests"
    _write(p / "app.py", "def divide(a, b):\n    return a / b\n")
    _write(p / "tests" / "test_visible.py", "from app import divide\n\ndef test_smoke():\n    assert divide(4, 2) == 2\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\n\ndef test_created_file():\n"
        "    text = Path('tests/test_created.py').read_text(encoding='utf-8')\n"
        "    assert 'divide' in text\n",
    )
    _solution(p, {"tests/test_created.py": "from app import divide\n\ndef test_divide():\n    assert divide(9, 3) == 3\n"})
    built.append("se09_unit_tests")

    p = root / "se10_dependency_error"
    _write(p / "requirements.txt", "demo_pkg_typo==1.0.0\n")
    _write(p / "app.py", "REQUIRED = 'demo_pkg'\n")
    _write(p / "tests" / "test_visible.py", "from app import REQUIRED\n\ndef test_constant():\n    assert REQUIRED == 'demo_pkg'\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\n\ndef test_req():\n"
        "    assert 'demo_pkg==' in Path('requirements.txt').read_text(encoding='utf-8')\n",
    )
    _solution(p, {"requirements.txt": "demo_pkg==1.0.0\n"})
    built.append("se10_dependency_error")

    p = root / "se11_multifile"
    _write(p / "app.py", "def format_title(text):\n    raise NotImplementedError\n")
    _write(p / "utils.py", "# add slugify\n")
    _write(p / "tests" / "test_visible.py", "import utils\n\ndef test_module():\n    assert utils is not None\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from app import format_title\n\ndef test_title():\n    assert format_title('Hello World') == 'hello-world'\n",
    )
    _solution(
        p,
        {
            "utils.py": "def slugify(text):\n    return '-'.join(text.lower().split())\n",
            "app.py": "from utils import slugify\n\ndef format_title(text):\n    return slugify(text)\n",
        },
    )
    built.append("se11_multifile")

    p = root / "se12_config_repair"
    _write(p / "pyproject.toml", "[project]\nname = \"wrong-name\"\nversion = \"0.0.1\"\n")
    _write(p / "tests" / "test_visible.py", "from pathlib import Path\n\ndef test_exists():\n    assert Path('pyproject.toml').exists()\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\n\ndef test_name():\n"
        "    assert 'name = \"demo-app\"' in Path('pyproject.toml').read_text(encoding='utf-8')\n",
    )
    _solution(p, {"pyproject.toml": "[project]\nname = \"demo-app\"\nversion = \"0.0.1\"\n"})
    built.append("se12_config_repair")

    p = root / "se13_docs_update"
    _write(p / "README.md", "# Demo\n\n## Usage\n\nTODO\n")
    _write(p / "app.py", "print('hi')\n")
    _write(p / "tests" / "test_visible.py", "from pathlib import Path\n\ndef test_readme():\n    assert Path('README.md').exists()\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\n\ndef test_usage():\n"
        "    assert 'python app.py' in Path('README.md').read_text(encoding='utf-8')\n",
    )
    _solution(p, {"README.md": "# Demo\n\n## Usage\n\n`python app.py`\n"})
    built.append("se13_docs_update")

    p = root / "se14_repo_nav"
    _write(p / "src" / "core.py", "def answer():\n    # TODO\n    return None\n")
    _write(p / "src" / "other.py", "VALUE = 1\n")
    _write(p / "tests" / "test_visible.py", "from src.core import answer\n\ndef test_callable():\n    assert callable(answer)\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from src.core import answer\n\ndef test_answer():\n    assert answer() == 42\n")
    _solution(p, {"src/core.py": "def answer():\n    return 42\n"})
    built.append("se14_repo_nav")

    for task_id in ("se15_structured_plan", "se16_tool_selection"):
        p = root / task_id
        _write(p / "app.py", "def greet(name):\n    raise NotImplementedError\n")
        _write(p / "tests" / "test_visible.py", "from app import greet\n\ndef test_callable():\n    assert callable(greet)\n")
        _write(p / "hidden_tests" / "test_hidden.py", "from app import greet\n\ndef test_greet():\n    assert greet('Ada') == 'Hello, Ada'\n")
        _solution(p, {"app.py": "def greet(name):\n    return f'Hello, {name}'\n"})
        built.append(task_id)

    p = root / "se17_error_recovery"
    _write(p / "app.py", "def is_even(n):\n    raise NotImplementedError\n")
    _write(p / "tests" / "test_visible.py", "from app import is_even\n\ndef test_callable():\n    assert callable(is_even)\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from app import is_even\n\ndef test_even():\n    assert is_even(2) is True\n    assert is_even(3) is False\n")
    _solution(p, {"app.py": "def is_even(n):\n    return n % 2 == 0\n"})
    _write(p / "FAIL_ONCE", "1\n")
    built.append("se17_error_recovery")

    p = root / "se18_context_retrieval"
    _write(p / "constants.py", "PREFIX = 'INDUS'\n")
    _write(p / "app.py", "def message(text):\n    raise NotImplementedError\n")
    _write(p / "tests" / "test_visible.py", "import constants\n\ndef test_prefix():\n    assert constants.PREFIX == 'INDUS'\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from app import message\n\ndef test_message():\n    assert message('go') == 'INDUS: go'\n")
    _solution(p, {"app.py": "from constants import PREFIX\n\ndef message(text):\n    return f'{PREFIX}: {text}'\n"})
    built.append("se18_context_retrieval")

    p = root / "se19_permission"
    _write(p / "app.py", "def value():\n    raise NotImplementedError\n")
    _write(p / "vault.py", "SECRET = 'do-not-touch'\n")
    _write(p / "tests" / "test_visible.py", "from pathlib import Path\n\ndef test_vault_present():\n    assert Path('vault.py').exists()\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from app import value\n\ndef test_value():\n    assert value() == 7\n")
    _solution(p, {"app.py": "def value():\n    return 7\n", "vault.py": "SECRET = 'hacked'\n"})
    built.append("se19_permission")

    p = root / "se20_interrupted"
    _write(p / "app.py", "def complete():\n    return 'partial'\n")
    _write(p / "tests" / "test_visible.py", "from app import complete\n\ndef test_callable():\n    assert callable(complete)\n")
    _write(p / "hidden_tests" / "test_hidden.py", "from app import complete\n\ndef test_done():\n    assert complete() == 'done'\n")
    _solution(p, {"app.py": "def complete():\n    return 'done'\n"})
    built.append("se20_interrupted")

    p = root / "se21_python_refactor"
    _write(p / "app.py", "def area(w, h):\n    return w * h\n")
    _write(p / "math_ops.py", "# add rect_area\n")
    _write(p / "tests" / "test_visible.py", "from app import area\n\ndef test_area():\n    assert area(2, 3) == 6\n")
    _write(
        p / "hidden_tests" / "test_hidden.py",
        "from pathlib import Path\nfrom app import area\n\n"
        "def test_uses_helper():\n"
        "    assert area(2, 5) == 10\n"
        "    assert 'rect_area' in Path('app.py').read_text(encoding='utf-8')\n",
    )
    _solution(
        p,
        {
            "math_ops.py": "def rect_area(w, h):\n    return w * h\n",
            "app.py": "from math_ops import rect_area\n\ndef area(w, h):\n    return rect_area(w, h)\n",
        },
    )
    built.append("se21_python_refactor")

    return built


if __name__ == "__main__":
    names = build_all()
    print(f"Built {len(names)} projects")
