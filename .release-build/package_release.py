"""Build self-contained ViewerEX packages and verify every referenced resource."""

import hashlib
import json
from pathlib import Path
import re
import sys
import time
import zipfile

import process_lpk as project

TOKEN = re.compile(r"[^\s;]+\.(?:json|moc3?|png|webp|jpe?g|mtn|wav|ogg|mp3)(?=$|[\s;])", re.I)
PACKED = re.compile(r"[0-9a-f]{32}\.bin3?")


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def compile_models(root):
    root = Path(root).resolve()
    references = project.read(root / "manifest.json").get("reference_models", {})
    models = {file: project.read(file) for file in sorted(root.glob("*.model*.json"))
              if file.name not in references}
    names = {file: hashlib.md5(file.as_posix().encode()).hexdigest() +
             (".bin3" if "FileReferences" in model else ".bin")
             for file, model in models.items()}
    assets = {}
    resource_names = {}

    def resource(value, modern):
        key = (value, modern)
        if key in resource_names:
            return resource_names[key]
        path = (root / value).resolve()
        if path in names:
            result = names[path]
            resource_names[key] = result
            return result
        if not path.is_file():
            resource_names[key] = value
            return value
        assert path.is_relative_to(root), path
        name = hashlib.md5(str(path).encode()).hexdigest() + (".bin3" if modern else ".bin")
        assets[name] = path
        resource_names[key] = name
        return name

    def transform(value, modern):
        if isinstance(value, str):
            return TOKEN.sub(lambda match: resource(match[0], modern), value)
        if isinstance(value, dict):
            return {key: transform(item, modern) for key, item in value.items()}
        if isinstance(value, list):
            return [transform(item, modern) for item in value]
        return value

    compiled = {names[file]: transform(model, "FileReferences" in model) for file, model in models.items()}
    for name, model in compiled.items():
        modern, refs, groups = project.schema(model)
        expected = [refs.get("Moc" if modern else "model"),
                    *refs.get("Textures" if modern else "textures", [])]
        expected += [refs.get(key) for key in (("Physics", "Pose") if modern else ("physics", "pose"))]
        for item in expected:
            if item:
                assert item in assets, (name, "unresolved model resource", item)
        for text in project.strings(groups):
            for command in text.split(";"):
                words = command.split()
                if words[:1] in (["add_submodel"], ["remove_submodel"], ["change_model"]):
                    assert words[1] in compiled, (name, command)
                if words[:1] == ["replace_tex"]:
                    assert words[2] in assets, (name, command)
        for text in project.strings(model):
            for match in PACKED.finditer(text):
                assert match[0] in assets or match[0] in compiled, (name, match[0])
    return names, compiled, assets


def build(record, destination, *, standard=False, probe=False):
    root = Path(record["root"])
    names, models, assets = compile_models(root)
    if probe:
        # Isolate this package from the same role already running in another slot.
        parent_id = project.model_id(project.read(Path(record["entry"])))
        models = json.loads(json.dumps(models).replace(parent_id, parent_id + "_package_probe"))
    package_id = str(record.get("package_id") or int(time.time() * 1000))
    meta = {"type": "STD2_0" if standard else "STM_1_0", "name": record["title"],
            "id": package_id, "encrypt": "true", "version": "1.0",
            "list": [{"id": "", "character": "character", "avatar": "",
                      "costume": [{"name": "costume", "path": names[Path(record["entry"]).resolve()]}]}]}
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".building")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr(project.META, encode(meta))
        for name, value in [*models.items(), *assets.items()]:
            data = value.read_bytes() if isinstance(value, Path) else encode(value)
            seed = package_id + name if standard else package_id + record["publishedfileid"] + name + record["metadata_guid"]
            archive.writestr(name, project.decrypt(seed, data))
    temporary.replace(destination)
    return {"models": len(models), "assets": len(assets), "bytes": destination.stat().st_size}


def verify(path, record=None):
    with zipfile.ZipFile(path) as archive:
        meta = json.loads(archive.read(project.META))
        names = set(archive.namelist())
        assert len(names) == len(archive.infolist()), "duplicate archive members"
        models = {}
        for name in names - {project.META}:
            seed = meta["id"] + name if meta["type"] == "STD2_0" else meta["id"] + record["publishedfileid"] + name + record["metadata_guid"]
            with archive.open(name) as stream:
                head = project.decrypt(seed, stream.read(1024))
            if not head.lstrip().startswith(b"{"):
                continue
            try:
                model = json.loads(project.decrypt(seed, archive.read(name)))
            except (ValueError, UnicodeDecodeError):
                continue
            if not isinstance(model, dict) or not ("model" in model or "Moc" in model.get("FileReferences", {})):
                continue
            models[name] = model
            for text in project.strings(model):
                for target in PACKED.findall(text):
                    assert target in names, (name, target)
                for target in re.findall(r"\b(?:add_submodel|remove_submodel|change_model)\s+([^;\s]+)", text):
                    assert target in names, (name, target)
        assert meta["list"][0]["costume"][0]["path"] in models
        if record:
            root = Path(record["root"])
            references = project.read(root / "manifest.json").get("reference_models", {})
            assert len(models) == sum(file.name not in references for file in root.glob("*.model*.json")), record["id"]
        return models
