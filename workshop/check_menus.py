"""Check EX dialogs and model hashes without downloading audio or textures."""

import hashlib
import itertools
from pathlib import Path

from validate import ROOT, check_native, field, read_bytes, read_json


LOOPS = {"action": "动作", "voice": "语音", "costume": "换装"}


def variables(row, kind):
    return {field(v, "Name"): field(v, "Code")
            for v in field(row, "VarFloats", []) if field(v, "Type") == kind}


def check_loops(groups):
    states = set()
    for row in groups["ui_main#4"]:
        guards = variables(row, 1)
        bits = tuple(guards["page_loop_" + loop] for loop in LOOPS)
        states.add(bits)
        expected = [(("停止" if bit == "equal 1" else "循环") + label, f"ws_toggle_{loop}#9")
                    for bit, (loop, label) in zip(bits, LOOPS.items())]
        expected.extend([("恢复待机", "ws_reset#9"), ("选择衣装", "ui_wardrobe_1#4")])
        expected = [(f"\n{label}\n", target) for label, target in expected]
        assert [(field(c, "Text"), field(c, "NextMtn")) for c in field(row, "Choices")] == expected
    assert states == set(itertools.product(("equal 0", "equal 1"), repeat=3))

    for loop in LOOPS:
        flag = "page_loop_" + loop
        toggles = groups[f"ws_toggle_{loop}#9"]
        assert {variables(r, 1)[flag]: field(r, "NextMtn") for r in toggles} == {
            f"equal {b}": f"ws_set_{flag}_{1-b}#9" for b in (0, 1)}
        assert variables(groups["ws_reset#9"][0], 2)[flag] == "assign 0"

    # Only the caption timer may be touched when the dialog disappears.
    for key, value, command, follow in [
        ("ws_close_menu#6", 0, "stop_mtn 4; hide_text", None),
        ("ws_hold_captions#11", 1, "", "ws_release_captions#11"),
        ("ws_release_captions#11", 0, "", None),
    ]:
        row, = groups[key]
        assert variables(row, 2) == {"ws_caption_hold": f"assign {value}"}
        assert field(row, "Command", "") == command and not field(row, "PostCommand")
        assert field(row, "NextMtn") == follow
    assert field(groups["ws_hold_captions#11"][0], "MotionDuration") == 30000


def check_role(entry):
    manifest = read_json(entry["resourceManifest"])
    assert manifest["ex_choice_timeout_ms"] == 30000
    root = Path(entry["model"]).parent
    hashes = manifest["files_sha256"]
    for name, digest in hashes.items():
        if name.endswith((".model.json", ".model3.json")):
            assert hashlib.sha256(read_bytes(root / name)).hexdigest() == digest, name
    check_native(ROOT / root,
                 manifest.get("reference_models", {}), entry["game"], hashes)
    model = read_json(entry["model"])
    groups = field(field(model, "FileReferences", model), "Motions")
    if manifest.get("menu_caption_guard"):
        check_loops(groups)
    targets = [field(c, "NextMtn") for k, rows in groups.items() if k.startswith("ui_wardrobe_")
               for row in rows for c in field(row, "Choices")
               if field(c, "NextMtn").startswith("ws_wardrobe_select_")]
    assert sorted(targets) == [f"ws_wardrobe_select_{i:03}#9" for i in range(1, entry["counts"]["costumes"] + 1)]
    return len(groups.get("ui_main#4", [])), len(targets)


if __name__ == "__main__":
    catalog = read_json("workshop/catalog.json")
    states = costumes = 0
    for card in catalog["characters"]:
        try:
            count, slots = check_role(read_json(card))
        except Exception as error:
            raise AssertionError(card) from error
        states += count
        costumes += slots
    print(catalog["game"], len(catalog["characters"]), "roles,", states, "loop states,", costumes, "outfits")
