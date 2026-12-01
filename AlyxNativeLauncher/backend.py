#!/usr/bin/env python3
"""Native Alyx setup and session management. All Steam downloads use the owner's client."""
from pathlib import Path
import argparse, fcntl, gzip, hashlib, io, json, os, platform, re
import shutil, signal, ssl, struct, subprocess, sys, tarfile, tempfile, time
import urllib.request

RESOURCES = Path(__file__).resolve().parent
PACKAGE = RESOURCES / "package"
STATE = Path.home() / "Library/Application Support/Alyx Native Launcher"
CONFIG = STATE / "settings.json"
DEFAULTS = {"game": str(Path.home() / "Games/Half-Life Alyx Native"),
            "depot": "", "fidelity": "Auto", "language": "english", "options": "-novid"}
PACKAGES = ("libstdc++6 libgcc-s1 libogg0 libatomic1 libpcre2-8-0 libffi8 libmount1 "
            "libblkid1 libselinux1 libglib2.0-0t64 libpng16-16t64 libssl3t64 libudev1 "
            "libexpat1 libzstd1 libuuid1 libbz2-1.0 libdrm2 libbrotli1 libfribidi0 "
            "libpango-1.0-0 libfontconfig1 zlib1g libicu76").split()
CHILD = None


def emit(kind, **values):
    print(json.dumps({"event": kind, **values}), flush=True)


def status(message, progress=None):
    emit("status", message=message, progress=progress)


def settings():
    result = DEFAULTS.copy()
    if CONFIG.exists():
        result.update(json.loads(CONFIG.read_text()))
    return result


def save(config):
    STATE.mkdir(parents=True, exist_ok=True)
    temporary = STATE / "settings.json.new"
    temporary.write_text(json.dumps(config, indent=2) + "\n")
    temporary.replace(CONFIG)


def elf(path):
    try:
        with Path(path).open("rb") as stream:
            header = stream.read(20)
        return header[:6] == b"\x7fELF\x02\x01" and len(header) == 20 and struct.unpack("<H", header[18:])[0] == 183
    except OSError:
        return False


def valid_game(path):
    return (Path(path) / "game/hlvr/pak01_dir.vpk").is_file() and (Path(path) / "game/core/pak01_dir.vpk").is_file()


def valid_depot(path):
    root = Path(path)
    return elf(root / "game/bin/linuxsteamrtarm64/libengine2.so") and (root / "game/hlvr/bin/linuxsteamrtarm64").is_dir()


def steam_root():
    return Path.home() / "Library/Application Support/Steam"


def steam_binary():
    choices = [steam_root() / "Steam.AppBundle/Steam/Contents/MacOS/steam_osx",
               Path("/Applications/Steam.app/Contents/MacOS/steam_osx"),
               Path.home() / "Applications/Steam.app/Contents/MacOS/steam_osx"]
    return next((p for p in choices if p.is_file()), None)


def candidates():
    roots = [steam_root()]
    vdf = steam_root() / "steamapps/libraryfolders.vdf"
    if vdf.exists():
        roots.extend(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text()))
    for volume in Path("/Volumes").iterdir():
        roots.extend([volume / "SteamLibrary", volume / "Steam"])
    return [p / "steamapps/common/Half-Life Alyx" for p in roots]


def inspection():
    config = settings()
    game = Path(config["game"]).expanduser()
    if not valid_game(game):
        found = next((p for p in candidates() if valid_game(p)), None)
        if found:
            game = found
            config["game"] = str(game)
            save(config)
    depot = Path(config["depot"]).expanduser() if config["depot"] else game / ".alyx-native-depot"
    installed = (game / "verantyx/moltenvr-install.json").is_file() and (game / "start.command").is_file() and (game / "verantyx/python/bin/python3").is_file()
    if installed and not valid_depot(depot):
        try:
            depot = Path(json.loads((game / "verantyx/moltenvr-install.json").read_text())["depot"])
        except (KeyError, OSError, ValueError):
            pass
    if valid_depot(depot):
        config["depot"] = str(depot)
        save(config)
    molten = Path.home() / "Library/Application Support/MoltenVR/bin/libmoltenvr_openxr.dylib"
    emit("inspection", config=config, appleSilicon=platform.machine() == "arm64",
         supportedOS=tuple(map(int, platform.mac_ver()[0].split(".")[:2])) >= (14, 2),
         steam=bool(steam_binary()), molten=molten.is_file(), content=valid_game(game),
         depot=valid_depot(depot), installed=installed)


