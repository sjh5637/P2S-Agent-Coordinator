from pathlib import Path

import pytest

from p2s_coord.config import default_config
from p2s_coord.errors import ConfigError
from p2s_coord.routing import (
    RouteResult,
    _glob_matches,
    route_documents,
    validate_profile_evidence,
)


def _config(*routes):
    config = default_config()
    config["rootInstructionPaths"] = ["AGENTS.md", "docs/root.md"]
    config["documentRoutes"] = list(routes)
    config["verificationProfiles"]["targeted-change"] = {
        "requiredCommands": ["pytest"]
    }
    config["verificationProfiles"]["contract-change"] = {
        "requiredCommands": ["pytest", "ruff check ."]
    }
    return config


def _route(
    *,
    change_type="ui",
    globs=None,
    read=None,
    priority=1,
    update_when="when UI behavior changes",
    profile="targeted-change",
):
    return {
        "changeType": change_type,
        "pathGlobs": ["**"] if globs is None else globs,
        "read": ["docs/ui.md"] if read is None else read,
        "priority": priority,
        "updateWhen": update_when,
        "verificationProfile": profile,
    }


def test_ui_route_preserves_roots_and_caps_conditional_documents() -> None:
    config = _config(
        _route(
            read=["docs/one.md", "docs/two.md", "docs/three.md", "docs/four.md"],
            priority=10,
        )
    )

    result = route_documents(config, "ui", "adjust navigation", ["src/app.py"])

    assert result == RouteResult(
        read_always=("AGENTS.md", "docs/root.md"),
        read_now=("docs/one.md", "docs/two.md", "docs/three.md"),
        update_when=("when UI behavior changes",),
        verification_profile="targeted-change",
        rationale="ui: adjust navigation",
    )


def test_multiple_routes_use_priority_then_canonical_tie_break_and_dedupe() -> None:
    high = _route(
        read=["docs/shared.md", "docs/high.md"],
        priority=20,
        update_when="high",
        profile="contract-change",
    )
    tie_z = _route(
        read=["docs/z.md", "docs/shared.md"], priority=10, update_when="same"
    )
    tie_a = _route(
        read=["docs/a.md", "docs/shared.md"], priority=10, update_when="same"
    )

    first = route_documents(_config(tie_z, high, tie_a), "ui", "change", ["src/x.py"])
    second = route_documents(_config(tie_a, tie_z, high), "ui", "change", ["src/x.py"])

    assert first == second
    assert first.read_now == ("docs/shared.md", "docs/high.md", "docs/a.md")
    assert first.update_when == ("high", "same")
    assert first.verification_profile == "contract-change"


def test_no_match_uses_read_only_without_conditional_documents() -> None:
    result = route_documents(
        _config(_route(change_type="domain-logic")),
        "ui",
        "inspect only",
        ["src/app.py"],
    )

    assert result.read_always == ("AGENTS.md", "docs/root.md")
    assert result.read_now == ()
    assert result.update_when == ()
    assert result.verification_profile == "read-only"


@pytest.mark.parametrize("intent", ["", "   ", "\t\r\n"])
def test_route_rejects_blank_intent(intent: str) -> None:
    with pytest.raises(ConfigError, match="intent"):
        route_documents(_config(), "ui", intent, [])


def test_empty_globs_match_and_windows_paths_match_case_insensitively(
    monkeypatch,
) -> None:
    monkeypatch.setattr("p2s_coord.routing._default_case_insensitive", lambda: True)
    path_route = _route(globs=["LIB/PAGES/**"], read=["docs/path.md"], priority=2)
    unconditional = _route(globs=[], read=["docs/all.md"], priority=1)

    result = route_documents(
        _config(unconditional, path_route),
        "ui",
        "portable",
        [r"lib\pages\Home.dart"],
    )

    assert result.read_now == ("docs/path.md", "docs/all.md")


def test_glob_stars_respect_path_segments_and_globstar_is_recursive() -> None:
    single_star = _route(globs=["src/*.py"], read=["docs/shallow.md"], priority=2)
    globstar = _route(globs=["src/**"], read=["docs/recursive.md"], priority=1)

    result = route_documents(
        _config(single_star, globstar), "ui", "nested", ["src/deep/app.py"]
    )

    assert result.read_now == ("docs/recursive.md",)


