import copy
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("debloat", "lg-debloat.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Remote:
    def __init__(self, schema="legacy"):
        self.files = {}
        directory, key = list(m.BLOCK_DIRS.items())[0 if schema == "legacy" else 1]
        self.block = directory + "/TEST.json"
        self.files[self.block] = {key: ["com.example.existing"], "untouched": 7}
        self.files[m.PRELOAD_FILE] = {
            "allowedApps": {"com.webos.app.browser": True},
            "other": 9,
        }
        self.policies = {
            "com.webos.app.browser": True,
            "com.webos.app.googleassistant": False,
            "youtube.leanback.v4": True,
        }
        self.settings = {
            ("general", "homePromotion"): "on",
            ("option", "livePlus"): "off",
            ("other", "simplinkAutoPowerOn"): "on",
            ("other", "simplinkEnable"): "on",
        }
        self.flag = False
        self.homebrew_toggles_sw_update = False
        self.writes = []
        self.fail_setting = False
        self.hook = None
        self.hook_dir = True
        self.hook_exec = True
        self.hook_stuck = False

    def list_blocks(self):
        return [p for p in self.files if p != m.PRELOAD_FILE]

    def read_file(self, path):
        return copy.deepcopy(self.files.get(path))

    def write_file(self, path, value):
        self.writes.append(("file", path))
        self.files[path] = copy.deepcopy(value)

    def hook_supported(self):
        if not self.hook_dir:
            raise m.Failure("Homebrew start-up hooks are unavailable")

    def read_hook(self):
        return self.hook

    def hook_executable(self):
        return self.hook is not None and self.hook_exec

    def remove_hook(self):
        if self.hook_stuck:
            raise m.Failure("Cannot stop a running start-up hook; no values restored")

    def write_hook(self, value):
        if value is None:
            self.remove_hook()
        self.writes.append(("hook", value))
        self.hook = value
        if value is not None:
            self.hook_exec = True

    def luna(self, uri, payload):
        method = uri.rsplit("/", 1)[1]
        if method == "listApps":
            return {
                "returnValue": True,
                "apps": [
                    {"id": x}
                    for x in [
                        "com.webos.app.adapp",
                        "com.webos.app.browser",
                        "com.webos.app.googleassistant",
                        "youtube.leanback.v4",
                        "com.webos.app.fullhome",
                    ]
                ],
            }
        if method == "getPreloadPolicy":
            return {
                "returnValue": True,
                "applications": [
                    {"id": k, "isEnabled": v} for k, v in self.policies.items()
                ],
            }
        if method == "getSystemSettings":
            key = payload["keys"][0]
            value = self.settings.get((payload["category"], key))
            return {"returnValue": value is not None, "settings": {key: value}}
        if method == "getConfiguration":
            return {"returnValue": True, "blockUpdates": self.flag}
        self.writes.append((method, copy.deepcopy(payload)))
        if method == "setPreloadPolicy":
            self.policies[payload["application"]["id"]] = payload["application"][
                "isEnabled"
            ]
        elif method == "setSystemSettings":
            if self.fail_setting:
                return {"returnValue": False}
            for k, v in payload["settings"].items():
                self.settings[payload["category"], k] = v
        elif method == "setConfiguration":
            self.flag = payload["blockUpdates"]
            if self.homebrew_toggles_sw_update:
                self.settings["support", "softwareUpdateEnable"] = not self.flag
        else:
            raise AssertionError(method)
        return {"returnValue": True}


class Universal(unittest.TestCase):
    def test_walkthrough_plan_apply_status_restore(self):
        from contextlib import nullcontext, redirect_stdout
        import io
        from unittest.mock import patch

        for flags in (
            [],
            ["--profile", "minimal"],
            ["--disable-auto-power-sync", "--block-updates"],
        ):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as temp:
                r = Remote()
                r.binding = "fixture"
                before = copy.deepcopy((r.files, r.policies, r.settings, r.flag))
                journal = Path(temp) / "private/universal-state.json"

                def invoke(action, *options):
                    output = io.StringIO()
                    with (
                        patch.object(m, "SSH", return_value=nullcontext(r)),
                        patch.object(
                            m.sys,
                            "argv",
                            [
                                "lg-debloat.py", action, "--host", "example-tv",
                                "--state", str(journal), *options,
                            ],
                        ),
                        redirect_stdout(output),
                    ):
                        m.main()
                    return output.getvalue()

                preview = invoke("plan", *flags)
                self.assertIn("Planned operations:", preview)
                self.assertFalse(r.writes)
                self.assertFalse(journal.exists())
                applied = invoke("apply", *flags)
                self.assertTrue(applied.startswith(preview))
                self.assertIn("Applied and verified.", applied)
                count = len(json.loads(journal.read_text())["changes"])
                self.assertGreater(count, 0)
                self.assertEqual(invoke("status").count("MATCH "), count)
                recorded = journal.read_bytes()
                writes = copy.deepcopy(r.writes)
                self.assertIn("Restore preview complete.", invoke("restore", "--dry-run"))
                self.assertEqual(r.writes, writes)
                self.assertEqual(journal.read_bytes(), recorded)
                self.assertIn("Restored;", invoke("restore"))
                self.assertEqual(invoke("status").count("MATCH "), count)
                self.assertEqual(before, (r.files, r.policies, r.settings, r.flag))
                self.assertTrue(journal.exists())

    def test_remote_paths_are_posix_on_windows(self):
        from pathlib import PureWindowsPath
        from unittest.mock import patch
        for schema in ('legacy', 'modern'):
            remote = Remote(schema)
            with patch.object(m, 'Path', PureWindowsPath):
                changes, _ = m.plan(m.Device(remote), region='TEST')
            self.assertTrue(changes)
            self.assertEqual(remote.writes, [])

    def test_root_prefix_and_non_root_user(self):
        for host in ('tv', 'root@tv'):
            ssh = m.SSH(host)
            try:
                self.assertEqual(ssh.target, 'root@tv')
                self.assertEqual(ssh.host, 'tv')
                self.assertEqual(ssh.options[ssh.options.index('-p') + 1], '22')
            finally:
                ssh.temp.cleanup()
        with self.assertRaises(m.Failure):
            m.SSH('prisoner@tv')

    def test_both_schemas_plan_has_no_writes_and_preserves_other_fields(self):
        for schema in ["legacy", "modern"]:
            r = Remote(schema)
            changes, _ = m.plan(m.Device(r))
            self.assertFalse(r.writes)
            block = changes[0]
            self.assertEqual(block["after"]["untouched"], 7)
            self.assertNotEqual(block["after"], block["before"])
            self.assertFalse(any(c.get("id") == "youtube.leanback.v4" for c in changes))
            self.assertFalse(
                any(c.get("id") == "com.webos.app.googleassistant" for c in changes)
            )

    def test_unsupported_preload_persistence_runtime_only(self):
        r = Remote()
        del r.files[m.PRELOAD_FILE]
        changes, notes = m.plan(m.Device(r))
        self.assertTrue(any("runtime-only" in n for n in notes))
        self.assertFalse(any(c.get("path") == m.PRELOAD_FILE for c in changes))

    def test_ambiguous_region_refuses(self):
        r = Remote()
        r.files[r.block.replace("TEST", "OTHER")] = copy.deepcopy(r.files[r.block])
        with self.assertRaises(m.Failure):
            m.plan(m.Device(r))
        m.plan(m.Device(r), region="TEST")
        self.assertFalse(r.writes)

    def test_both_block_dirs_same_region_plans_applies_and_restores(self):
        (legacy_dir, legacy_key), (modern_dir, modern_key) = list(m.BLOCK_DIRS.items())
        r = Remote("legacy")
        modern_path = modern_dir + "/TEST.json"
        r.files[modern_path] = {modern_key: ["com.example.system"], "keep": 3}
        before = copy.deepcopy(r.files)
        device = m.Device(r)
        for region in (None, "TEST"):
            changes, _ = m.plan(device, region=region)
            block_changes = [
                c for c in changes if c["kind"] == "file" and c["path"] != m.PRELOAD_FILE
            ]
            self.assertEqual([c["path"] for c in block_changes], [r.block, modern_path])
            self.assertIn("com.webos.app.adapp", block_changes[0]["after"][legacy_key])
            self.assertIn("com.webos.app.adapp", block_changes[1]["after"][modern_key])
            self.assertEqual(block_changes[0]["after"]["untouched"], 7)
            self.assertEqual(block_changes[1]["after"]["keep"], 3)
        self.assertFalse(r.writes)
        with tempfile.TemporaryDirectory() as temp:
            journal = Path(temp) / "journal.json"
            state = m.apply(device, changes, journal, "fixture")
            self.assertIn("com.webos.app.adapp", r.files[r.block][legacy_key])
            self.assertIn("com.webos.app.adapp", r.files[modern_path][modern_key])
            m.restore(device, state, journal)
            self.assertEqual(r.files, before)

    def test_distinct_regions_across_block_dirs_require_explicit_region(self):
        (_, legacy_key), (modern_dir, modern_key) = list(m.BLOCK_DIRS.items())
        r = Remote("legacy")
        other_modern = modern_dir + "/OTHER.json"
        r.files[other_modern] = {modern_key: []}
        device = m.Device(r)
        with self.assertRaises(m.Failure):
            m.plan(device)
        changes, _ = m.plan(device, region="TEST")
        block_paths = [
            c["path"]
            for c in changes
            if c["kind"] == "file" and c["path"] != m.PRELOAD_FILE
        ]
        self.assertEqual(block_paths, [r.block])
        r.files[r.block.replace("TEST", "OTHER")] = {legacy_key: []}
        r.files[modern_dir + "/TEST.json"] = {modern_key: []}
        with self.assertRaises(m.Failure):
            m.plan(device)
        changes, _ = m.plan(device, region="TEST")
        block_paths = [
            c["path"]
            for c in changes
            if c["kind"] == "file" and c["path"] != m.PRELOAD_FILE
        ]
        self.assertEqual(block_paths, [r.block, modern_dir + "/TEST.json"])
        self.assertFalse(r.writes)

    def test_both_block_dirs_rejects_if_either_schema_is_invalid(self):
        (_, _), (modern_dir, _) = list(m.BLOCK_DIRS.items())
        r = Remote("legacy")
        r.files[modern_dir + "/TEST.json"] = {"unexpected": []}
        with self.assertRaises(m.Failure):
            m.plan(m.Device(r))
        self.assertFalse(r.writes)

    def test_schema_rejects_wrong_key(self):
        r = Remote()
        r.files[r.block] = {"unexpected": []}
        with self.assertRaises(m.Failure):
            m.plan(m.Device(r))
        self.assertFalse(r.writes)

    def test_keep_applies_to_hiding_and_preloads(self):
        r = Remote()
        changes, _ = m.plan(
            m.Device(r), keep=["com.webos.app.adapp", "com.webos.app.browser"]
        )
        self.assertFalse(any(c["kind"] in ["file", "preload"] for c in changes))

    def test_round_trip_and_immutable_backup(self):
        r = Remote()
        d = m.Device(r)
        before = copy.deepcopy((r.files, r.policies, r.settings, r.flag))
        changes, _ = m.plan(
            d, block_updates=True, disable_auto_power_sync=True
        )
        self.assertEqual(changes[-1]["kind"], "updates")
        self.assertEqual(changes[-2]["key"], "simplinkAutoPowerOn")
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            self.assertEqual(r.settings["other", "simplinkAutoPowerOn"], "off")
            self.assertEqual(r.settings["other", "simplinkEnable"], "on")
            self.assertEqual(r.writes[-1], ("setConfiguration", {"blockUpdates": True}))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertTrue(all(c["status"] == "applied" for c in state["changes"]))
            with self.assertRaises(m.Failure):
                m.apply(d, changes, path, "fixture")
            m.restore(d, state, path)
            self.assertEqual(before, (r.files, r.policies, r.settings, r.flag))
            self.assertTrue(path.exists())

    def test_auto_power_sync_is_opt_in_and_already_disabled_is_a_noop(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        self.assertFalse(any(c.get("key") == "simplinkAutoPowerOn" for c in changes))
        self.assertFalse(any(c["kind"] == "updates" for c in changes))
        r.settings["other", "simplinkAutoPowerOn"] = "off"
        r.flag = True
        changes, notes = m.plan(d, disable_auto_power_sync=True, block_updates=True)
        self.assertFalse(any(c.get("key") == "simplinkAutoPowerOn" for c in changes))
        self.assertFalse(any(c["kind"] == "updates" for c in changes))
        self.assertIn("HDMI Auto Power Sync is already disabled.", notes)
        self.assertIn("Homebrew update-host blocking is already enabled.", notes)
        self.assertFalse(r.writes)

    def test_requested_auto_power_sync_requires_recognized_setting(self):
        for value in (None, True, "unknown"):
            with self.subTest(value=value):
                r = Remote()
                r.settings["other", "simplinkAutoPowerOn"] = value
                with self.assertRaisesRegex(m.Failure, "Auto Power Sync.*unsupported"):
                    m.plan(m.Device(r), disable_auto_power_sync=True)
                self.assertFalse(r.writes)

    def test_failed_cleanup_does_not_reach_final_update_step(self):
        r = Remote()
        device = m.Device(r)
        changes, _ = m.plan(device, block_updates=True)
        r.fail_setting = True
        with tempfile.TemporaryDirectory() as temp:
            journal = Path(temp) / "state.json"
            with self.assertRaises(m.Failure):
                m.apply(device, changes, journal, "fixture")
            self.assertFalse(r.flag)
            self.assertFalse(any(write[0] == "setConfiguration" for write in r.writes))
            self.assertTrue(journal.exists())

    def test_failed_restore_retains_retryable_journal(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            r.fail_setting = True
            with self.assertRaises(m.Failure):
                m.restore(d, state, path)
            self.assertTrue(
                any(
                    c["status"] == "applied"
                    for c in json.loads(path.read_text())["changes"]
                )
            )
            r.fail_setting = False
            m.restore(d, state, path)
            self.assertEqual(r.settings["general", "homePromotion"], "on")

    def test_pending_write_restored_after_lost_reply(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        original = d.write

        def write_then_fail(c, v):
            original(c, v)
            raise m.Failure("lost response")

        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            d.write = write_then_fail
            with self.assertRaises(m.Failure):
                m.apply(d, changes, path, "fixture")
            state = json.loads(path.read_text())
            self.assertEqual(state["changes"][0]["status"], "pending")
            d.write = original
            m.restore(d, state, path)
            self.assertEqual(r.files[r.block], changes[0]["before"])

    def test_external_change_is_preserved_and_dry_restore_never_writes(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            saved = path.read_bytes()
            writes = len(r.writes)
            m.restore(d, state, path, dry_run=True)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(len(r.writes), writes)
            r.files[r.block]["external"] = True
            with self.assertRaises(m.Failure):
                m.restore(d, state, path)
            self.assertTrue(r.files[r.block]["external"])

    def test_protected_ids_and_paths(self):
        for a in [
            "com.webos.app.fullhome",
            "com.webos.app.hdmi4",
            "com.webos.app.externalinput.av1",
            "com.ecklf.luma",
            "org.webosbrew.homechooser",
            "cdp-30",
        ]:
            self.assertTrue(m.protected(a))
        for p in [
            "/etc/hosts",
            "/var/preferences/../etc/hosts",
            "/var/preferences/a;bad",
        ]:
            with self.assertRaises(m.Failure):
                m.validated_path(p)

    @staticmethod
    def quiet():
        from contextlib import redirect_stdout
        import io

        return redirect_stdout(io.StringIO())

    def test_reapply_restores_reset_values_and_keeps_the_originals(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            recorded = path.read_bytes()
            # A reboot regenerated the block list and reset the browser policy.
            block = next(c for c in state["changes"] if c["path"] == r.block)
            r.files[r.block] = copy.deepcopy(block["before"])
            r.policies["com.webos.app.browser"] = True
            writes = len(r.writes)
            with self.quiet():
                self.assertEqual(m.reapply(d, state, path, dry_run=True), 2)
            self.assertEqual((path.read_bytes(), len(r.writes)), (recorded, writes))
            with self.quiet():
                self.assertEqual(m.reapply(d, state, path), 2)
                self.assertEqual(m.reapply(d, state, path), 0)
            self.assertEqual(len(r.writes), writes + 2)
            self.assertEqual(r.files[r.block], block["after"])
            self.assertFalse(r.policies["com.webos.app.browser"])
            # Only statuses change; every recorded original is kept.
            self.assertEqual(
                [(c["before"], c["after"]) for c in json.loads(path.read_text())["changes"]],
                [(c["before"], c["after"]) for c in changes],
            )
            self.assertTrue(
                all(c["status"] == "applied" for c in json.loads(path.read_text())["changes"])
            )

    def test_reapply_refuses_external_change_and_confirms_a_lost_reply(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            r.files[r.block]["external"] = True
            writes = len(r.writes)
            with self.assertRaisesRegex(m.Failure, "Concurrent change"):
                m.reapply(d, state, path)
            self.assertEqual(len(r.writes), writes)
            # A lost reply leaves status pending while the TV already holds after.
            r.files[r.block] = copy.deepcopy(changes[0]["after"])
            state["changes"][0]["status"] = "pending"
            m.save(path, state)
            writes = len(r.writes)
            with self.quiet():
                self.assertEqual(m.reapply(d, state, path), 0)
            self.assertEqual(len(r.writes), writes)
            self.assertEqual(
                json.loads(path.read_text())["changes"][0]["status"], "applied"
            )
            r.files[r.block] = copy.deepcopy(changes[0]["before"])
            state["changes"][0]["status"] = "pending"
            with self.quiet():
                self.assertEqual(m.reapply(d, state, path), 1)
                self.assertEqual(m.reapply(d, state, path), 0)
            self.assertEqual(
                json.loads(path.read_text())["changes"][0]["status"], "applied"
            )

    def test_hook_persists_reset_values_and_restore_removes_it_first(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d, block_updates=True)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            recorded, writes = path.read_bytes(), len(r.writes)
            with self.quiet():
                self.assertTrue(m.install_hook(d, state, path, dry_run=True))
            self.assertEqual((path.read_bytes(), len(r.writes)), (recorded, writes))
            self.assertIsNone(r.hook)
            self.assertTrue(m.install_hook(d, state, path))
            hook = r.hook
            self.assertIn("restore_file " + changes[0]["path"] + " ", hook)
            self.assertIn("restore_file " + m.PRELOAD_FILE + " ", hook)
            self.assertIn("preload com.webos.app.browser true false", hook)
            # Settings persist on their own; the hook carries no API key material.
            self.assertNotIn("homePromotion", hook)
            self.assertFalse(m.install_hook(d, state, path))
            self.assertEqual(len(state["changes"]), len(changes) + 1)
            # An install interrupted after the write is settled, not refused.
            state["changes"][-1]["status"] = "pending"
            with self.quiet():
                self.assertFalse(m.install_hook(d, state, path))
            self.assertEqual(state["changes"][-1]["status"], "applied")
            order, original = [], d.write

            def record(c, v):
                order.append(c["kind"])
                original(c, v)

            d.write = record
            with self.quiet():
                m.restore(d, state, path)
            self.assertEqual((order[0], r.hook), (m.HOOK_KIND, None))

    def test_hook_refuses_foreign_hook_and_missing_homebrew(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            r.hook = "#!/bin/sh\necho elsewhere\n"
            with self.assertRaisesRegex(m.Failure, "different start-up hook"):
                m.install_hook(d, state, path)
            self.assertEqual(len(state["changes"]), len(changes))
            r.hook, r.hook_dir = None, False
            with self.assertRaisesRegex(m.Failure, "unavailable"):
                m.install_hook(d, state, path, dry_run=True)
            with self.assertRaisesRegex(m.Failure, "unavailable"):
                m.install_hook(d, state, path)
            r.hook_dir = True
            m.install_hook(d, state, path)
            saved = path.read_bytes()
            writes = len(r.writes)
            with self.quiet():
                m.remove_hook(d, state, path, dry_run=True)
                self.assertEqual((path.read_bytes(), len(r.writes)), (saved, writes))
                self.assertIsNotNone(r.hook)
                m.remove_hook(d, state, path)
            self.assertIsNone(r.hook)
            self.assertEqual(
                json.loads(path.read_text())["changes"][-1]["status"], "restored"
            )
            with self.assertRaisesRegex(m.Failure, "No start-up hook"):
                m.remove_hook(d, state, path)
            m.install_hook(d, state, path)
            self.assertIsNotNone(r.hook)

    def test_restore_leaves_protected_values_alone_while_the_hook_cannot_stop(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            with self.quiet():
                m.install_hook(d, state, path)
            files, policies = copy.deepcopy((r.files, r.policies))
            r.hook_stuck = True
            with self.quiet(), self.assertRaises(m.Failure) as refused:
                m.restore(d, state, path)
            self.assertIn("Cannot stop a running start-up hook", str(refused.exception))
            self.assertIn("left unchanged", str(refused.exception))
            # Nothing the hook still protects was put back; settings were.
            self.assertEqual((r.files, r.policies), (files, policies))
            self.assertEqual(r.settings["general", "homePromotion"], "on")
            recorded = json.loads(path.read_text())["changes"]
            self.assertEqual(
                [c["status"] for c in recorded],
                ["applied"] * (len(recorded) - 2) + ["restored", "applied"],
            )
            r.hook_stuck = False
            with self.quiet():
                m.restore(d, state, path)
            self.assertIsNone(r.hook)
            self.assertTrue(
                all(c["status"] == "restored" for c in json.loads(path.read_text())["changes"])
            )

    STUB = r"""
hook="$T/hook"
pidfile="$T/pid"
logfile="$T/log"
settle=2
limit=20
pause=0
touch "$hook"
luna() { "$LUNA_SEND" -n 1 "$1" "$2" 2>/dev/null; }
"""
    LUNA_SEND = r"""#!/bin/sh
echo "$3 $4" >>"$T/calls"
	case "$3" in
	*getPreloadPolicy)
		if [ -f "$T/bad_readback" ] && grep -q setPreloadPolicy "$T/calls" 2>/dev/null; then
			cat "$T/bad_readback"
		else
			cat "$T/policies"
		fi
		;;
	*setPreloadPolicy)
		if [ "$(cat "$T/set_ok")" = true ]; then
			sed 's/"isEnabled":true/"isEnabled":false/' "$T/policies" >"$T/policies.new" && mv "$T/policies.new" "$T/policies"
			printf '%s\n' "${SET_REPLY:-{\"returnValue\":true}}"
		else
			echo '{"returnValue":false}'
		fi
		;;
esac
"""

    def run_hook_functions(self, script, steps, **values):
        """Run the generated hook's functions here, with luna-send replaced by a stub."""
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t)
        luna = t / "luna-send"
        luna.write_text(self.LUNA_SEND)
        luna.chmod(0o755)
        run = subprocess.run(
            ["sh", "-c", script.split(m.HOOK_BODY)[0] + self.STUB + steps],
            env=dict(os.environ, T=str(t), LUNA_SEND=str(luna), **values),
            capture_output=True,
            text=True,
            timeout=90,
        )
        return run, t

    def logged(self, directory):
        return "".join(
            line.split(" ", 1)[-1] + "\n" for line in (directory / "log").read_text().splitlines()
        )

    def test_hook_compare_keeps_json_strings_and_ignores_formatting(self):
        script = m.boot_hook(m.plan(m.Device(Remote()))[0])
        text = '{ "a": "x y",\r\n  "b": [1, 2],\r\n  "c": "Say \\"hi\\" now",\r\n  "d": "ü" }\r\n'
        run, _ = self.run_hook_functions(
            script, 'printf %s "$TEXT" | canon\n', TEXT=text
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, '{"a":"x y","b":[1,2],"c":"Say \\"hi\\" now","d":"ü"}\n')
        self.assertEqual(json.loads(run.stdout), json.loads(text))

    def test_hook_restores_only_an_untouched_original_file(self):
        script = m.boot_hook(m.plan(m.Device(Remote()))[0])
        before = '{"blocked_applist":["a"],"note":"x y","untouched":7}'
        after = '{"blocked_applist":["a","b"],"note":"x y","untouched":7}'
        layout = '{\n  "blocked_applist": ["a"],\n  "note": "x y",\n  "untouched": 7\n}\n'
        call = f'restore_file "$T/IND.json" {shlex.quote(before)} {shlex.quote(after)}\n'
        write = 'printf %s "$CONTENT" >"$T/IND.json"; chmod 600 "$T/IND.json"\n'

        # The same values in another layout are the recorded original.
        run, t = self.run_hook_functions(script, write + call, CONTENT=layout)
        self.assertEqual((t / "IND.json").read_text(), after + "\n")
        self.assertEqual((t / "IND.json").stat().st_mode & 0o777, 0o600)
        self.assertIn("IND.json: restored", self.logged(t))
        run, t = self.run_hook_functions(script, write + call, CONTENT=after)
        self.assertIn("IND.json: already restored", self.logged(t))

        # An edit inside a string is not the original: leave it alone.
        edited = '{"blocked_applist":["a"],"note":"x  y","untouched":7}'
        run, t = self.run_hook_functions(script, write + call, CONTENT=edited)
        self.assertEqual((t / "IND.json").read_text(), edited)
        self.assertIn("IND.json: unexpected content, left untouched", self.logged(t))

        # Never quiet within the limit: no write.
        run, t = self.run_hook_functions(
            script, write + "limit=1\nsettle=3\n(" + call + ")\n", CONTENT=layout
        )
        self.assertEqual((t / "IND.json").read_text(), layout)
        self.assertIn("IND.json: still changing, nothing done", self.logged(t))

        # Removed while waiting: the copy stops before writing anything.
        for run, t in [
            self.run_hook_functions(
                script, write + 'rm -f "$hook"\nsettle=50\n(' + call + ")\n", CONTENT=layout
            )
        ]:
            self.assertEqual((t / "IND.json").read_text(), layout)
            self.assertIn("stopped: hook removed", self.logged(t))
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_hook_sets_preload_only_from_the_original_and_confirms_it(self):
        script = m.boot_hook(m.plan(m.Device(Remote()))[0])
        listed = '{"returnValue":true,"applications":[{"id":"com.webos.app.browser","isEnabled":true},{"id":"other","isEnabled":false}]}'
        off = listed.replace('"com.webos.app.browser","isEnabled":true', '"com.webos.app.browser","isEnabled":false')
        absent = '{"returnValue":true,"applications":[{"id":"other","isEnabled":false}]}'
        setup = 'printf %s "$LISTED" >"$T/policies"; printf %s "$SET_OK" >"$T/set_ok"\n'
        call = "\npolicies=$(cat \"$T/policies\"); preload 'com.webos.app.browser' true false\n"

        def setters(t):
            f = t / "calls"
            return f.read_text().count("setPreloadPolicy") if f.exists() else 0

        run, t = self.run_hook_functions(script, setup + call, LISTED=listed, SET_OK="false")
        self.assertIn("com.webos.app.browser: not confirmed", self.logged(t))
        self.assertEqual((t / "policies").read_text(), listed)
        self.assertEqual(setters(t), 1)
        run, t = self.run_hook_functions(script, setup + call, LISTED=listed, SET_OK="true")
        self.assertIn("com.webos.app.browser: restored", self.logged(t))
        self.assertEqual((t / "policies").read_text(), off)
        run, t = self.run_hook_functions(script, setup + call, LISTED=off, SET_OK="true")
        self.assertIn("com.webos.app.browser: already restored", self.logged(t))
        self.assertEqual(setters(t), 0)
        run, t = self.run_hook_functions(script, setup + call, LISTED=absent, SET_OK="true")
        self.assertIn("com.webos.app.browser: unexpected policy, left untouched", self.logged(t))
        self.assertEqual(setters(t), 0)
        # Whitespace in setter returnValue is accepted.
        run, t = self.run_hook_functions(
            script, setup + call, LISTED=listed, SET_OK="true", SET_REPLY='{"returnValue": true}'
        )
        self.assertIn("com.webos.app.browser: restored", self.logged(t))
        # Readback without top-level returnValue:true after a successful setter is not confirmed.
        bad = '{"returnValue":false,"applications":[{"id":"com.webos.app.browser","isEnabled":false,"returnValue":true}]}'
        run, t = self.run_hook_functions(
            script,
            setup + 'printf %s "$BAD" >"$T/bad_readback"\n' + call,
            LISTED=listed,
            SET_OK="true",
            BAD=bad,
        )
        self.assertIn("com.webos.app.browser: not confirmed", self.logged(t))
        self.assertNotIn("com.webos.app.browser: restored", self.logged(t))
        self.assertEqual(setters(t), 1)
        # Fresh policy is read on each call instead of reusing stale $policies.
        stale_call = '\npolicies=\'{"returnValue":true,"applications":[{"id":"com.webos.app.browser","isEnabled":false}]}\'; preload \'com.webos.app.browser\' true false\n'
        run, t = self.run_hook_functions(script, setup + stale_call, LISTED=listed, SET_OK="true")
        self.assertIn("com.webos.app.browser: restored", self.logged(t))
        self.assertEqual(setters(t), 1)
        # Hook removal before preload stops without calling setPreloadPolicy.
        run, t = self.run_hook_functions(
            script, setup + 'rm -f "$hook"\n(' + call + ")\n", LISTED=listed, SET_OK="true"
        )
        self.assertIn("stopped: hook removed", self.logged(t))
        self.assertEqual(setters(t), 0)

    def test_hook_interrupted_replacement_and_absent_script_stop_check(self):
        r = Remote()
        d = m.Device(r)
        changes, _ = m.plan(d)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "journal.json"
            state = m.apply(d, changes, path, "fixture")
            with self.quiet():
                m.install_hook(d, state, path)
            old_script = r.hook
            # Simulate an older generator version still installed when replacement fails before write.
            older = old_script + "# old\n"
            r.hook = older
            state["changes"][-1]["after"] = older
            m.save(path, state)
            orig_write = r.write_hook

            def fail_write(value):
                if value is not None:
                    raise m.Failure("SSH dropped before write")
                orig_write(value)

            r.write_hook = fail_write
            with self.assertRaisesRegex(m.Failure, "SSH dropped"):
                m.install_hook(d, state, path)
            self.assertEqual(r.hook, older)
            # Retry recognizes the older installed script and replaces it cleanly.
            r.write_hook = orig_write
            with self.quiet():
                self.assertTrue(m.install_hook(d, state, path))
            self.assertEqual(r.hook, old_script)
            self.assertNotIn("previous", json.loads(path.read_text())["changes"][-1])
            # Losing the executable bit means the hook is not current and must be rewritten.
            r.hook_exec = False
            with self.quiet():
                self.assertTrue(m.install_hook(d, state, path))
            self.assertTrue(r.hook_exec)
            # Even when the script file is already absent, remove_hook must confirm worker stop,
            # and reapply must not reinstall the hook.
            r.hook = None
            r.hook_stuck = True
            with self.quiet():
                self.assertEqual(m.reapply(d, state, path), 0)
            self.assertIsNone(r.hook)
            with self.assertRaisesRegex(m.Failure, "Cannot stop"):
                m.remove_hook(d, state, path)
            self.assertEqual(
                json.loads(path.read_text())["changes"][-1]["status"], "applied"
            )
            r.hook_stuck = False
            with self.quiet():
                m.remove_hook(d, state, path)
            self.assertEqual(
                json.loads(path.read_text())["changes"][-1]["status"], "restored"
            )

    def test_generated_hook_is_valid_posix_shell(self):
        r = Remote()
        changes, _ = m.plan(m.Device(r))
        script = m.boot_hook(changes)
        with tempfile.TemporaryDirectory() as t:
            hook = Path(t) / "hook.sh"
            hook.write_text(script)
            subprocess.run(["sh", "-n", str(hook)], check=True)
            for tool, options in (("shellcheck", ["-s", "sh"]), ("shfmt", ["-d"])):
                if shutil.which(tool):
                    subprocess.run([tool, *options, str(hook)], check=True)

    def test_cli_reboot_reset_reapply_and_hook(self):
        from contextlib import nullcontext, redirect_stdout
        import io
        from unittest.mock import patch

        r = Remote()
        r.binding = "fixture"
        with tempfile.TemporaryDirectory() as temp:
            journal = Path(temp) / "private/universal-state.json"

            def invoke(action, *options):
                output = io.StringIO()
                with (
                    patch.object(m, "SSH", return_value=nullcontext(r)),
                    patch.object(
                        m.sys,
                        "argv",
                        ["lg-debloat.py", action, "--host", "example-tv", "--state", str(journal), *options],
                    ),
                    redirect_stdout(output),
                ):
                    m.main()
                return output.getvalue()

            invoke("apply")
            count = len(json.loads(journal.read_text())["changes"])
            block = next(
                c
                for c in json.loads(journal.read_text())["changes"]
                if c.get("path") == r.block
            )
            # A reboot regenerated the block list and reset the browser policy.
            r.files[r.block] = copy.deepcopy(block["before"])
            r.policies["com.webos.app.browser"] = True
            with self.assertRaisesRegex(m.Failure, "reapply") as stopped:
                invoke("status")
            self.assertIn("reapply", str(stopped.exception))
            writes = len(r.writes)
            preview = invoke("reapply", "--dry-run")
            self.assertEqual(preview.count("Would re-apply: "), 2)
            self.assertEqual(len(r.writes), writes)
            self.assertIn("Re-applied and verified: 2", invoke("reapply"))
            self.assertEqual(invoke("status").count("MATCH "), count)
            self.assertIn("No eligible changes to re-apply.", invoke("reapply"))
            self.assertIn("Would install:", invoke("hook", "--dry-run"))
            self.assertIsNone(r.hook)
            self.assertIn("installed and verified", invoke("hook"))
            self.assertIn("already installed", invoke("hook"))
            self.assertEqual(invoke("status").count("MATCH "), count + 1)
            self.assertIn("Would remove:", invoke("hook", "--remove", "--dry-run"))
            self.assertIsNotNone(r.hook)
            self.assertIn("removed.", invoke("hook", "--remove"))
            self.assertEqual(invoke("status").count("MATCH "), count + 1)
            self.assertIn("installed and verified", invoke("hook"))
            self.assertEqual(invoke("status").count("MATCH "), count + 1)
            invoke("restore")
            self.assertIsNone(r.hook)
            # A later cleanup under another journal is not something reapply undoes.
            r.settings["general", "homePromotion"] = "off"
            with self.assertRaisesRegex(m.Failure, "no longer matches the TV$"):
                invoke("status")

    def test_cli_apply_dry_run_creates_no_journal(self):
        from unittest.mock import patch
        from contextlib import nullcontext, redirect_stdout
        import io

        r = Remote()
        r.binding = "fixture"
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "new-directory/journal.json"
            with (
                patch.object(m, "SSH", return_value=nullcontext(r)),
                patch.object(
                    m.sys,
                    "argv",
                    [
                        "lg-debloat.py",
                        "apply",
                        "--host",
                        "example-tv",
                        "--dry-run",
                        "--disable-auto-power-sync",
                        "--block-updates",
                        "--state",
                        str(p),
                    ],
                ),
            ):
                with redirect_stdout(io.StringIO()):
                    m.main()
            self.assertFalse(p.parent.exists())
            self.assertFalse(r.writes)

    def test_windows_host_key_pin_rejects_different_key(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        observed = 'ssh-ed25519 SHA256:fixture'
        ssh = m.SSH('tv', known_hosts='trusted-hosts')
        try:
            def run(command, **kwargs):
                self.assertIn('StrictHostKeyChecking=accept-new', command)
                self.assertIn(ssh.target, command)
                self.assertEqual(command[-1], 'true')
                (Path(ssh.temp.name) / 'known_hosts').write_text('fixture')
                kwargs['stderr'].write('Server host key: ' + observed)
                return SimpleNamespace(returncode=0)
            with patch.object(m.subprocess, 'run', side_effect=run):
                ssh.pin_host_key(observed)
            self.assertIn('HostKeyAlias=lg-debloat-pinned', ssh.options)
            self.assertTrue(any(option.startswith('UserKnownHostsFile="') for option in ssh.options))
            self.assertIn('HostKeyAlgorithms=ssh-ed25519', ssh.options)
            parsed = subprocess.run(['ssh', '-G'] + ssh.options + [ssh.target], capture_output=True, text=True)
            self.assertEqual(parsed.returncode, 0, parsed.stderr)
            self.assertIn('hostname tv', parsed.stdout)
            with patch.object(m.subprocess, 'run', side_effect=run):
                with self.assertRaises(m.Failure):
                    ssh.pin_host_key('ssh-ed25519 SHA256:wrong')
        finally:
            ssh.temp.cleanup()

    def test_windows_ssh_does_not_request_unsupported_multiplexing(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        commands = []

        def run(command, **kwargs):
            commands.append(command)
            if '-vv' in command:
                kwargs['stderr'].write('debug1: Server host key: ssh-ed25519 SHA256:fixture\n')
            return SimpleNamespace(returncode=0, stdout='0\n')

        with patch.object(m.sys, 'platform', 'win32'), patch.object(m.subprocess, 'run', side_effect=run), patch.object(m.SSH, 'pin_host_key') as pin:
            with m.SSH('tv') as connection:
                self.assertTrue(connection.binding)
        pin.assert_called_once_with('ssh-ed25519 SHA256:fixture')
        self.assertTrue(all('-S' not in command and '-M' not in command and '-O' not in command for command in commands))

    def test_ssh_master_uses_file_for_background_diagnostics(self):
        from unittest.mock import patch
        from types import SimpleNamespace

        commands = []

        def run(command, **kwargs):
            commands.append(command)
            if "-vv" in command:
                self.assertNotEqual(kwargs["stderr"], subprocess.PIPE)
                kwargs["stderr"].write(
                    "debug1: Server host key: ssh-ed25519 SHA256:fixture\n"
                )
                kwargs["stderr"].flush()
            return SimpleNamespace(returncode=0, stdout="0\n", stderr="")

        with patch.object(m.subprocess, "run", side_effect=run):
            with m.SSH("example-tv") as connection:
                self.assertTrue(connection.binding)
        self.assertEqual(sum("-M" in c for c in commands), 1)
        self.assertTrue(any("exit" in c for c in commands))

    def test_block_updates_restore_preserves_software_update_setting(self):
        remote = Remote()
        remote.settings["support", "softwareUpdateEnable"] = False
        remote.homebrew_toggles_sw_update = True
        device = m.Device(remote)
        changes, _ = m.plan(device, block_updates=True)
        update_change = next(c for c in changes if c["kind"] == "updates")
        self.assertIs(update_change["software_update_before"], False)
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            state = m.apply(device, changes, state_path, "bind")
            self.assertTrue(remote.flag)
            self.assertIs(remote.settings["support", "softwareUpdateEnable"], False)
            m.restore(device, state, state_path)
            self.assertFalse(remote.flag)
            self.assertIs(remote.settings["support", "softwareUpdateEnable"], False)

            # Retry path: blockUpdates already restored, but softwareUpdateEnable still flipped.
            retry_change = dict(
                kind="updates",
                label="Enable Homebrew update-host blocking",
                before=False,
                after=True,
                software_update_before=False,
                status="applied",
            )
            remote.settings["support", "softwareUpdateEnable"] = True
            self.assertTrue(m.restore_change(device, retry_change, dry_run=True))
            self.assertTrue(m.restore_change(device, retry_change, dry_run=False))
            self.assertIs(remote.settings["support", "softwareUpdateEnable"], False)
            self.assertEqual(retry_change["status"], "restored")

    def test_ssh_uses_utf8_encoding_for_text_commands(self):
        from unittest.mock import patch
        from types import SimpleNamespace

        calls = []

        def run(command, **kwargs):
            calls.append(kwargs)
            stdout = "привет\n" if kwargs.get("text") else "привет\n".encode("utf-8")
            return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

        ssh = m.SSH("example-tv")
        try:
            with patch.object(m.subprocess, "run", side_effect=run):
                self.assertEqual(ssh.run("luna-send"), "привет\n")
                self.assertEqual(ssh.run("cat", b"raw"), "привет\n")
                self.assertEqual(ssh._ssh(["-O", "check"]), "привет\n")
            self.assertEqual(calls[0]["encoding"], "utf-8")
            self.assertTrue(calls[0]["text"])
            self.assertIsNone(calls[1]["encoding"])
            self.assertFalse(calls[1]["text"])
            self.assertEqual(calls[2]["encoding"], "utf-8")
            self.assertTrue(calls[2]["text"])
        finally:
            ssh.temp.cleanup()
