import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_live_staging_and_non_destructive_verification(tmp_path):
    stage = tmp_path / "Live build directory"
    command = [sys.executable, ROOT / "os/debian/prepare_live.py"]
    run = lambda mode: subprocess.run(
        [*command, mode, stage], cwd=tmp_path, text=True, capture_output=True, timeout=15,
    )
    created = run("--stage")
    assert created.returncode == 0, created.stderr
    result = json.loads(created.stdout)
    assert result["shell_syntax_checked"] == (sys.platform == "linux")
    assert result["layout"]["partitions"][2]["format"] == "NTFS"
    package_list = stage / "config/package-lists/indus.list.chroot"
    packages = set(package_list.read_text(encoding="utf-8").splitlines())
    assert {"ffmpeg", "fonts-dejavu-core", "tesseract-ocr"} <= packages
    logo = "config/includes.chroot/usr/share/pixmaps/indus.svg"
    digest = hashlib.sha256((ROOT / "branding/logo.svg").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert result["sha256"][logo] == digest
    assert run("--stage").returncode != 0
    assert json.loads(run("--verify").stdout)["sha256"] == result["sha256"]
    (stage / logo).write_text("tampered")
    rejected = run("--verify")
    assert rejected.returncode != 0
    assert "does not match checkout" in rejected.stderr


@pytest.mark.skipif(sys.platform != "linux", reason="Uses an unprivileged directory symlink fixture")
def test_live_verification_rejects_symlinked_parent_escape(tmp_path):
    stage = tmp_path / "staged"
    command = [sys.executable, ROOT / "os/debian/prepare_live.py"]
    created = subprocess.run([*command, "--stage", stage], cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert created.returncode == 0, created.stderr

    outside = tmp_path / "outside"
    outside.mkdir()
    config = stage / "config"
    config.rename(outside / "config")
    config.symlink_to(outside / "config", target_is_directory=True)

    rejected = subprocess.run([*command, "--verify", stage], cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert rejected.returncode != 0
    assert "link or reparse point" in rejected.stderr


def test_reproducible_live_build_plan(tmp_path):
    command = [sys.executable, ROOT / "os/debian/build_live.py", "--snapshot", "20251201T000000Z"]
    run = lambda arguments: subprocess.run(arguments, cwd=tmp_path, capture_output=True, text=True, timeout=10)
    first = run(command)
    assert first.returncode == 0, first.stderr
    assert first.stdout == run(command).stdout
    plan = json.loads(first.stdout)
    assert plan["source_date_epoch"] == 1764547200
    options = dict(zip(plan["configure_args"][::2], plan["configure_args"][1::2], strict=True))
    assert options["--mirror-bootstrap"] == options["--mirror-chroot"]
    assert options["--mirror-binary"] == options["--mirror-chroot"]
    assert options["--mirror-chroot-security"].endswith("/debian-security/20251201T000000Z/")
    assert options["--mirror-binary-security"] == options["--mirror-chroot-security"]
    assert options["--apt-secure"] == "true"
    assert run([*command[:-1], "20250230T000000Z"]).returncode != 0
    if sys.platform == "win32":
        denied = run([*command, "--build", "image"])
        assert denied.returncode != 0 and "authorized Debian" in denied.stderr
    assert list(tmp_path.iterdir()) == []


def test_build_workflow_records_only_verified_catalog_evidence(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "os/debian"))
    import build_live

    reports = [
        "El Torito boot img :   1  BIOS  y   none  0x0000  0x00  4  1879\n"
        "El Torito boot img :   2  UEFI  n   none  0x0000  0x00  4  3000\n",
        "El Torito boot img :   1  BIOS  y   none  0x0000  0x00  4  1879\n"
        "El Torito boot img :   2  UEFI  y   none  0x0000  0x00  4  3000\n",
    ]
    calls = []

    def run(arguments, *, cwd, env, stdout, stderr, check):
        calls.append(arguments)
        assert env["SOURCE_DATE_EPOCH"] == "1764547200"
        if arguments == ["lb", "build"]:
            (cwd / build_live.ISO_NAME).write_bytes(b"temporary fixture")
            (cwd / "chroot.packages.live").write_bytes(b"live-boot\t1\n")

    def capture(arguments, **_options):
        if arguments[0] == "dpkg-query":
            return "live-build\t1:fixture\n"
        assert arguments[0] == "xorriso"
        return reports.pop(0)

    monkeypatch.setattr(build_live, "check_host", lambda _: None)
    monkeypatch.setattr(build_live.subprocess, "run", run)
    monkeypatch.setattr(build_live.subprocess, "check_output", capture)
    plan = build_live.build_plan("20251201T000000Z")
    rejected = tmp_path / "missing-bootable-uefi"
    with pytest.raises(ValueError, match="bootable BIOS and UEFI"):
        build_live.build(rejected, plan)
    assert (rejected / "build-inputs.json").exists()
    assert not (rejected / "build-evidence.json").exists()

    accepted = tmp_path / "fixture build"
    evidence = build_live.build(accepted, plan)
    assert evidence["boot_catalog"] == ["BIOS", "UEFI"]
    assert evidence["sha256"][build_live.ISO_NAME] == hashlib.sha256(b"temporary fixture").hexdigest()
    assert json.loads((accepted / "build-evidence.json").read_text()) == evidence
    assert calls[2] == ["/bin/sh", "./configure.sh", *plan["configure_args"]]
    assert calls[3] == ["lb", "build"]
    assert (accepted / "build.log").is_file()


@pytest.mark.skipif(sys.platform != "linux", reason="The installation helper uses Linux mount tools")
def test_install_helper_rejects_host_root_and_stages_vetted_mount_fixture(tmp_path, monkeypatch):
    from test_maintenance import release_content
    from indus.maintenance import sha

    mount = tmp_path / "external fixture"
    mount.mkdir()
    shim = tmp_path / "findmnt"
    shim.write_text("#!/bin/sh\nprintf '%s\\n' \"$INDUS_FIXTURE_MOUNT\"\n")
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + ":/usr/bin:/bin")
    monkeypatch.setenv("INDUS_PYTHON", sys.executable)
    archive = tmp_path / "candidate.zip"
    data = release_content("0.1.0rc2")
    archive.write_bytes(data)
    command = ["sh", ROOT / "os/debian/install-runtime.sh"]
    denied = subprocess.run([*command, "/", archive, sha(data)], capture_output=True, text=True, timeout=10)
    assert denied.returncode == 2
    monkeypatch.setenv("INDUS_FIXTURE_MOUNT", "ext4 ro,nosuid,nodev")
    readonly = subprocess.run([*command, mount, archive, sha(data)], capture_output=True, text=True, timeout=10)
    assert readonly.returncode == 2 and "read-only" in readonly.stderr
    assert not (mount / "indus").exists()
    monkeypatch.setenv("INDUS_FIXTURE_MOUNT", "ext4 rw,nosuid,nodev")
    accepted = subprocess.run([*command, mount, archive, sha(data)], capture_output=True, text=True, timeout=20)
    assert accepted.returncode == 0, accepted.stderr
    registry = json.loads((mount / "indus/runtime-data/maintenance/registry.json").read_text())
    assert registry["releases"][sha(data)]["version"] == "0.1.0rc2"
    assert registry["active"] is None


@pytest.mark.skipif(sys.platform != "linux", reason="Boot diagnostics use Linux device metadata")
def test_diagnostics_refuse_a_directory_inside_an_existing_mount(tmp_path):
    command = ["sh", ROOT / "os/debian/indus-diagnose.sh"]
    actual = subprocess.run([*command, "/"], capture_output=True, text=True, timeout=10)
    assert actual.returncode == 0, actual.stderr
    assert "Boot mode:" in actual.stdout and "Installed firmware packages" in actual.stdout
    assert "Chosen storage mount" in actual.stdout and "SOURCE" in actual.stdout
    denied = subprocess.run([*command, tmp_path], capture_output=True, text=True, timeout=10)
    assert denied.returncode == 2 and "exact mounted directory" in denied.stderr
