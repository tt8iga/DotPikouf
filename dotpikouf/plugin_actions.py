"""Plug-in effect, codec and layout adapters. Core rendering has no plug-in dependency."""

from pathlib import Path
import os
import shutil
import tempfile

from PIL import Image, ImageOps

from .convert import quantized_rgba
from .export import export
from .model import rgb
from .plugin_process import PluginFailure, run_worker
from .plugins import API_VERSION, PluginRegistry, atomic_json, parse_json, read_limited, require
from .render import render

MAX_OUTPUT = 256 * 1024**2


def recipe(plugin, image):
    image = image.convert("RGBA")
    for step in plugin.manifest["steps"]:
        values = {key:plugin.values[value[1:]] if isinstance(value,str) and value.startswith("$") else value for key,value in step.items()}
        op = values["op"]
        if op=="flip_x":
            image = ImageOps.mirror(image)
        elif op=="flip_y":
            image = ImageOps.flip(image)
        elif op=="offset":
            shifted = Image.new("RGBA",image.size)
            shifted.paste(image,(values["x"],values["y"]))
            image = shifted
        else:
            alpha = image.getchannel("A")
            color = image.convert("RGB")
            if op=="grayscale":
                color = ImageOps.grayscale(color).convert("RGB")
            elif op=="tint":
                tint = Image.new("RGB", image.size, rgb(values["rgb"]))
                color = Image.blend(color,tint,values["amount"]/100)
            color.putalpha(alpha)
            image = color
    return image


def invoke(plugin, directory, request, timeout):
    payload = directory/"program"
    payload.mkdir()
    executable = payload/"worker.exe"
    executable.write_bytes(plugin.worker_bytes())
    request_path = directory/"request.json"
    atomic_json(request_path,{"api_version":API_VERSION,"settings":plugin.values,**request})
    # Export may spend time rendering input frames. Recheck approval immediately before starting native code.
    try:
        current = PluginRegistry(plugin.location.parents[2]).get(plugin.id)
    except (KeyError, ValueError, OSError) as error:
        raise PluginFailure("The plug-in is no longer available.") from error
    require(current.enabled and current.digest==plugin.digest, "The plug-in was disabled or changed before launch.")
    run_worker(executable,request_path,directory,timeout)
    response_path = directory/"response.json"
    require(not response_path.is_symlink(), "The plug-in response must be a regular JSON file.")
    response = parse_json(read_limited(response_path,16*1024))
    require(isinstance(response,dict) and response.get("api_version")==API_VERSION,
            "The plug-in sent an unsupported response.")
    if response.get("status")!="ok":
        raise PluginFailure(str(response.get("message","The plug-in did not report success."))[:300])


def effect(plugin, image, scene):
    if not plugin.enabled or plugin.manifest["kind"]!="effect":
        raise PluginFailure("The effect is not enabled.")
    if plugin.manifest["runtime"]=="recipe":
        result = recipe(plugin,image)
    else:
        with tempfile.TemporaryDirectory(prefix="dotpikouf-effect-") as directory:
            root = Path(directory)
            image.convert("RGBA").save(root/"input.png","PNG")
            invoke(plugin,root,{"action":"effect","input":"input.png","output":"result.png",
                                "width":image.width,"height":image.height,"palette":scene.palette},6)
            output = root/"result.png"
            require(not output.is_symlink() and 0<output.stat().st_size<=8*1024**2,"The effect produced an invalid image file.")
            with Image.open(output) as result_file:
                require(result_file.format=="PNG" and result_file.size==image.size,"The effect must return a same-size PNG.")
                result = result_file.convert("RGBA")
    return quantized_rgba(result,scene).tobytes()


def codec(plugin, scene, target, scale, frame, progress):
    if not plugin.enabled or plugin.manifest["kind"]!="codec":
        raise PluginFailure("The codec is not enabled.")
    if plugin.manifest["runtime"]=="builtin":
        return export(scene,target,plugin.manifest["format"],scale,frame,progress)
    with tempfile.TemporaryDirectory(prefix="dotpikouf-codec-") as directory:
        root = Path(directory)
        width,height = scene.width*scale,scene.height*scale
        require(width*height*scene.frames<=192*1024**2,"This plug-in export exceeds the 192-million-pixel input limit.")
        image_dir = root/"frames"
        image_dir.mkdir()
        for index in range(scene.frames):
            render(scene,index).resize((width,height),Image.Resampling.NEAREST).save(image_dir/f"{index:04}.png","PNG")
            progress(index+1,scene.frames+1)
        invoke(plugin,root,{"action":"codec","input":"frames","pattern":"%04d.png","output":"result.bin",
                            "extension":plugin.manifest["extension"],"width":width,"height":height,
                            "fps":scene.fps,"frames":scene.frames,"frame":frame,"loop":True},60)
        output = root/"result.bin"
        require(not output.is_symlink() and output.is_file() and 0<output.stat().st_size<=MAX_OUTPUT,
                "The codec did not produce a file within the 256 MiB limit.")
        fd,scratch = tempfile.mkstemp(dir=Path(target).parent,prefix=".dotpikouf-plugin-")
        try:
            with os.fdopen(fd,"wb") as stream,output.open("rb") as source:
                shutil.copyfileobj(source,stream)
            os.replace(scratch,target)
        finally:
            Path(scratch).unlink(missing_ok=True)
        progress(scene.frames+1,scene.frames+1)
