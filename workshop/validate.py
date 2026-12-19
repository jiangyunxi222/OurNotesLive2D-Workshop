"""Validate Workshop cards against the resources tracked in this repository."""

import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def read_bytes(relative):
    return (ROOT / relative).read_bytes()


def read_json(relative):
    return json.loads(read_bytes(relative).decode("utf-8-sig"))



def field(value, name, default=None):
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
    return value.get(name, value.get(snake, default))


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def check_costume_playback(file, groups):
    # WPK children share the parent save. Loading an outfit must not reset the loops.
    for row in groups.get("Start", groups.get("start", [])):
        for var in field(row, "VarFloats", []):
            assert not (field(var, "Type") == 2 and field(var, "Name").startswith("page_loop_")), file
    if "ws_action_gap#8" not in groups:
        return
    # The reserved Idle group runs automatically and would overwrite the final pose.
    assert "ws_action_run" in groups and not any(g.lower() == "idle" for g in groups), file
    assert all(field(r, "FileLoop") for r in groups["ws_stand"]), file
    assert field(groups.get("Start", groups.get("start"))[0], "NextMtn") == "ws_stand", file
    assert "start_mtn ws_stand" in field(groups["web_reset#6"][0], "Command"), file
    for group, rows in groups.items():
        if not group.startswith(("ui_motion_", "ws_action_run")):
            continue
        for row in rows:
            assert not field(row, "NextMtn") and not field(row, "FileLoop"), (file, group)
            assert field(row, "FadeOut") == 0, (file, group)
            assert "action_finished_" in field(row, "PostCommand", ""), (file, group)


def check_native(root, reference_models, game=None, tracked_assets=None):
    documents = {}
    pending = []
    model_files = [*root.glob("*.model*.json"), *(root / "assets/hitareas").glob("*.json"),
                   *(root / "assets/menu").glob("*.model.json")]
    # EX Studio collects model configs only from the entry's own directory.
    assert all(file.parent == root for file in model_files), (root, "nested model omitted by EX Studio packaging")
    collected = {file.name for file in model_files}
    for file in model_files:
        if file.name in reference_models:
            continue
        model = json.loads(file.read_bytes())
        groups = field(field(model, "FileReferences", model), "Motions", {})
        if not groups:
            continue
        identity = field(field(model, "Options", {}), "Id")
        assert identity and identity not in documents, (file, "duplicate or missing model ID")
        if "_costume.model" in file.name:
            check_costume_playback(file, groups)
        documents[identity] = (file, groups)
        pending.extend((identity, name) for name in groups
                       if re.fullmatch(r"start|idle|tap.*|shake.*|tick.*|leave.*|enter.*", name.split("#")[0], re.I))
        outer = {key: value for key, value in model.items() if key not in ("FileReferences", "motions")}
        pending.extend((identity, value) for value in strings(outer) if value.split(":")[0] in groups)
    visited = set()
    labels = {"循环动作", "停止动作", "循环语音", "停止语音", "循环换装", "停止换装", "恢复待机", "选择衣装"}
    allowed = {f"\n{label}\n" for label in labels}
    while pending:
        identity, target = pending.pop()
        group, _, motion = target.partition(":")
        assert identity in documents and group in documents[identity][1], (root, identity, target, "missing motion target")
        file, groups = documents[identity]
        rows = groups[group]
        assert not motion or any(field(row, "Name") == motion for row in rows), (file, target)
        if (identity, group) in visited:
            continue
        visited.add((identity, group))
        for row in rows:
            if group.startswith("ui_prepare_voice_"):
                assert "stop_mtn 4" in field(row, "Command", ""), (file, "manual voice leaves stale menu")
                assert "ws_close_menu#6" in field(row, "Command", ""), (file, "manual voice leaves menu model")
            next_motion = field(row, "NextMtn")
            if next_motion:
                pending.append((identity, next_motion))
            choices = field(row, "Choices", [])
            if choices:
                # EX reserves space for × in the title. A zero-width rich-text
                # spacer matches the padded choices without resizing the label.
                title = game + "<size=27>\u200b</size>" if group == "ui_main#4" else game
                assert field(row, "Text") == title and field(row, "TextDuration") == 30000, (file, group)
                assert field(row, "Interruptable") is True
                # Only restart the subtitle timer on open. Dismissal must leave the loops alone.
                assert field(row, "Command", "") in ("", "stop_mtn 11; start_mtn ws_hold_captions#11")
                assert not any(field(row, k) for k in ("PostCommand", "NextMtn", "PreMtn"))
                assert all(field(v, "Type") == 1 for v in field(row, "VarFloats", []))
                if group == "ui_main#4":
                    assert len(choices) == 5 and len(rows) == 8, (file, group)
                else:
                    assert re.fullmatch(r"ui_wardrobe_\d+#4", group) and len(choices) <= 13, (file, group)
            for choice in choices:
                if group == "ui_main#4":
                    assert field(choice, "Text") in allowed, (file, choice)
                else:
                    assert field(choice, "Text") and re.fullmatch(
                        r"ui_main#4|ui_wardrobe_\d+#4|ws_wardrobe_select_\d+#9", field(choice, "NextMtn")
                    ), (file, choice)
                pending.append((identity, field(choice, "NextMtn")))
            for key in ("Command", "PostCommand"):
                command_text = field(row, key, "")
                if group == "tap_reset" and key == "Command":
                    words = command_text.split()
                    assert len(words) == 3 and words[2] == "ws_reset#9", (file, "reset must bypass the busy costume layer")
                    assert documents[words[1]][0].name.startswith("00_integrated."), (file, "reset must target the parent")
                assert not any(token in command_text for token in ("ControlPanel", "127.0.0.1", "page_open_panel")), (file, group)
                for command in command_text.split(";"):
                    words = command.split()
                    if words[:1] in (["add_submodel"], ["remove_submodel"], ["change_model"]):
                        assert len(words) >= 2 and words[1] in collected, (file, group, "model missing from package", words)
                    if words[:1] == ["replace_tex"]:
                        assert len(words) >= 3
                        exists = (root / words[2]).is_file() if tracked_assets is None else words[2] in tracked_assets
                        assert exists, (file, group, "missing texture", words)
                    if words == ["hide_text"]:
                        assert file.parent == root and (file.name.startswith("00_integrated.") or group == "ws_wardrobe_close#9"), (file, group, "submodel hide_text aborts playback controls")
                    if words[:1] == ["start_mtn"]:
                        if len(words) == 2:
                            pending.append((identity, words[1]))
                        elif len(words) == 3:
                            pending.append((words[1], words[2]))
    expected = {(identity, name) for identity, (_, groups) in documents.items() for name in groups}
    assert visited == expected, (root, "unreachable native groups", sorted(expected - visited)[:10])
    assert not (root / "ControlPanel").exists(), (root, "unused panel runtime")


