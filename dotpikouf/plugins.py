"""Versioned plug-in packages and per-digest trust. No plug-in module is imported."""

from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from zipfile import BadZipFile, ZipFile

from .export import FORMATS
from .settings import data_home

API_VERSION = "1.0"
MAX_MANIFEST = 64 * 1024
MAX_WORKER = 48 * 1024**2
MAX_PLUGINS = 64
PLUGIN_ID = re.compile(r"^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*){1,5}$")
KEY = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")


def require(test, message):
    if not test:
        raise ValueError(message)


def text(value, length):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= length


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def within(value, choices):
    return isinstance(value, str) and value in choices


def parse_json(raw):
    def no_duplicates(pairs):
        data = {}
        for key, value in pairs:
            require(key not in data, f"Duplicate JSON property: {key}")
            data[key] = value
        return data
    return json.loads(raw, object_pairs_hook=no_duplicates)


def validate_settings(fields):
    require(isinstance(fields, list) and len(fields) <= 16, "A plug-in can define up to 16 settings.")
    used = set()
    for field in fields:
        require(isinstance(field, dict) and within(field.get("type"), ("boolean","integer","choice")), "Invalid setting type.")
        key = field.get("id")
        require(isinstance(key, str) and KEY.fullmatch(key) and key not in used, "Setting IDs must be unique.")
        require(text(field.get("label"), 48), "The setting label is required.")
        used.add(key)
        kind = field["type"]
        if kind == "integer":
            low, high = field.get("min"), field.get("max")
            require(integer(low,-100000,100000) and integer(high,low,100000), "Invalid integer setting bounds.")
        elif kind == "choice":
            choices = field.get("choices")
            require(isinstance(choices, list) and 1 <= len(choices) <= 12 and all(text(v,36) for v in choices)
                    and len(set(choices)) == len(choices), "Invalid setting choices.")
        require(valid_setting(field, field.get("default")), "Invalid setting default.")


def valid_setting(field, value):
    kind = field["type"]
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        return integer(value,field["min"],field["max"])
    return within(value,field["choices"])


RECIPE_FIELDS = {
    "flip_x": {}, "flip_y": {}, "grayscale": {},
    "tint": {"rgb": (0,0), "amount": (0,100)},
    "offset": {"x": (-512,512), "y": (-512,512)},
}


def validate_manifest(data):
    require(isinstance(data, dict), "The manifest must be a JSON object.")
    require(data.get("api_version") == API_VERSION, f"Unsupported plug-in API. This host supports {API_VERSION}.")
    identifier = data.get("id")
    require(isinstance(identifier,str) and len(identifier)<=64 and PLUGIN_ID.fullmatch(identifier),
            "Use a reverse-domain plug-in ID such as org.example.effect.")
    for key, max_len in (("name",80), ("version",24), ("publisher",64)):
        require(text(data.get(key),max_len), f"Manifest property {key} is required.")
    require(isinstance(data.get("description",""),str) and len(data.get("description",""))<=480, "Invalid description.")
    kind, runtime = data.get("kind"), data.get("runtime")
    require(within(kind, ("effect","codec","layout")), "Unsupported plug-in kind.")
    validate_settings(data.get("settings",[]))
    fields = {field["id"]:field for field in data.get("settings",[])}
    if kind=="effect" and runtime=="recipe":
        steps = data.get("steps")
        require(isinstance(steps,list) and 1<=len(steps)<=12, "A recipe must have one to twelve steps.")
        for step in steps:
            require(isinstance(step,dict) and within(step.get("op"),RECIPE_FIELDS), "Unsupported recipe step.")
            params = RECIPE_FIELDS[step["op"]]
            require(set(step)=={"op",*params}, "A recipe step has missing or unknown properties.")
            for key, bounds in params.items():
                value = step[key]
                if key=="rgb":
                    require(isinstance(value,str) and re.fullmatch(r"#[a-fA-F0-9]{6}",value), "The tint needs a #RRGGBB color.")
                elif isinstance(value,str) and value.startswith("$"):
                    field = fields.get(value[1:])
                    require(field and field["type"]=="integer" and bounds[0]<=field["min"]<=field["max"]<=bounds[1],
                            "A recipe setting reference must fit its parameter bounds.")
                else:
                    require(integer(value,*bounds), "A recipe parameter is out of range.")
    elif kind=="layout":
        require(runtime=="layout", "Layouts use the declarative layout runtime.")
        layout = data.get("layout")
        require(isinstance(layout,dict) and set(layout)=={"tools","inspector","timeline"}, "The layout must place all three panels.")
        require(within(layout["tools"],("left","right")) and within(layout["inspector"],("left","right"))
                and within(layout["timeline"],("top","bottom")), "Invalid docking target.")
    elif kind=="codec":
        extension = data.get("extension")
        require(isinstance(extension,str) and re.fullmatch(r"[a-z][a-z0-9]{0,9}",extension), "Invalid file extension.")
        require(runtime=="native" or (runtime=="builtin" and within(data.get("format"),FORMATS)), "Unsupported codec runtime.")
    else:
        require(runtime=="native", "Unsupported effect runtime.")
    return data