def steam_command(*arguments):
    binary = steam_binary()
    if not binary:
        raise RuntimeError("Install Steam for macOS, sign in, then try again.")
    if subprocess.run(["/usr/bin/pgrep", "-x", "steam_osx"], stdout=subprocess.DEVNULL).returncode:
        raise RuntimeError("Open Steam for macOS and sign in to the account that owns Alyx.")
    subprocess.Popen([str(binary), "-console", *arguments],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


def download_depot(number):
    log = steam_root() / "logs/console_log.txt"
    offset = log.stat().st_size if log.exists() else 0
    manifests = {546561: "8549600223822564366", 546564: "6315778923541000898"}
    steam_command("+download_depot", "546560", str(number), manifests[number])
    deadline = time.monotonic() + 10800
    while time.monotonic() < deadline:
        if log.exists():
            if log.stat().st_size < offset:
                offset = 0
            with log.open("rb") as stream:
                stream.seek(offset)
                data = stream.read().decode("utf-8", errors="replace")
                offset = stream.tell()
            for line in data.splitlines():
                if "Depot download failed" in line or "Missing license" in line or "Access Denied" in line:
                    raise RuntimeError("Steam could not download Alyx. Check ownership and sign-in in Steam, then retry. " + line[-220:])
                if "Depot download complete" in line and f"depot_{number}" in line:
                    roots = [steam_root() / "steamapps/content/app_546560",
                             steam_root() / "Steam.AppBundle/Steam/Contents/MacOS/steamapps/content/app_546560"]
                    result = next((p / f"depot_{number}" for p in roots if (p / f"depot_{number}").is_dir()), None)
                    if result:
                        return result
                if "Downloading depot" in line:
                    status(line.split("]")[-1].strip() + " Steam is downloading; progress is available in its console.")
        time.sleep(1)
    raise RuntimeError("Steam download is taking longer than expected. Check its console and retry when it finishes.")


def download():
    config = settings()
    game = Path(config["game"]).expanduser()
    if not valid_game(game):
        if game.exists() and any(game.iterdir()):
            raise RuntimeError("Choose an empty installation folder or an existing Half-Life Alyx folder.")
        status("Downloading Alyx content through Steam (about 72 GB).")
        content = download_depot(546561)
        if not valid_game(content):
            raise RuntimeError("The downloaded content is incomplete. Verify the download in Steam.")
        game.parent.mkdir(parents=True, exist_ok=True)
        if game.exists():
            game.rmdir()
        status("Moving the downloaded game to the installation folder.")
        shutil.move(str(content), str(game))
    depot = Path(config["depot"]).expanduser() if config["depot"] else game / ".alyx-native-depot"
    if not valid_depot(depot):
        status("Downloading official Linux ARM64 files through Steam (about 180 MB).")
        source = download_depot(546564)
        if not valid_depot(source):
            raise RuntimeError("Steam did not provide the ARM64 Alyx files.")
        depot = game / ".alyx-native-depot"
        for relative in ("game/bin/linuxsteamrtarm64", "game/hlvr/bin/linuxsteamrtarm64"):
            shutil.copytree(source / relative, depot / relative, dirs_exist_ok=True, symlinks=True)
    config.update(game=str(game), depot=str(depot))
    save(config)
    status("Game content and Linux ARM64 files are ready.", 1)


def fetch(url):
    certificate = "/etc/ssl/cert.pem"
    context = ssl.create_default_context(cafile=certificate if Path(certificate).exists() else None)
    with urllib.request.urlopen(url, context=context, timeout=90) as response:
        return response.read()


def deb_data(data):
    if data[:8] != b"!<arch>\n":
        raise RuntimeError("The downloaded Debian archive is invalid.")
    offset = 8
    while offset + 60 <= len(data):
        header = data[offset:offset + 60]
        size = int(header[48:58].strip())
        name = header[:16].decode("ascii").strip().rstrip("/")
        value = data[offset + 60:offset + 60 + size]
        if name.startswith("data.tar"):
            return value
        offset += 60 + size + size % 2
    raise RuntimeError("The Debian package contains no library archive.")


def debian(game):
    destination = game / ".alyx-native-debian"
    marker = destination / "launcher-packages.json"
    if marker.is_file() and (destination / "usr/lib/aarch64-linux-gnu/libstdc++.so.6").exists():
        return destination
    status("Checking required Linux libraries.")
    mirror = "https://deb.debian.org/debian/"
    index = gzip.decompress(fetch(mirror + "dists/trixie/main/binary-arm64/Packages.gz")).decode()
    records = {}
    for block in index.split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if ": " in line and not line.startswith(" "):
                key, value = line.split(": ", 1)
                fields[key] = value
        if fields.get("Package") in PACKAGES:
            records[fields["Package"]] = fields
    missing = set(PACKAGES) - records.keys()
    if missing:
        raise RuntimeError("Required Linux packages were not found: " + ", ".join(sorted(missing)))
    destination.mkdir(parents=True, exist_ok=True)
    for position, name in enumerate(PACKAGES):
        record = records[name]
        status(f"Installing Linux libraries ({position + 1}/{len(PACKAGES)}): {name}", position / len(PACKAGES))
        archive = fetch(mirror + record["Filename"])
        if hashlib.sha256(archive).hexdigest() != record["SHA256"]:
            raise RuntimeError("Downloaded library verification failed. Please retry.")
        with tarfile.open(fileobj=io.BytesIO(deb_data(archive))) as package:
            package.extractall(destination, filter="data")
    marker.write_text(json.dumps({key: value["Version"] for key, value in records.items()}, indent=2))
    return destination


def run_child(arguments, capture_progress=False):
    global CHILD
    STATE.mkdir(parents=True, exist_ok=True)
    log = STATE / "last-operation.log"
    CHILD = subprocess.Popen(arguments, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, errors="replace", start_new_session=True)
    if capture_progress:
        (STATE / "stop-requested.json").unlink(missing_ok=True)
        started = subprocess.check_output(["/bin/ps", "-p", str(CHILD.pid), "-o", "lstart="], text=True).strip()
        (STATE / "session.json").write_text(json.dumps({"pid": CHILD.pid, "started": started}))
    try:
        with log.open("w") as stream:
            written = 0
            for line in CHILD.stdout:
                if written < 262144:
                    stream.write(line)
                    stream.flush()
                    written += len(line.encode("utf-8"))
                match = re.search(r"Preparing graphics: (\d+)/(\d+)", line)
                if match:
                    done, total = map(int, match.groups())
                    status(f"Preparing shaders: {done:,} / {total:,}", done / max(total, 1))
                elif "Graphics ready:" in line:
                    status("Graphics ready. Put on your headset to play.", 1)
                elif "Cache identity verified:" in line:
                    status("Checking the saved shader cache.")
                elif "MoltenVR resolution:" in line:
                    status(line.strip())
                elif line.startswith("Installed."):
                    status("Native runtime installed.", 1)
            code = CHILD.wait()
        requested = STATE / "stop-requested.json"
        stopped = False
        if capture_progress and requested.exists():
            try:
                stopped = json.loads(requested.read_text()).get("pid") == CHILD.pid
            except (OSError, ValueError):
                pass
            requested.unlink(missing_ok=True)
        if code and not stopped:
            tail = log.read_text(errors="replace")[-1400:]
            raise RuntimeError(f"The operation stopped (code {code}).\n{tail}")
    finally:
        if capture_progress:
            (STATE / "session.json").unlink(missing_ok=True)
        CHILD = None


def refresh_save_support(game):
    """Update the migration helper in existing runtimes without reinstalling."""
    runtime = Path(game) / "verantyx"
    if not (runtime / "moltenvr-install.json").is_file():
        raise RuntimeError("Install the native runtime first.")
    helper = runtime / "normalize_save_names.py"
    temporary = helper.with_suffix(".py.new")
    try:
        shutil.copy2(PACKAGE / "normalize_save_names.py", temporary)
        temporary.replace(helper)
    finally:
        temporary.unlink(missing_ok=True)


def install():
    config = settings()
    game, depot = Path(config["game"]).expanduser(), Path(config["depot"]).expanduser()
    if not valid_game(game) or not valid_depot(depot):
        raise RuntimeError("Download or select the game and Linux ARM64 files first.")
    marker = game / "verantyx/launcher-version.txt"
    if marker.is_file() and marker.read_text().strip() in ("1.0.0", "1.0.1") and (game / "verantyx/python/bin/python3").is_file():
        refresh_save_support(game)
        marker.write_text("1.0.1\n")
        status("Native runtime is ready. Save sharing has been updated.", 1)
        return
    libraries = debian(game)
    status("Installing the native runtime, menu fixes and shader preparation.")
    run_child([sys.executable, str(PACKAGE / "install.py"), str(game), str(depot), "--debian", str(libraries)])
    installed = game / "verantyx"
    if not (installed / "python/bin/python3").is_file():
        raise RuntimeError("The standalone Python runtime was not installed.")
    (installed / "launcher-version.txt").write_text("1.0.1\n")
    status("Installation complete. You can now prepare shaders or play.", 1)


def play():
    import shlex
    config = settings()
    game = Path(config["game"]).expanduser()
    launcher = game / "start.command"
    if not launcher.is_file():
        raise RuntimeError("Install the native runtime first.")
    if not (game / "verantyx/python/bin/python3").is_file():
        raise RuntimeError("Click Install Runtime once to upgrade this installation for the standalone launcher.")
    refresh_save_support(game)
    if subprocess.run(["/usr/bin/pgrep", "-x", "steam_osx"], stdout=subprocess.DEVNULL).returncode:
        raise RuntimeError("Open Steam for macOS and sign in before playing.")
    if not (Path.home() / "Library/Application Support/MoltenVR/bin/libmoltenvr_openxr.dylib").is_file():
        raise RuntimeError("Install and open MoltenVR first.")
    options = shlex.split(config["options"])
    if "-language" not in options:
        options.extend(["-language", config["language"]])
    if config["fidelity"] != "Auto":
        options.extend(["+vr_fidelity_level_auto", "0", "+vr_fidelity_level", config["fidelity"]])
    status("Starting Alyx and checking shaders.")
    run_child(["/bin/bash", str(launcher), *options], capture_progress=True)
    status("Alyx has closed.")


def stop():
    file = STATE / "session.json"
    if not file.exists():
        status("No launcher-owned Alyx session is running.")
        return
    session = json.loads(file.read_text())
    pid = int(session["pid"])
    found = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "lstart="], capture_output=True, text=True)
    if found.returncode or found.stdout.strip() != session["started"]:
        file.unlink(missing_ok=True)
        status("Alyx has already closed.")
        return
    status("Closing Alyx and saving its shader cache.")
    (STATE / "stop-requested.json").write_text(json.dumps({"pid": pid}))
    os.kill(pid, signal.SIGTERM)
    for _ in range(45):
        if not file.exists():
            status("Alyx closed.", 1)
            return
        time.sleep(1)
    # A stalled guest cannot process the cooperative quit request.
    os.killpg(pid, signal.SIGKILL)
    file.unlink(missing_ok=True)
    status("The unresponsive session was stopped.")