@pytest.mark.parametrize(
    ("path", "glob", "expected"),
    [
        ("", "", True),
        ("file.py", "", False),
        ("", "*", False),
        ("file.py", "*", True),
        ("dir/file.py", "*", False),
        ("", "**", True),
        ("dir/file.py", "**", True),
        ("", "**/**", True),
        ("dir/file.py", "**/**", True),
    ],
)
def test_segment_glob_truth_table(path, glob, expected) -> None:
    assert _glob_matches(path, glob) is expected


def test_globstar_matches_a_path_with_more_segments_than_recursion_limit() -> None:
    deep_path = "/".join(["directory"] * 1100 + ["file.py"])

    result = route_documents(
        _config(_route(globs=["**"])), "ui", "deep path", [deep_path]
    )

    assert result.read_now == ("docs/ui.md",)


def test_deep_glob_pattern_matches_without_recursive_evaluation() -> None:
    deep_glob = "/".join(["**"] * 1100)

    result = route_documents(
        _config(_route(globs=[deep_glob])), "ui", "deep glob", ["file.py"]
    )

    assert result.read_now == ("docs/ui.md",)


@pytest.mark.parametrize("path", ["../secret.txt", r"C:\secret.txt", r"\outside"])
def test_requested_paths_reject_ambiguous_or_escaping_paths(path) -> None:
    with pytest.raises(ConfigError, match="outside repository"):
        route_documents(_config(_route()), "ui", "unsafe", [path])


def test_routing_never_opens_document_bodies(monkeypatch) -> None:
    def fail_open(*args, **kwargs):
        raise AssertionError("route_documents must not open routed files")

    monkeypatch.setattr(Path, "open", fail_open)
    result = route_documents(_config(_route()), "ui", "metadata only", ["src/app.py"])

    assert result.read_now == ("docs/ui.md",)


def test_routing_normalizes_metadata_without_any_path_filesystem_calls(
    monkeypatch,
) -> None:
    def fail_filesystem(*args, **kwargs):
        raise AssertionError("routing metadata normalization must be lexical")

    with monkeypatch.context() as blocked:
        for method in (
            "resolve",
            "stat",
            "open",
            "read_text",
            "exists",
            "glob",
            "iterdir",
        ):
            blocked.setattr(Path, method, fail_filesystem)

        result = route_documents(
            _config(_route(globs=[r"src\**"], read=[r"docs\ui.md"])),
            "ui",
            "lexical only",
            [r"src\pages\home.py"],
        )

    assert result.read_now == (r"docs\ui.md",)


def test_route_documents_rejects_malformed_direct_call_config_controlledly() -> None:
    config = _config(_route())
    config["documentRoutes"][0]["priority"] = True

    with pytest.raises(ConfigError, match="priority"):
        route_documents(config, "ui", "bad config", ["src/app.py"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("changeType", None),
        ("changeType", ""),
        ("pathGlobs", None),
        ("pathGlobs", "**"),
        ("pathGlobs", [None]),
        ("read", None),
        ("read", "docs/ui.md"),
        ("read", [None]),
        ("priority", True),
        ("priority", "1"),
        ("updateWhen", None),
        ("updateWhen", ""),
        ("verificationProfile", None),
        ("verificationProfile", "unknown"),
    ],
)
def test_malformed_route_fields_raise_config_error(field, value) -> None:
    route = _route()
    route[field] = value

    with pytest.raises(ConfigError):
        route_documents(_config(route), "ui", "bad route", ["src/app.py"])


def test_non_object_route_raises_config_error() -> None:
    with pytest.raises(ConfigError, match="entries must be objects"):
        route_documents(_config(None), "ui", "bad route", ["src/app.py"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("read", []),
        ("read", [""]),
        ("read", [r"C:\absolute.md"]),
        ("read", ["docs/../secret.md"]),
        ("read", ["docs/bad\x00name.md"]),
        ("pathGlobs", [""]),
        ("pathGlobs", [r"\absolute\**"]),
        ("pathGlobs", ["src/../**"]),
        ("pathGlobs", ["src/bad\x00/**"]),
    ],
)
def test_route_paths_reject_empty_read_traversal_and_nul(field, value) -> None:
    route = _route()
    route[field] = value

    with pytest.raises(ConfigError):
        route_documents(_config(route), "ui", "unsafe route", ["src/app.py"])