def fingerprint(manifest, worker=None):
    digest = hashlib.sha256(b"DotPikouf plug-in 1.0\0")
    digest.update(len(manifest).to_bytes(8,"big"))
    digest.update(manifest)
    if worker is not None:
        digest.update(worker)
    return digest.hexdigest()


def read_limited(path, limit):
    with Path(path).open("rb") as stream:
        result = stream.read(limit+1)
    require(len(result)<=limit, "A plug-in file exceeds its size limit.")
    return result


def inspect_package(path):
    try:
        require(Path(path).stat().st_size<=MAX_WORKER+MAX_MANIFEST+1024**2,"The plug-in ZIP exceeds its size limit.")
        with ZipFile(path) as archive:
            entries = archive.infolist()
            names = [item.filename for item in entries]
            require(len(names)==len(set(names)) and set(names) in ({"plugin.json"},{"plugin.json","worker.exe"}),
                    "A plug-in ZIP may contain plugin.json and, for a native plug-in, worker.exe only.")
            for item in entries:
                require(not stat.S_ISLNK(item.external_attr >> 16) and not item.flag_bits & 1, "Links and encrypted entries are unsupported.")
                limit = MAX_MANIFEST if item.filename=="plugin.json" else MAX_WORKER
                require(0<item.file_size<=limit, "A plug-in file exceeds its size limit.")
            manifest = archive.read("plugin.json")
            data = validate_manifest(parse_json(manifest))
            native = data["runtime"]=="native"
            require(native == ("worker.exe" in names), "The ZIP must match the manifest runtime.")
            worker = archive.read("worker.exe") if native else None
            require(not native or worker.startswith(b"MZ"), "worker.exe must be a Windows executable.")
    except (BadZipFile, UnicodeError, RecursionError, NotImplementedError, RuntimeError) as error:
        raise ValueError("The plug-in ZIP or JSON is invalid.") from error
    return data,manifest,worker


