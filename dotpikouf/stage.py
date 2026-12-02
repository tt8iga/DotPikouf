"""Canvas drawing, integer zoom, and tile/pixel editing gestures."""

from .i18n import tr

import tkinter as tk

from PIL import Image, ImageTk

from .commands import line
from .render import layer_pixels, layer_pose, make_tiles, render
from . import theme as t

class Stage(tk.Canvas):
    def __init__(self, parent, app):
        super().__init__(parent, bg=t.STAGE, bd=0, highlightthickness=0, cursor="crosshair", takefocus=True)
        self.app = app
        self.zoom = 0
        self.pan = [0, 0]
        self.pan_last = None
        self.grid_on = False
        self.image_at = (0, 0, 1)
        self.photo = None
        self.image_item = None
        self.hover = None
        self.stroke = None
        self.marquee_start = None
        self.selection = None
        self.selection_before_drag = None
        self.bind("<Configure>", lambda _: self.draw(rebuild=True))
        self.bind("<Button-1>", self.start)
        self.bind("<B1-Motion>", self.motion)
        self.bind("<ButtonRelease-1>", self.finish)
        self.bind("<Motion>", self.position)
        self.bind("<Leave>", self.leave)
        self.bind("<Button-2>", self.start_pan)
        self.bind("<B2-Motion>", self.move_pan)
        self.bind("<ButtonRelease-2>", lambda _: self.configure(cursor="crosshair"))
        self.bind("<MouseWheel>", lambda e: self.change_zoom(1 if e.delta > 0 else -1))

    def fit(self):
        scene = self.app.scene
        width, height = self.winfo_width(), self.winfo_height()
        return max(1, min(12, (width - 70) // scene.width, (height - 49) // scene.height))

    def change_zoom(self, delta):
        self.zoom = max(1, min(12, (self.zoom or self.fit()) + delta))
        self.draw(rebuild=True)
        return "break"

    def reset_view(self):
        self.zoom = 0
        self.pan = [0, 0]
        self.draw(rebuild=True)

    def start_pan(self, e):
        self.pan_last = (e.x, e.y)
        self.configure(cursor="fleur")

    def move_pan(self, e):
        if self.pan_last is None:
            return
        x, y = self.pan_last
        self.pan[0] += e.x - x
        self.pan[1] += e.y - y
        self.pan_last = (e.x, e.y)
        self.draw(rebuild=True)

    def draw(self, rebuild=False):
        scene = self.app.scene
        width, height = self.winfo_width(), self.winfo_height()
        if width < 30 or height < 30:
            return
        zoom = self.zoom or self.fit()
        w, h = scene.width * zoom, scene.height * zoom
        x = (width - w) // 2 + self.pan[0]
        y = (height - h) // 2 + self.pan[1]
        rebuild = rebuild or (x, y, zoom, w, h) != getattr(self, "view_rect", None)
        self.image_at = (x, y, zoom)
        self.view_rect = (x, y, zoom, w, h)
        self.app.zoom_label.configure(text=f"{zoom*100}%")
        stroke = self.stroke
        overlay = (stroke["layer"], stroke["preview"]) if stroke else None
        image = render(scene, self.app.frame, overlay).convert("RGBA")
        # Clip to the visible region before upscaling very large projects.
        xa, ya = max(0, -x // zoom), max(0, -y // zoom)
        xb, yb = min(scene.width, (width - x + zoom - 1) // zoom), min(scene.height, (height - y + zoom - 1) // zoom)
        has_image = xa < xb and ya < yb
        if has_image:
            cropped = image.crop((xa, ya, xb, yb))
            cropped = cropped.resize((cropped.width * zoom, cropped.height * zoom), Image.Resampling.NEAREST)
            self.photo = ImageTk.PhotoImage(cropped)
        if rebuild:
            self.delete("all")
            for xx in range(16, width, 24):
                for yy in range(13, height, 24):
                    if not (x < xx < x+w and y < yy < y+h):
                        self.create_line(xx, yy, xx+1, yy, fill=t.DOTS)
            self.create_rectangle(x-6, y-6, x+w+5, y+h+5, fill=t.FRAME, outline=t.BORDER)
            self.create_rectangle(x-1, y-1, x+w, y+h, fill=t.CHECKER_A, outline=t.BORDER)
            step = max(8, 4 * zoom)
            for yy in range(y + ((max(0, -y) // step) * step), min(y+h, height), step):
                for xx in range(x + ((max(0, -x) // step) * step), min(x+w, width), step):
                    if ((xx - x) // step + (yy - y) // step) % 2:
                        self.create_rectangle(max(x, xx), max(y, yy), min(xx+step, x+w), min(yy+step, y+h),
                                              fill=t.CHECKER_B, outline="")
            self.image_item = self.create_image(x + xa*zoom, y + ya*zoom, anchor="nw", image=self.photo if has_image else "")
            for cx, cy, sx, sy in ((x-9,y-9,1,1), (x+w+8,y-9,-1,1), (x-9,y+h+8,1,-1), (x+w+8,y+h+8,-1,-1)):
                self.create_line(cx, cy + 8*sy, cx, cy, cx + 8*sx, cy, fill=t.DIM)
            if self.grid_on and zoom >= 3 and self.app.layer.kind != "tile":
                for gx in range(1, scene.width):
                    self.create_line(x + gx*zoom, y, x + gx*zoom, y+h, fill=t.GRID, stipple="gray25")
                for gy in range(1, scene.height):
                    self.create_line(x, y + gy*zoom, x+w, y + gy*zoom, fill=t.GRID, stipple="gray25")
        elif self.image_item:
            self.itemconfigure(self.image_item, image=self.photo if has_image else "")
        self.tile_grid()
        self.selection_draw()
        self.hover_draw()

    def toggle_grid(self):
        self.grid_on = not self.grid_on
        self.draw(rebuild=True)
        return self.grid_on

    def world(self, event):
        x, y, zoom = self.image_at
        return (event.x - x) // zoom, (event.y - y) // zoom

    def local(self, pos, layer=None):
        scene = self.app.scene
        x, y = pos
        if not (0 <= x < scene.width and 0 <= y < scene.height):
            return None
        layer = layer or self.app.layer
        pose = layer_pose(scene, layer, self.app.frame)
        return pose.local(x, y, scene.width, scene.height, layer.wrap)

    def layer_rect(self, rect, near=None):
        scene, layer = self.app.scene, self.app.layer
        pose = layer_pose(scene, layer, self.app.frame)
        left, top, right, bottom = rect
        origin_x, origin_y = pose.x, pose.y
        if near and layer.wrap:
            origin_x += (near[0] - pose.x) // pose.width * pose.width
            origin_y += (near[1] - pose.y) // pose.height * pose.height
        xs = [origin_x+pose.axis_boundary(value,scene.width) for value in (left,right)]
        ys = [origin_y+pose.axis_boundary(value,scene.height,vertical=True) for value in (top,bottom)]
        return max(0,xs[0]), max(0,ys[0]), min(scene.width,xs[1]), min(scene.height,ys[1])

    def tile_grid(self):
        self.delete("tile_grid")
        app = self.app
        if app.layer.kind != "tile":
            return
        scene = app.scene
        if scene.tile_size * (self.zoom or self.fit()) < 4:
            return
        x, y, zoom = self.image_at
        pose = layer_pose(scene, app.layer, app.frame)
        bounds = self.layer_rect((0,0,scene.width,scene.height))
        left,top,right,bottom = bounds
        if right <= left or bottom <= top:
            return
        for col in range(0, scene.width, scene.tile_size):
            xx = pose.x + pose.axis_boundary(col,scene.width)
            if left <= xx <= right:
                self.create_line(x+xx*zoom, y+top*zoom, x+xx*zoom, y+bottom*zoom, fill=t.GRID, stipple="gray25", tags="tile_grid")
        for row in range(0, scene.height, scene.tile_size):
            yy = pose.y + pose.axis_boundary(row,scene.height,vertical=True)
            if top <= yy <= bottom:
                self.create_line(x+left*zoom, y+yy*zoom, x+right*zoom, y+yy*zoom, fill=t.GRID, stipple="gray25", tags="tile_grid")

    def selection_draw(self):
        self.delete("marquee")
        if not self.selection:
            return
        left, top, right, bottom = self.layer_rect(self.selection, self.hover)
        if right <= left or bottom <= top:
            return
        x, y, zoom = self.image_at
        points = (x+left*zoom, y+top*zoom, x+right*zoom, y+bottom*zoom)
        self.create_rectangle(*points, outline=t.ACTION_TEXT, width=2, tags="marquee")
        self.create_rectangle(*points, outline=t.ACCENT, width=2, dash=(4, 3), tags="marquee")

    def clear_selection(self):
        self.selection = None
        self.selection_draw()

    def select_all(self):
        scene = self.app.scene
        self.selection = (0, 0, scene.width, scene.height)
        self.selection_draw()
        self.app.say(tr('レイヤー内の全範囲を選択しました'))

    def position(self, event):
        self.configure(cursor="crosshair")
        x, y = self.world(event)
        scene = self.app.scene
        self.hover = (x, y) if 0 <= x < scene.width and 0 <= y < scene.height else None
        self.app.coord.configure(text=f"X {x:03d}  Y {y:03d}" if self.hover else "X  —   Y  —")
        self.hover_draw()

    def leave(self, _):
        self.hover = None
        self.hover_draw()
        self.app.coord.configure(text="X  —   Y  —")

    def hover_draw(self):
        self.delete("hover")
        if self.hover is None:
            return
        app = self.app
        x, y, zoom = self.image_at
        xx, yy = self.hover
        if app.layer.kind == "tile" and app.tool != "pick":
            local = self.local(self.hover)
            if local is None:
                return
            n = app.scene.tile_size
            a, b = (local[0] // n) * n, (local[1] // n) * n
            xx, yy, right, bottom = self.layer_rect((a,b,min(a+n,app.scene.width),min(b+n,app.scene.height)), self.hover)
            rw, rh = right - xx, bottom - yy
        else:
            rw = rh = 1
        self.create_rectangle(x + xx*zoom, y + yy*zoom, x + (xx+rw)*zoom, y + (yy+rh)*zoom,
                              outline=t.INK, dash=(2, 2), tags="hover")

    def start(self, event):
        app = self.app
        self.focus_set()
        app.pause()
        world = self.world(event)
        scene, layer = app.scene, app.layer
        if not (0 <= world[0] < scene.width and 0 <= world[1] < scene.height):
            return
        if app.tool == "pick":
            app.set_color(render(scene, app.frame).getpixel(world))
            return
        if app.tool == "select":
            local = self.local(world)
            if local is not None:
                self.selection_before_drag = self.selection
                self.marquee_start = local
                self.motion(event)
            return
        if layer.locked or not layer.visible:
            app.say(tr('描画するにはレイヤーを表示し、ロックを解除してください'))
            return
        local = self.local(world)
        if local is None:
            app.say(tr('この位置は選択レイヤーの範囲外です'))
            return
        color = 0 if app.tool == "erase" else app.color
        if layer.kind == "pixel" and app.tool == "fill":
            app.perform({"op": "pixel.paint", "layer": layer.id, "frame": app.frame,
                         "color": color, "points": [local], "mode": "fill"})
            return
        if layer.kind == "tile":
            if app.tile is None and app.tool != "erase":
                app.say(tr('左のタイル欄でタイルを作成・選択してください'))
                return
            base = layer_pixels(scene, layer, app.frame, make_tiles(scene))
        else:
            base = layer_pixels(scene, layer, app.frame, {})
        if base is None:
            base = Image.new("L", (scene.width, scene.height))
        self.stroke = {"layer": layer.id, "frame": app.frame, "start": local, "last": local, "points": {},
                       "base": base, "preview": base.copy(), "color": color, "tile": None if app.tool == "erase" else app.tile,
                       "type": layer.kind, "mode": app.tool}
        self.motion(event)

    def motion(self, event):
        self.position(event)
        if self.marquee_start is not None:
            local = self.local(self.world(event))
            if local is not None:
                x, y = self.marquee_start
                self.selection = (min(x,local[0]), min(y,local[1]), max(x,local[0])+1, max(y,local[1])+1)
                self.selection_draw()
            return
        if self.stroke is None:
            return
        local = self.local(self.world(event))
        if local is None:
            return
        stroke, scene = self.stroke, self.app.scene
        if stroke["mode"] == "line" and stroke["type"] == "pixel":
            stroke["preview"] = stroke["base"].copy()
            stroke["points"].clear()
            start = stroke["start"]
        else:
            start = stroke["last"]
        if stroke["mode"] != "line" and self.app.layer.wrap and (abs(start[0]-local[0]) > scene.width / 2 or abs(start[1]-local[1]) > scene.height / 2):
            start = local
        for xx, yy in line(*start, *local):
            if stroke["type"] == "tile":
                n = scene.tile_size
                tx, ty = xx // n, yy // n
                if (tx, ty) in stroke["points"]:
                    continue
                stroke["points"][tx, ty] = None
                if stroke["tile"] is None:
                    tile = Image.new("L", (n,n))
                else:
                    tile = Image.frombytes("L", (n,n), bytes(scene.tile(stroke["tile"]).pixels))
                stroke["preview"].paste(tile, (tx*n, ty*n))
            else:
                stroke["points"][xx, yy] = None
                stroke["preview"].putpixel((xx, yy), stroke["color"])
        stroke["last"] = local
        self.draw()

    def finish(self, _):
        if self.marquee_start is not None:
            self.marquee_start = None
            self.selection_before_drag = None
            left,top,right,bottom = self.selection
            self.app.say(tr('選択範囲\u3000{0} × {1} px', right - left, bottom - top))
            return
        if self.stroke is None:
            return
        stroke = self.stroke
        self.stroke = None
        cmd = {"layer": stroke["layer"], "points": list(stroke["points"])}
        if stroke["type"] == "tile":
            cmd.update(op="tile.paint", tile=stroke["tile"])
        else:
            cmd.update(op="pixel.paint", color=stroke["color"], frame=stroke["frame"])
        if not self.app.perform(cmd):
            self.draw()

    def cancel(self):
        if self.marquee_start is not None:
            self.marquee_start = None
            self.selection = self.selection_before_drag
            self.selection_before_drag = None
            self.selection_draw()
        if self.stroke:
            self.stroke = None
            self.draw()
        return "break"

    def escape(self):
        self.cancel()
        self.clear_selection()
        return "break"
