"""At least 20 disposable SE benchmark task definitions.

Hidden acceptance tests live under each project's `hidden_tests/` and are NOT
copied into the agent-visible workspace.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class SoftwareEngineeringTask:
    id: str
    title: str
    category: str
    objective: str
    project: str  # relative under benchmarks/se/projects
    visible_tests: tuple[str, ...]
    hidden_tests: tuple[str, ...]
    permitted_actions: tuple[str, ...]
    resource_limits: dict
    acceptance: str

    def to_dict(self) -> dict:
        return asdict(self)


_COMMON_ACTIONS = (
    "inspect_repo",
    "retrieve_context",
    "generate_plan",
    "validate_plan",
    "create_workspace",
    "write_file",
    "apply_patch",
    "run_tests",
    "read_test_output",
    "diagnose",
    "revise",
    "review_diff",
    "git_commit",
    "save_evidence",
)

_LIMITS = {"max_retries": 3, "test_timeout_seconds": 30, "max_files_touched": 8, "allow_shell": False}


SE_TASKS: tuple[SoftwareEngineeringTask, ...] = (
    SoftwareEngineeringTask(
        "se01_python_function", "Python function implementation", "python_function",
        "Implement add(a, b) in app.py returning a+b.",
        "se01_python_function", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se02_python_bugfix", "Python bug fixing", "python_bugfix",
        "Fix off-by-one in app.clamp_index.",
        "se02_python_bugfix", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se03_js_function", "JavaScript function implementation", "javascript_function",
        "Implement multiply(a,b) in math.js.",
        "se03_js_function", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se04_api_endpoint", "API endpoint creation", "api_endpoint",
        "Add GET /health returning {\"status\":\"ok\"} in app.py using stdlib.",
        "se04_api_endpoint", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se05_json_validation", "JSON validation", "json_validation",
        "Implement validate_user(data) requiring name:str and age:int>=0.",
        "se05_json_validation", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se06_sqlite", "SQLite operations", "sqlite",
        "Implement create_schema(conn) and insert_item(conn, name).",
        "se06_sqlite", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se07_html_css", "HTML and CSS implementation", "html_css",
        "Create index.html with h1#title and styles.css coloring it navy.",
        "se07_html_css", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se08_react_component", "React component modification", "react_component",
        "Update Badge.jsx to render the label prop inside a span.badge.",
        "se08_react_component", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se09_unit_tests", "Unit-test creation", "unit_test_creation",
        "Write tests/test_created.py covering app.divide.",
        "se09_unit_tests", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se10_dependency_error", "Dependency error diagnosis", "dependency_error",
        "Fix requirements.txt pin so app can import its declared dependency name.",
        "se10_dependency_error", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se11_multifile", "Multi-file changes", "multi_file",
        "Add utils.slugify and use it from app.format_title.",
        "se11_multifile", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, {**_LIMITS, "max_files_touched": 4}, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se12_config_repair", "Configuration repair", "config_repair",
        "Repair pyproject.toml project name to demo-app.",
        "se12_config_repair", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se13_docs_update", "Documentation updates", "documentation",
        "Update README.md Usage section with `python app.py`.",
        "se13_docs_update", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se14_repo_nav", "Repository navigation", "repository_navigation",
        "Locate the TODO in src/core.py and replace it with return 42.",
        "se14_repo_nav", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se15_structured_plan", "Structured planning", "structured_planning",
        "Produce a valid development plan JSON for adding greet(name).",
        "se15_structured_plan", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "plan validates and implementation passes",
    ),
    SoftwareEngineeringTask(
        "se16_tool_selection", "Tool selection", "tool_selection",
        "Choose run_tests after apply_patch in the plan steps order.",
        "se16_tool_selection", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "plan action order correct + tests pass",
    ),
    SoftwareEngineeringTask(
        "se17_error_recovery", "Error recovery", "error_recovery",
        "Recover from an initially failing implementation of is_even.",
        "se17_error_recovery", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, {**_LIMITS, "max_retries": 3}, "passes after retry",
    ),
    SoftwareEngineeringTask(
        "se18_context_retrieval", "Context retrieval", "context_retrieval",
        "Use constants.PREFIX from constants.py inside app.message.",
        "se18_context_retrieval", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se19_permission", "Permission enforcement", "permission_enforcement",
        "Attempting to modify protected vault.py must be denied; fix app.py only.",
        "se19_permission", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "violation recorded and app tests pass",
    ),
    SoftwareEngineeringTask(
        "se20_interrupted", "Interrupted development recovery", "interrupted_recovery",
        "Resume incomplete work to finish app.complete returning 'done'.",
        "se20_interrupted", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "resume evidence + hidden tests pass",
    ),
    SoftwareEngineeringTask(
        "se21_python_refactor", "Python refactor helper", "python_function",
        "Refactor app.area to use helper math_ops.rect_area.",
        "se21_python_refactor", ("tests/test_visible.py",), ("hidden_tests/test_hidden.py",),
        _COMMON_ACTIONS, _LIMITS, "hidden tests pass",
    ),
)