def validate():
    catalog = read_json("workshop/catalog.json")
    tracked = set(
        subprocess.check_output(
            ["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
        ).decode("utf-8").split("\0")
    )
    identities = set()
    totals = {"roles": 0, "costumes": 0, "voices": 0, "resourceFiles": 0}
    pending_menus = 0
    pending_tags = 0
    for relative in catalog["characters"]:
        entry = read_json(relative)
        identity = entry["id"]
        assert identity not in identities, (relative, "duplicate role")
        identities.add(identity)
        assert entry["game"] == catalog["game"], relative
        metadata = read_json(entry["metadata"])
        assert metadata["title"] and metadata["description"] and metadata["changeNote"], relative
        assert not re.search(r'[<>:"/\\|?*]', metadata["title"]), relative
        assert metadata["visibility"] in (0, 1, 2, 3), relative
        assert metadata["tags"][0] in ("Female", "Male", "Other"), relative
        assert "G" in metadata["tags"], relative

        image = read_bytes(entry["preview"])
        assert image.startswith(b"\x89PNG\r\n\x1a\n"), relative
        assert struct.unpack(">II", image[16:24]) == (768, 768), relative
        assert hashlib.sha256(image).hexdigest() == entry["coverSha256"], relative

        for key in ("model", "resourceManifest", "sourceLock", "voiceCatalog"):
            assert entry[key] in tracked, (relative, key, "resource missing from project")
        resources = read_json(entry["resourceManifest"])
        role_root = Path(entry["model"]).parent.as_posix()
        upload_files = [
            name for name in resources["files_sha256"]
            if name.startswith("assets/") or ".model" in name
        ]
        for name in upload_files:
            assert role_root + "/" + name in tracked, (relative, name)
        for name, expected in resources["files_sha256"].items():
            actual = read_bytes(role_root + "/" + name)
            assert hashlib.sha256(actual).hexdigest() == expected, (relative, name, "content hash mismatch")
        check_native(ROOT / role_root, resources.get("reference_models", {}), entry["game"])
        native = read_json(entry["model"])
        assert native.get("FileReferences") or native.get("model"), relative

        role = read_json(entry["voiceCatalog"])
        expected = {
            "costumes": len(role["costumes"]),
            "voices": len(role["voices"]),
            "actions": sum(len(costume["actions"]) for costume in role["costumes"]),
            "expressions": sum(len(costume["expressions"]) for costume in role["costumes"]),
        }
        assert expected == entry["counts"], (relative, "counts differ")
        assert ("Voice" in metadata["tags"]) == bool(role["voices"]), relative
        assert entry["coverCostume"] in {costume["id"] for costume in role["costumes"]}, relative
        pending_menus += entry["release"]["nativeMenu"] == "pending"
        pending_tags += bool(entry["release"]["genderTagReview"])
        totals["roles"] += 1
        totals["costumes"] += expected["costumes"]
        totals["voices"] += expected["voices"]
        totals["resourceFiles"] += len(upload_files)
    print(json.dumps({"game": catalog["game"], **totals,
                      "pendingNativeMenus": pending_menus,
                      "pendingTagReviews": pending_tags,
                      "publication": catalog["publication"], "errors": []}))


if __name__ == "__main__":
    validate()