@pytest.mark.parametrize(
    "root_paths",
    [
        None,
        "AGENTS.md",
        [None],
        [""],
        ["docs/../AGENTS.md"],
        ["bad\x00root.md"],
        [r"C:\absolute.md"],
    ],
)
def test_malformed_root_instruction_paths_raise_config_error(root_paths) -> None:
    config = _config(_route())
    config["rootInstructionPaths"] = root_paths

    with pytest.raises(ConfigError):
        route_documents(config, "ui", "bad roots", ["src/app.py"])


@pytest.mark.parametrize("limit", [None, True, 0, 3.0, 4, "3"])
def test_malformed_conditional_document_limit_raises_config_error(limit) -> None:
    config = _config(_route())
    config["outputBudget"]["conditionalDocumentLimit"] = limit

    with pytest.raises(ConfigError, match="conditionalDocumentLimit"):
        route_documents(config, "ui", "bad budget", ["src/app.py"])


def test_non_object_output_budget_raises_config_error() -> None:
    config = _config(_route())
    config["outputBudget"] = []

    with pytest.raises(ConfigError, match="outputBudget"):
        route_documents(config, "ui", "bad budget", ["src/app.py"])


def test_profile_evidence_succeeds_in_required_command_order() -> None:
    profile = {"requiredCommands": ["pytest", "ruff check ."]}
    evidence = [
        {
            "command": "ruff check .",
            "executedAt": "2026-09-01T10:00:00Z",
            "exitCode": 0,
        },
        {
            "command": "pytest",
            "executedAt": "2026-09-01T09:00:00Z",
            "exitCode": "0",
        },
    ]

    assert validate_profile_evidence(profile, evidence) == (True, ())


@pytest.mark.parametrize(
    ("exit_code", "expected"),
    [
        ("+0", (True, ())),
        ("-1", (False, ("failed: pytest",))),
        ("-2147483648", (False, ("failed: pytest",))),
        ("2147483648", (False, ("incomplete: pytest",))),
        ("1_0", (False, ("incomplete: pytest",))),
        ("１２", (False, ("incomplete: pytest",))),
        (10**100, (False, ("incomplete: pytest",))),
        ("9" * 5000, (False, ("incomplete: pytest",))),
    ],
)
def test_profile_evidence_bounds_integer_like_exit_codes(exit_code, expected) -> None:
    evidence = [{"command": "pytest", "executedAt": "now", "exitCode": exit_code}]

    assert validate_profile_evidence(
        {"requiredCommands": ["pytest"]}, evidence
    ) == expected


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        ([], ("missing: pytest",)),
        ([{"command": "pytest", "exitCode": 0}], ("incomplete: pytest",)),
        (
            [{"command": "pytest", "executedAt": "now", "exitCode": False}],
            ("incomplete: pytest",),
        ),
        (
            [{"command": "pytest", "executedAt": "now", "exitCode": 2}],
            ("failed: pytest",),
        ),
    ],
)
def test_profile_evidence_reports_missing_incomplete_and_failed(
    evidence, expected
) -> None:
    assert validate_profile_evidence({"requiredCommands": ["pytest"]}, evidence) == (
        False, expected
    )


def test_duplicate_evidence_is_conservatively_incomplete_even_if_records_agree(
) -> None:
    record = {"command": "pytest", "executedAt": "now", "exitCode": 0}

    assert validate_profile_evidence(
        {"requiredCommands": ["pytest"]}, [record, dict(record)]
    ) == (False, ("incomplete: pytest",))


def test_conflicting_duplicate_evidence_cannot_mask_failure() -> None:
    evidence = [
        {"command": "pytest", "executedAt": "first", "exitCode": 1},
        {"command": "pytest", "executedAt": "second", "exitCode": 0},
    ]

    assert validate_profile_evidence(
        {"requiredCommands": ["pytest"]}, evidence
    ) == (False, ("incomplete: pytest",))


def test_profile_without_commands_succeeds() -> None:
    assert validate_profile_evidence({"requiredCommands": []}, []) == (True, ())


@pytest.mark.parametrize(
    ("profile", "evidence"),
    [
        ({}, []),
        ({"requiredCommands": "pytest"}, []),
        ({"requiredCommands": [True]}, []),
        ({"requiredCommands": []}, {}),
        ({"requiredCommands": []}, ["pytest"]),
    ],
)
def test_malformed_profile_or_evidence_raises_config_error(profile, evidence) -> None:
    with pytest.raises(ConfigError):
        validate_profile_evidence(profile, evidence)