def atomic_json(path, data):
    fd,tmp = tempfile.mkstemp(dir=path.parent,prefix=".plugins-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as stream:
            json.dump(data,stream,ensure_ascii=False,indent=2)
            stream.write("\n")
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


@dataclass(frozen=True)
class Plugin:
    manifest: dict
    digest: str
    location: Path
    trusted: bool
    enabled: bool
    values: dict
    last_error: str = ""

    @property
    def id(self):
        return self.manifest["id"]

    def worker_bytes(self):
        manifest = read_limited(self.location/"plugin.json", MAX_MANIFEST)
        worker = read_limited(self.location/"worker.exe", MAX_WORKER)
        require(fingerprint(manifest,worker)==self.digest, "The installed plug-in files changed. Reinstall and review trust.")
        return worker


class PluginRegistry:
    def __init__(self, home=None):
        self.home = Path(home) if home is not None else data_home()
        self.state_file = self.home/"plugins.json"
        self.storage = self.home/"plugins"
        self.state = self.load_state()

    def load_state(self):
        try:
            data = parse_json(read_limited(self.state_file,1024**2))
            if type(data.get("version")) is int and data["version"]==1 and isinstance(data.get("plugins"),dict):
                result = {}
                for identifier, rec in list(data["plugins"].items())[:MAX_PLUGINS]:
                    if PLUGIN_ID.fullmatch(identifier) and isinstance(rec,dict) and isinstance(rec.get("digest"),str) and DIGEST.fullmatch(rec["digest"]):
                        result[identifier] = rec
                return result
        except (OSError,ValueError,AttributeError,TypeError,RecursionError):
            pass
        return {}

    def write(self, identifier, record):
        new_state = self.state.copy()
        new_state[identifier] = record
        self.home.mkdir(parents=True,exist_ok=True)
        atomic_json(self.state_file,{"version":1,"plugins":new_state})
        self.state = new_state

    def install(self, source):
        self.state = self.load_state()
        data,manifest,worker = inspect_package(source)
        identifier = data["id"]
        require(identifier in self.state or len(self.state)<MAX_PLUGINS, "Up to 64 plug-ins can be installed.")
        digest = fingerprint(manifest,worker)
        root = self.storage/identifier
        root.mkdir(parents=True,exist_ok=True)
        final = root/digest
        if not final.exists():
            with tempfile.TemporaryDirectory(prefix=".install-",dir=root) as staging:
                staged = Path(staging)/"package"
                staged.mkdir()
                (staged/"plugin.json").write_bytes(manifest)
                if worker is not None:
                    (staged/"worker.exe").write_bytes(worker)
                os.replace(staged,final)
        record = {"digest":digest,"manifest_digest":hashlib.sha256(manifest).hexdigest(),
                  "trusted":"","enabled":False,"values":{},"last_error":""}
        self.load_package(identifier,record,verify=True)
        self.write(identifier,record)
        return self.get(identifier)

    def load_package(self, identifier, record, verify=False):
        where = self.storage/identifier/record["digest"]
        manifest = read_limited(where/"plugin.json",MAX_MANIFEST)
        data = validate_manifest(parse_json(manifest))
        require(data["id"]==identifier, "The installed plug-in ID does not match.")
        if data["runtime"]!="native" or verify:
            worker = read_limited(where/"worker.exe",MAX_WORKER) if data["runtime"]=="native" else None
            valid = fingerprint(manifest,worker)==record["digest"]
        else:
            valid = hashlib.sha256(manifest).hexdigest()==record.get("manifest_digest")
        require(valid, "The installed plug-in files changed. Reinstall and review trust.")
        return where,data

    def get(self, identifier, verify=False):
        self.state = self.load_state()
        record = self.state[identifier]
        where,data = self.load_package(identifier,record,verify)
        trusted = record.get("trusted")==record["digest"]
        choices = record.get("values",{})
        if not isinstance(choices,dict):
            choices = {}
        values = {field["id"]:choices.get(field["id"],field["default"])
                  if valid_setting(field,choices.get(field["id"])) else field["default"] for field in data.get("settings",[])}
        return Plugin(data,record["digest"],where,trusted,trusted and record.get("enabled") is True,values,str(record.get("last_error",""))[:450])

    def available(self, kind):
        result = []
        for identifier in self.load_state():
            try:
                plugin = self.get(identifier)
            except (OSError,ValueError,RecursionError,KeyError):
                continue
            if plugin.enabled and plugin.manifest["kind"]==kind:
                result.append(plugin)
        return result

    def trust(self, identifier, digest):
        current = self.get(identifier,verify=True)
        require(current.digest==digest, "The plug-in changed while the trust dialog was open.")
        self.write(identifier,{**self.state[identifier],"trusted":digest,"enabled":False,"last_error":""})

    def set_enabled(self, identifier, enabled):
        self.state = self.load_state()
        if enabled:
            require(self.get(identifier,verify=True).trusted, "Trust this exact build before enabling it.")
        self.write(identifier,{**self.state[identifier],"enabled":bool(enabled),"last_error":""})

    def revoke(self, identifier):
        self.state = self.load_state()
        self.write(identifier,{**self.state[identifier],"trusted":"","enabled":False})

    def remove(self, identifier):
        new_state = self.load_state()
        new_state.pop(identifier,None)
        atomic_json(self.state_file,{"version":1,"plugins":new_state})
        self.state = new_state

    def configure(self, identifier, values):
        plugin = self.get(identifier)
        for field in plugin.manifest.get("settings",[]):
            require(valid_setting(field,values.get(field["id"])), "Invalid plug-in settings.")
        self.write(identifier,{**self.state[identifier],"values":values})

    def failed(self, plugin, error):
        self.state = self.load_state()
        record = self.state.get(plugin.id)
        if record and record["digest"]==plugin.digest and record.get("enabled") is True:
            # Keep approval for this exact build, but require an explicit re-enable after a fault.
            self.write(plugin.id,{**record,"enabled":False,"last_error":str(error)[:450]})
