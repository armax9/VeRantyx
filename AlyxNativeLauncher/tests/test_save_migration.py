"""Black-box save migration regressions; no installed games are touched."""
import importlib.util
import errno
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = PROJECT_ROOT / "normalize_save_names.py"
if not MODULE_PATH.is_file():
    MODULE_PATH = PROJECT_ROOT / "Resources/package/normalize_save_names.py"
SPEC = importlib.util.spec_from_file_location("alyx_save_migration", MODULE_PATH)
saves = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(saves)


class SaveMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="alyx-save-test-")
        self.addCleanup(self.temporary.cleanup)
        self.game = Path(self.temporary.name) / "Half-Life Alyx"
        self.hlvr = self.game / "game/hlvr"
        self.canonical = self.hlvr / "save"
        self.runtime = self.game / "verantyx"
        self.native = self.runtime / "native-game/game/hlvr/save"
        self.backups = self.game / "verantyx-save-backups"
        self.hlvr.mkdir(parents=True)
        self.native.parent.mkdir(parents=True)

    def write(self, root, relative, contents):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        return path

    def prepare(self):
        return saves.prepare_saves(self.game, self.runtime)

    def steam(self):
        root = Path(self.temporary.name) / "Native Steam"
        (root / "steamapps").mkdir(parents=True, exist_ok=True)
        return root

    def manifest(self, library, name, appid="546560"):
        self.write(library, "steamapps/appmanifest_546560.acf",
                   ('"AppState" { "appid" "' + appid + '" "installdir" "' + name + '" }').encode())
        return library / "steamapps/common" / name / "game/hlvr/save"

    def assert_alias(self, alias):
        self.assertTrue(alias.is_symlink())
        self.assertTrue(os.path.samefile(alias, self.canonical))

    def assert_shared(self):
        self.assertTrue(self.canonical.is_dir())
        self.assertTrue(self.native.is_symlink())
        self.assertTrue(os.path.samefile(self.native, self.canonical))

    def archived(self, relative, contents):
        if not self.backups.exists():
            return False
        for path in self.backups.rglob(Path(relative).name):
            if path.is_file() and path.read_bytes() == contents:
                # The complete relative layout must survive, not a flat pile of files.
                if path.as_posix().endswith("/" + relative):
                    return True
        return False

    def require_case_sensitive(self):
        probe = self.game / "CaseProbe"
        probe.mkdir()
        if (self.game / "caseprobe").exists():
            self.skipTest("Distinct case-collision fixtures require a case-sensitive filesystem")

    def test_existing_shared_link_is_an_idempotent_noop(self):
        saved = self.write(self.canonical, "s0/manual.sav", b"existing shared save")
        self.native.symlink_to(self.canonical, target_is_directory=True)
        before = (saved.stat().st_mtime_ns, self.native.lstat().st_mtime_ns)
        self.prepare()
        self.prepare()
        self.assert_shared()
        self.assertEqual(saved.read_bytes(), b"existing shared save")
        self.assertEqual(before, (saved.stat().st_mtime_ns, self.native.lstat().st_mtime_ns))
        self.assertFalse(self.backups.exists())

    def test_empty_first_launch_then_normal_windows_import(self):
        self.prepare()
        self.assert_shared()
        self.write(self.canonical, "S0/quick.sav", b"copied after installation")
        self.write(self.canonical, "S0/quick.jpg", b"thumbnail")
        self.prepare()
        self.assert_shared()
        self.assertEqual((self.native / "s0/quick.sav").read_bytes(), b"copied after installation")
        self.assertEqual((self.native / "s0/quick.jpg").read_bytes(), b"thumbnail")
        self.assertIn("s0", [p.name for p in self.canonical.iterdir()])
        self.assertNotIn("S0", [p.name for p in self.canonical.iterdir()])

    def test_native_only_moves_complete_tree_to_canonical(self):
        entries = {
            "S-1/quick.sav": b"native save",
            "S-1/quick.jpg": b"native thumbnail",
            "S-1/personal.cfg": b"slot metadata",
            "personal.cfg": b"root metadata",
            "autosave.sav": b"autosave",
            "autosave.jpg": b"autosave thumbnail",
            "steam_autocloud.vdf": b"cloud metadata",
            "steamvr_quit.sav": b"quit save",
            "temp.jpg": b"temporary thumbnail",
        }
        for relative, contents in entries.items():
            self.write(self.native, relative, contents)
        self.prepare()
        self.assert_shared()
        for relative, contents in entries.items():
            self.assertEqual((self.canonical / relative.replace("S-1/", "s-1/")).read_bytes(), contents)

    def test_windows_only_is_shared_without_discarding_sibling_metadata(self):
        entries = {"S0/save.sav": b"save", "S0/save.jpg": b"jpg",
                   "S0/personal.cfg": b"slot", "personal.cfg": b"root",
                   "steam_autocloud.vdf": b"cloud"}
        for relative, contents in entries.items():
            self.write(self.canonical, relative, contents)
        self.prepare()
        self.assert_shared()
        for relative, contents in entries.items():
            self.assertEqual((self.native / relative.replace("S0/", "s0/")).read_bytes(), contents)

    def test_conflicting_native_slot_is_archived_without_mixing_campaigns(self):
        self.write(self.canonical, "s0/shared.sav", b"Windows campaign")
        self.write(self.canonical, "s0/shared.jpg", b"Windows thumbnail")
        self.write(self.canonical, "personal.cfg", b"Windows root metadata")
        self.write(self.native, "s0/shared.sav", b"native campaign")
        self.write(self.native, "s0/native-only.sav", b"same slot other campaign")
        self.write(self.native, "s0/personal.cfg", b"native slot metadata")
        self.write(self.native, "s1/other.sav", b"nonconflicting whole slot")
        self.write(self.native, "personal.cfg", b"native root metadata")
        self.prepare()
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/shared.sav").read_bytes(), b"Windows campaign")
        self.assertEqual((self.canonical / "s0/shared.jpg").read_bytes(), b"Windows thumbnail")
        self.assertFalse((self.canonical / "s0/native-only.sav").exists())
        self.assertFalse((self.canonical / "s0/personal.cfg").exists())
        self.assertEqual((self.canonical / "s1/other.sav").read_bytes(), b"nonconflicting whole slot")
        self.assertEqual((self.canonical / "personal.cfg").read_bytes(), b"Windows root metadata")
        for relative, contents in {"s0/shared.sav": b"native campaign",
                                   "s0/native-only.sav": b"same slot other campaign",
                                   "s0/personal.cfg": b"native slot metadata",
                                   "personal.cfg": b"native root metadata"}.items():
            self.assertTrue(self.archived(relative, contents), relative)

    def test_identical_common_files_allow_missing_slot_entries(self):
        self.write(self.canonical, "s0/same.sav", b"same campaign")
        self.write(self.native, "s0/same.sav", b"same campaign")
        self.write(self.native, "s0/same.jpg", b"missing thumbnail")
        self.write(self.native, "s0/personal.cfg", b"missing metadata")
        self.prepare()
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/same.jpg").read_bytes(), b"missing thumbnail")
        self.assertEqual((self.canonical / "s0/personal.cfg").read_bytes(), b"missing metadata")

    def test_newer_native_timestamp_does_not_override_canonical_priority(self):
        canonical = self.write(self.canonical, "s0/same.sav", b"Windows wins")
        native = self.write(self.native, "s0/same.sav", b"native preserved")
        os.utime(canonical, (1_000_000_000, 1_000_000_000))
        os.utime(native, (1_900_000_000, 1_900_000_000))
        self.prepare()
        self.assertEqual((self.canonical / "s0/same.sav").read_bytes(), b"Windows wins")
        self.assertTrue(self.archived("s0/same.sav", b"native preserved"))

    def test_repeated_launch_does_not_create_more_archives_or_change_files(self):
        self.write(self.canonical, "s0/manual.sav", b"Windows")
        self.write(self.native, "s0/manual.sav", b"native")
        self.prepare()
        before = sorted(p.relative_to(self.backups).as_posix() for p in self.backups.rglob("*"))
        for _ in range(3):
            self.prepare()
        self.assert_shared()
        self.assertEqual(before, sorted(p.relative_to(self.backups).as_posix() for p in self.backups.rglob("*")))
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows")

    def test_uppercase_root_and_slot_names_are_really_lowercased(self):
        upper = self.hlvr / "SAVE"
        self.write(upper, "S0/save.sav", b"slot zero")
        self.write(upper, "S-1/save.sav", b"autosave slot")
        self.prepare()
        self.assert_shared()
        self.assertIn("save", [p.name for p in self.hlvr.iterdir()])
        self.assertNotIn("SAVE", [p.name for p in self.hlvr.iterdir()])
        self.assertEqual(sorted(p.name for p in self.canonical.iterdir()), ["s-1", "s0"])

    def test_distinct_case_root_collision_keeps_priority_and_preserves_backup(self):
        self.require_case_sensitive()
        self.write(self.canonical, "s0/manual.sav", b"lowercase wins")
        self.write(self.hlvr / "Save", "S0/manual.sav", b"uppercase preserved")
        self.write(self.hlvr / "Save", "S1/other.sav", b"missing slot")
        self.prepare()
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"lowercase wins")
        self.assertEqual((self.canonical / "s1/other.sav").read_bytes(), b"missing slot")
        self.assertTrue(self.archived("S0/manual.sav", b"uppercase preserved") or
                        self.archived("s0/manual.sav", b"uppercase preserved"))

    def test_distinct_case_slot_collision_is_not_merged_across_campaigns(self):
        self.require_case_sensitive()
        self.write(self.canonical, "s0/manual.sav", b"lowercase wins")
        self.write(self.canonical, "S0/manual.sav", b"uppercase preserved")
        self.write(self.canonical, "S0/unique.sav", b"other campaign")
        self.prepare()
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"lowercase wins")
        self.assertFalse((self.canonical / "s0/unique.sav").exists())
        self.assertTrue(self.archived("S0/manual.sav", b"uppercase preserved") or
                        self.archived("s0/manual.sav", b"uppercase preserved"))

    def test_slot_case_collision_preserves_whole_slot_on_case_insensitive_hosts(self):
        # Present a distinct physical directory as S0 so the real collision branch
        # also runs on macOS's usual case-insensitive APFS filesystem.
        upper = self.canonical / "upper-slot-fixture"
        self.write(self.canonical, "s0/manual.sav", b"lowercase wins")
        self.write(upper, "manual.sav", b"uppercase preserved")
        self.write(upper, "unique.sav", b"other campaign")
        original_name = Path.name
        logical_name = property(lambda path: "S0" if str(path) == str(upper)
                                else original_name.fget(path))
        with mock.patch.object(Path, "name", new=logical_name):
            self.prepare()
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"lowercase wins")
        self.assertFalse((self.canonical / "s0/unique.sav").exists())
        self.assertTrue(self.archived("S0/manual.sav", b"uppercase preserved"))
        self.assertTrue(self.archived("S0/unique.sav", b"other campaign"))

    def test_link_failure_keeps_every_save_and_allows_retry(self):
        self.write(self.canonical, "s0/manual.sav", b"Windows")
        self.write(self.native, "s0/manual.sav", b"native")
        with mock.patch.object(Path, "symlink_to", side_effect=OSError("injected link failure")):
            with self.assertRaises((OSError, RuntimeError)):
                self.prepare()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows")
        still_native = self.native.is_dir() and (self.native / "s0/manual.sav").read_bytes() == b"native"
        self.assertTrue(still_native or self.archived("s0/manual.sav", b"native"))
        self.prepare()
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows")
        self.assertTrue(self.archived("s0/manual.sav", b"native"))

    def test_copy_failure_keeps_originals_and_allows_retry(self):
        self.write(self.canonical, "s0/manual.sav", b"Windows")
        self.write(self.native, "s1/other.sav", b"native other slot")
        def partial_copy(source, destination):
            Path(destination).write_bytes(b"incomplete copy")
            raise OSError("injected copy failure")
        with mock.patch.object(saves.shutil, "copy2", side_effect=partial_copy):
            with self.assertRaises((OSError, RuntimeError)):
                self.prepare()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows")
        self.assertFalse((self.canonical / "s1/other.sav").exists())
        self.assertEqual(list(self.canonical.rglob(".save-import-*")), [])
        still_native = self.native.is_dir() and (self.native / "s1/other.sav").read_bytes() == b"native other slot"
        self.assertTrue(still_native or self.archived("s1/other.sav", b"native other slot"))
        self.prepare()
        self.assert_shared()
        self.assertEqual((self.canonical / "s1/other.sav").read_bytes(), b"native other slot")

    def test_dangling_runtime_link_is_refused_without_removing_it(self):
        missing = self.game / "missing-saves"
        self.native.symlink_to(missing, target_is_directory=True)
        self.write(self.canonical, "s0/manual.sav", b"Windows")
        with self.assertRaises((OSError, RuntimeError, ValueError)):
            self.prepare()
        self.assertTrue(self.native.is_symlink())
        self.assertEqual(self.native.readlink(), missing)
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows")

    def test_self_referential_runtime_link_is_refused(self):
        self.native.symlink_to(self.native, target_is_directory=True)
        self.write(self.canonical, "s0/manual.sav", b"Windows")
        with self.assertRaises((OSError, RuntimeError, ValueError)):
            self.prepare()
        self.assertTrue(self.native.is_symlink())
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows")

    def test_inverse_legacy_link_is_detached_without_creating_a_loop(self):
        self.write(self.native, "S0/manual.sav", b"old private save")
        self.canonical.symlink_to(self.native, target_is_directory=True)
        self.prepare()
        self.assert_shared()
        self.assertFalse(self.canonical.is_symlink())
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"old private save")

    def test_dangling_canonical_link_is_refused_without_losing_native_data(self):
        missing = self.game / "missing-canonical-saves"
        self.canonical.symlink_to(missing, target_is_directory=True)
        self.write(self.native, "s0/manual.sav", b"private save")
        with self.assertRaises((OSError, RuntimeError, ValueError)):
            self.prepare()
        self.assertTrue(self.canonical.is_symlink())
        self.assertEqual(self.canonical.readlink(), missing)
        self.assertEqual((self.native / "s0/manual.sav").read_bytes(), b"private save")

    def test_normalize_remains_available_for_legacy_callers(self):
        self.write(self.canonical, "S0/manual.sav", b"legacy")
        saves.normalize(self.canonical)
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"legacy")
        self.assertIn("s0", [p.name for p in self.canonical.iterdir()])

    def test_registered_custom_steam_installs_and_default_fallback_share_saves(self):
        steam = self.steam()
        external = Path(self.temporary.name) / "Other Steam Library"
        self.write(steam, "steamapps/libraryfolders.vdf",
                   ('"libraryfolders" { "0" { "path" "' + str(steam) +
                    '" } "1" { "path" "' + str(external) + '" } }').encode())
        custom = self.manifest(external, "Alyx Custom Folder")
        registered_default = self.manifest(steam, "Alyx Native")
        fallback = steam / "steamapps/common/Half-Life Alyx/game/hlvr/save"
        self.write(self.canonical, "s0/manual.sav", b"canonical")
        saves.prepare_saves(self.game, self.runtime, steam)
        self.assert_shared()
        for alias in (custom, registered_default, fallback):
            self.assert_alias(alias)
            self.assertEqual((alias / "s0/manual.sav").read_bytes(), b"canonical")

    def test_invalid_or_missing_appid_manifests_are_ignored(self):
        steam = self.steam()
        external = Path(self.temporary.name) / "Malformed Library"
        other = Path(self.temporary.name) / "Wrong App Library"
        absent = Path(self.temporary.name) / "No App ID Library"
        self.write(steam, "steamapps/libraryfolders.vdf",
                   ('"libraryfolders" { ' + ' '.join('"' + str(i) + '" { "path" "' + str(p) + '" }'
                    for i, p in enumerate((external, other, absent))) + ' }').encode())
        traversal = external / "steamapps/common/../Outside/game/hlvr/save"
        self.manifest(external, "../Outside")
        wrong = self.manifest(other, "Other Game", appid="12345")
        self.write(absent, "steamapps/appmanifest_546560.acf", b'"AppState" { "installdir" "No App" }')
        saves.prepare_saves(self.game, self.runtime, steam)
        self.assertFalse(traversal.exists())
        self.assertFalse(wrong.exists())
        self.assertFalse((absent / "steamapps/common/No App/game/hlvr/save").exists())
        self.assert_alias(steam / "steamapps/common/Half-Life Alyx/game/hlvr/save")

    def test_cloud_alias_keeps_complete_conflicting_backup_and_imports_missing_slots(self):
        steam = self.steam()
        alias = self.manifest(steam, "Alyx Custom")
        self.write(self.canonical, "s0/manual.sav", b"Windows priority")
        self.write(alias, "S0/manual.sav", b"cloud conflict")
        self.write(alias, "S0/cloud-only.sav", b"different campaign")
        self.write(alias, "S1/other.sav", b"cloud missing slot")
        self.write(alias, "S1/other.jpg", b"cloud thumbnail")
        self.write(alias, "personal.cfg", b"cloud metadata")
        self.write(alias, "steam_autocloud.vdf", b"cloud tracking")
        saves.prepare_saves(self.game, self.runtime, steam)
        self.assert_alias(alias)
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows priority")
        self.assertFalse((self.canonical / "s0/cloud-only.sav").exists())
        for relative, content in {"s1/other.sav": b"cloud missing slot", "s1/other.jpg": b"cloud thumbnail",
                                  "personal.cfg": b"cloud metadata", "steam_autocloud.vdf": b"cloud tracking"}.items():
            self.assertEqual((self.canonical / relative).read_bytes(), content)
        self.assertTrue(self.archived("s0/manual.sav", b"cloud conflict"))
        self.assertTrue(self.archived("s0/cloud-only.sav", b"different campaign"))
        before = sorted(p.relative_to(self.backups).as_posix() for p in self.backups.rglob("*"))
        saves.prepare_saves(self.game, self.runtime, steam)
        self.assertEqual(before, sorted(p.relative_to(self.backups).as_posix() for p in self.backups.rglob("*")))

    def test_cross_device_cloud_archive_uses_safe_move_fallback(self):
        steam = self.steam()
        alias = self.manifest(steam, "Alyx Custom")
        self.write(self.canonical, "s0/manual.sav", b"Windows priority")
        self.write(alias, "s0/manual.sav", b"cloud conflict")
        real_rename = Path.rename
        def cross_device(path, destination):
            if path == alias:
                raise OSError(errno.EXDEV, "injected cross-device archive")
            return real_rename(path, destination)
        with mock.patch.object(Path, "rename", new=cross_device), \
             mock.patch.object(saves.shutil, "move", wraps=shutil.move) as move:
            saves.prepare_saves(self.game, self.runtime, steam)
            move.assert_called_once()
        self.assert_alias(alias)
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows priority")
        self.assertTrue(self.archived("s0/manual.sav", b"cloud conflict"))

    def test_cloud_alias_link_failure_can_be_retried_without_data_loss(self):
        steam = self.steam()
        alias = self.manifest(steam, "Alyx Custom")
        self.write(alias, "s0/manual.sav", b"cloud save")
        real_symlink = Path.symlink_to
        def fail_cloud_link(path, target, target_is_directory=False):
            if path == alias:
                raise OSError("injected cloud link failure")
            return real_symlink(path, target, target_is_directory=target_is_directory)
        with mock.patch.object(Path, "symlink_to", new=fail_cloud_link):
            with self.assertRaises((OSError, RuntimeError)):
                saves.prepare_saves(self.game, self.runtime, steam)
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"cloud save")
        self.assertTrue(self.archived("s0/manual.sav", b"cloud save"))
        saves.prepare_saves(self.game, self.runtime, steam)
        self.assert_alias(alias)

    def test_concurrent_cloud_write_is_not_replaced_during_import(self):
        steam = self.steam()
        alias = self.manifest(steam, "Alyx Custom")
        self.write(self.canonical, "s0/manual.sav", b"Windows")
        incoming = self.write(alias, "s1/cloud.sav", b"older Cloud source")
        destination = self.canonical / "s1/cloud.sav"
        real_copy = shutil.copy2
        def copy_with_concurrent_write(source, temporary):
            result = real_copy(source, temporary)
            if Path(source) == incoming:
                destination.write_bytes(b"new concurrent Cloud save")
            return result
        with mock.patch.object(saves.shutil, "copy2", side_effect=copy_with_concurrent_write):
            saves.prepare_saves(self.game, self.runtime, steam)
        self.assert_alias(alias)
        self.assertEqual(destination.read_bytes(), b"new concurrent Cloud save")
        self.assertTrue(self.archived("s1/cloud.sav", b"older Cloud source"))
        self.assertEqual(list(self.canonical.rglob(".save-import-*")), [])

    def test_legacy_cli_upgrades_existing_runtime_and_discovers_fake_home_steam(self):
        home = Path(self.temporary.name) / "Fake Home"
        steam = home / "Library/Application Support/Steam"
        alias = self.manifest(steam, "Alyx Steam Folder")
        self.write(self.canonical, "S0/manual.sav", b"Windows")
        self.write(self.native, "S1/native.sav", b"native")
        helper = self.runtime / "normalize_save_names.py"
        shutil.copy2(MODULE_PATH, helper)
        env = dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, str(helper), str(self.native)],
                                env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows")
        self.assertEqual((self.canonical / "s1/native.sav").read_bytes(), b"native")
        self.assert_alias(alias)
        self.assert_alias(steam / "steamapps/common/Half-Life Alyx/game/hlvr/save")

    def test_play_refreshes_helper_before_starting_an_existing_runtime(self):
        backend_path = PROJECT_ROOT / "backend.py"
        if not backend_path.is_file():
            backend_path = PROJECT_ROOT / "Resources/backend.py"
        spec = importlib.util.spec_from_file_location("alyx_save_backend_test", backend_path)
        backend = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(backend)
        self.write(self.runtime, "moltenvr-install.json", b"{}")
        self.write(self.runtime, "python/bin/python3", b"test placeholder")
        helper = self.write(self.runtime, "normalize_save_names.py", b"old helper")
        self.write(self.game, "start.command", b"# existing launcher")
        home = Path(self.temporary.name) / "Fake Home"
        self.write(home, "Library/Application Support/MoltenVR/bin/libmoltenvr_openxr.dylib", b"test placeholder")
        config = {"game": str(self.game), "options": "-novid", "language": "english", "fidelity": "Auto"}
        with mock.patch.object(backend, "settings", return_value=config), \
             mock.patch.object(backend, "PACKAGE", MODULE_PATH.parent), \
             mock.patch.object(Path, "home", return_value=home), \
             mock.patch.object(backend.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
             mock.patch.object(backend, "run_child") as run_child, \
             mock.patch.object(backend, "status"):
            backend.play()
        self.assertEqual(helper.read_bytes(), MODULE_PATH.read_bytes())
        run_child.assert_called_once()
        self.assertEqual(run_child.call_args.args[0][:2], ["/bin/bash", str(self.game / "start.command")])

    def test_explicit_cli_flags_share_saves_and_discover_only_fake_home_steam(self):
        home = Path(self.temporary.name) / "Fake Home"
        steam = home / "Library/Application Support/Steam"
        alias = self.manifest(steam, "Alyx Custom Folder")
        self.write(self.canonical, "S0/manual.sav", b"Windows CLI save")
        env = dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, str(MODULE_PATH), "--game-root", str(self.game),
                                 "--runtime-root", str(self.runtime)], env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_shared()
        self.assertEqual((self.canonical / "s0/manual.sav").read_bytes(), b"Windows CLI save")
        self.assert_alias(alias)

    def test_installer_does_not_prelink_any_case_of_save_folder(self):
        install_path = MODULE_PATH.with_name("install.py")
        spec = importlib.util.spec_from_file_location("alyx_save_installer_test", install_path)
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        for i, name in enumerate(("save", "Save", "SAVE")):
            with self.subTest(name=name):
                source = self.game / ("installer-source-" + str(i))
                target = self.game / ("installer-target-" + str(i))
                self.write(source, name + "/manual.sav", b"Windows save")
                self.write(source, "save-resource.txt", b"ordinary content")
                installer.link_entries(source, target, skip=("save",))
                self.assertFalse((target / name).exists())
                self.assertTrue((target / "save-resource.txt").is_symlink())
                self.assertEqual((target / "save-resource.txt").read_bytes(), b"ordinary content")


if __name__ == "__main__":
    unittest.main()
