"""Compiles clean fixes on the target kernel, then boots a patched kernel. Needs Linux."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCHES = ROOT / "results" / "patches"
KERNEL = ROOT / "data" / "build" / "linux"
BLUETOOTH = ["net/bluetooth/", "drivers/bluetooth/"]
JOBS = f"-j{os.cpu_count()}"
BOOT_MESSAGE = "OPTIUMOS_USERSPACE_REACHED"


def run(*command: str, cwd: Path = KERNEL, timeout: int = 5400) -> subprocess.CompletedProcess:
    return subprocess.run(
        command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace", timeout=timeout,
    )  # fmt: skip


def must(*command: str, cwd: Path = KERNEL) -> str:
    result = run(*command, cwd=cwd)
    if result.returncode:
        raise SystemExit(f"{' '.join(command)} failed:\n{result.stdout[-3000:]}")
    return result.stdout


def checkout(url: str, sha: str) -> None:
    KERNEL.mkdir(parents=True, exist_ok=True)
    must("git", "init", "--quiet")
    must("git", "fetch", "--quiet", "--depth=1", url, sha)
    must("git", "checkout", "--quiet", "--force", "FETCH_HEAD")


def configure() -> None:
    """Start from defconfig and switch on every Bluetooth option."""
    must("make", "defconfig")
    options = ["BT", "SERIAL_DEV_BUS", "USB", "MMC", "DEVTMPFS"]
    for folder in BLUETOOTH:
        for kconfig in (KERNEL / folder).rglob("Kconfig"):
            options += re.findall(r"^config (BT_\w+)", kconfig.read_text(), re.MULTILINE)
    for option in options:
        must("./scripts/config", "--enable", option)
    must("make", "olddefconfig")


def first_error(output: str) -> str:
    lines = [line for line in output.splitlines() if "error" in line.lower()]
    return (lines or output.splitlines()[-1:] or ["unknown error"])[0][:300]


def compile_patch(entry: dict) -> dict:
    record = {"sha": entry["sha"], "subject": entry["subject"]}
    patch = str(PATCHES / f"{entry['sha']}.patch")
    applied = run("git", "apply", patch)
    if applied.returncode:
        return {**record, "status": "does not apply", "detail": applied.stdout[:300]}
    built = run("make", JOBS, *BLUETOOTH)
    must("git", "apply", "--reverse", patch)
    sources = [name for name in entry["files"] if name.endswith(".c")]
    compiled = [name for name in sources if (KERNEL / name).with_suffix(".o").exists()]
    if built.returncode:
        return {**record, "status": "failed", "detail": first_error(built.stdout)}
    if len(compiled) < len(sources):
        skipped = ", ".join(sorted(set(sources) - set(compiled)))
        return {**record, "status": "not compiled", "detail": f"Not in this config: {skipped}"}
    return {**record, "status": "compiled", "detail": "Built with x86 defconfig plus Bluetooth."}


def make_initramfs() -> Path:
    """A tiny root file system that reports success and powers off."""
    root = KERNEL.parent / "initramfs"
    for folder in ("bin", "proc"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    shutil.copy("/bin/busybox", root / "bin" / "busybox")
    init = root / "init"
    init.write_text(
        "#!/bin/busybox sh\n"
        "/bin/busybox mount -t proc proc /proc\n"
        f"echo {BOOT_MESSAGE} $(/bin/busybox uname -r)\n"
        "/bin/busybox poweroff -f\n"
    )
    init.chmod(0o755)
    image = KERNEL.parent / "initramfs.cpio"
    files = "\n".join(str(p.relative_to(root)) for p in [root, *root.rglob("*")])
    with open(image, "wb") as out:
        subprocess.run(
            ["cpio", "-o", "-H", "newc", "--quiet"],
            cwd=root,
            input=files.encode(),
            stdout=out,
            check=True,
        )
    return image


def boot(name: str) -> dict:
    """Build and boot whatever is in the source tree now."""
    built = run("make", JOBS, "bzImage")
    if built.returncode:
        return {"status": "build failed", "detail": first_error(built.stdout)}
    try:
        log = run(
            *("qemu-system-x86_64", "-m", "2G", "-cpu", "max", "-nographic", "-no-reboot"),
            *("-kernel", "arch/x86/boot/bzImage", "-initrd", str(make_initramfs())),
            *("-append", "console=ttyS0 earlyprintk=serial,ttyS0,115200 panic=-1"),
            timeout=900,
        ).stdout
    except subprocess.TimeoutExpired as error:
        log = (error.stdout or b"").decode(errors="replace")
    print(f"--- {name} boot log ---\n{log[-6000:]}", flush=True)
    found = re.search(rf"{BOOT_MESSAGE} (\S+)", log)
    if not found:
        text = re.sub(r"[^\x20-\x7e\n]", "", log)
        return {"status": "failed", "detail": text[-1500:]}
    return {"status": "booted", "detail": f"Linux {found[1]} reached userspace in QEMU."}


def main() -> None:
    manifest = json.loads((PATCHES / "manifest.json").read_text())
    checkout(manifest["target_url"], manifest["target_sha"])
    configure()
    must("make", JOBS, *BLUETOOTH)  # the unpatched code must build, or failures mean nothing

    results = []
    for entry in manifest["patches"]:
        results.append(compile_patch(entry))
        print(results[-1], flush=True)
    good = [r["sha"] for r in results if r["status"] == "compiled"]
    # Boot without the fixes first, so a failure can be blamed on the right thing.
    unpatched = boot("unpatched")
    used = 0
    for sha in good:
        used += run("git", "apply", str(PATCHES / f"{sha}.patch")).returncode == 0
    booted = {**boot("patched"), "patches": used, "unpatched": unpatched}
    print(booted)
    record = {"target_sha": manifest["target_sha"], "results": results, "boot": booted}
    (ROOT / "results" / "build.json").write_text(json.dumps(record, indent=1) + "\n")


if __name__ == "__main__":
    main()