def interrupted(signum, frame):
    if CHILD and CHILD.poll() is None:
        os.kill(CHILD.pid, signal.SIGTERM)
        return
    raise InterruptedError("The operation was interrupted. Steam downloads continue in Steam.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["inspect", "configure", "download", "install", "play", "stop"])
    for key in DEFAULTS:
        parser.add_argument("--" + key)
    arguments = parser.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    config = settings()
    for key in DEFAULTS:
        value = getattr(arguments, key)
        if value is not None:
            config[key] = value
    if config["fidelity"] not in ["Auto", *map(str, range(9))]:
        raise RuntimeError("Choose Auto or a fidelity level from 0 to 8.")
    if config["language"] not in ("english", "russian"):
        raise RuntimeError("Choose English or Russian.")
    if arguments.action == "inspect":
        inspection()
        return
    save(config)
    if arguments.action == "configure":
        inspection()
        return
    if arguments.action == "stop":
        stop()
        return
    with (STATE / "operation.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another Alyx setup or play session is already running.")
        if platform.machine() != "arm64":
            raise RuntimeError("Native ARM64 Alyx requires a Mac with Apple Silicon.")
        {"download": download, "install": install, "play": play}[arguments.action]()
    emit("done")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        main()
    except Exception as error:
        emit("error", message=str(error))
        sys.exit(1)
