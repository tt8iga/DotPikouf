"""Original layered sample scene: a lantern by the mountain lake."""

from .i18n import tr

from random import Random

from PIL import Image, ImageDraw

from .model import Layer, Scene, Tile

def sample_scene():
    w, h = 160, 100
    scene = Scene(tr('湖畔の灯り'), w, h)
    rng = Random(73)

    def art():
        image = Image.new("L", (w, h))
        return image, ImageDraw.Draw(image)

    def add(image, id_, name, **settings):
        layer = Layer(id_, name, cels={0: bytearray(image.tobytes())}, **settings)
        scene.layers.append(layer)
        return layer

    sky, d = art()
    for y, color in [(0, 1), (15, 2), (31, 3), (44, 4), (51, 5), (57, 6), (62, 7), (67, 8)]:
        d.rectangle((0, y, w, h), fill=color)
    for _ in range(83):
        x, y = rng.randrange(w), rng.randrange(45)
        d.point((x, y), fill=rng.choice([4, 5, 6, 8]))
    for x, y in [(25, 12), (52, 22), (111, 14), (143, 32), (88, 8), (11, 32)]:
        d.line((x - 1, y, x + 1, y), fill=6)
        d.line((x, y - 1, x, y + 1), fill=6)
        d.point((x, y), fill=32)
    d.ellipse((103, 17, 129, 43), fill=8)
    for y, a, b, color in [(25, 113, 129, 9), (30, 103, 121, 7), (35, 105, 116, 9), (39, 113, 127, 8)]:
        d.line((a, y, b, y), fill=color)
    for x, y, length in [(7, 40, 36), (0, 42, 26), (63, 35, 23), (119, 39, 36), (133, 49, 35), (74, 47, 29)]:
        d.line((x, y, min(x + length, w - 1), y), fill=7)
        d.line((x + 10, y + 1, min(x + length + 3, w - 1), y + 1), fill=6)
    add(sky, "sky", tr('夜空'), wrap=True)

    distant, d = art()
    d.polygon([(0, 60), (13, 54), (26, 47), (45, 31), (51, 36), (56, 38), (65, 47),
               (74, 54), (95, 46), (112, 53), (131, 43), (146, 48), (159, 47), (159, 78), (0, 78)], fill=4)
    d.polygon([(27, 48), (45, 31), (51, 36), (56, 38), (65, 47), (55, 44), (50, 42),
               (45, 45), (44, 39), (35, 45)], fill=6)
    d.polygon([(44, 39), (45, 31), (51, 36), (56, 38), (55, 40), (48, 36)], fill=7)
    d.polygon([(0, 62), (21, 52), (38, 58), (54, 53), (71, 61), (92, 48), (104, 55),
               (127, 62), (144, 53), (159, 54), (159, 77), (0, 77)], fill=3)
    d.polygon([(0, 65), (17, 61), (48, 63), (70, 67), (90, 58), (103, 59),
               (126, 65), (142, 60), (159, 61), (159, 78), (0, 78)], fill=15)
    for x in range(1, w, 2):
        y = rng.choice([63, 64, 65, 66, 67, 68, 69])
        d.line((x, y, x, 75), fill=rng.choice([15, 16, 2]))
    add(distant, "mountain", tr('遠くの山'), parallax=30, wrap=True)

    lake, d = art()
    for y, color in [(69, 26), (74, 27), (83, 26), (93, 25)]:
        d.rectangle((0, y, 159, 99), fill=color)
    for _ in range(160):
        y = rng.randrange(71, 100)
        x = rng.randrange(w)
        d.line((x, y, x + rng.randrange(1, 10), y), fill=rng.choice([25, 26, 27, 28]))
    add(lake, "lake", tr('湖'), parallax=10, wrap=True)

    shore, d = art()
    d.polygon([(0, 70), (31, 70), (48, 73), (59, 70), (66, 66), (83, 66),
               (93, 68), (100, 72), (112, 73), (101, 76), (44, 76), (26, 74), (0, 75)], fill=15)
    d.line((1, 71, 31, 71, 47, 74, 63, 71, 71, 69, 88, 69, 104, 74), fill=19)
    d.line((42, 76, 94, 76, 109, 74), fill=17)

    def tree(x, y, length, dark, shade):
        d.line((x, y - 1, x, y + length + 1), fill=dark, width=2)
        for start, spread in [(0, 3), (length // 4, 5), (length // 2, 7)]:
            tip = y + start
            base = y + start + max(5, length // 2)
            d.polygon([(x, tip), (x - spread, base), (x - 2, base - 1),
                       (x + spread, base + 1), (x + 2, base - 2)], fill=dark)
            d.line((x - spread + 1, base - 1, x - 2, base - 3), fill=shade)

    for x, y, size in [(5, 30, 38), (16, 49, 20), (25, 45, 26), (37, 56, 15),
                       (49, 60, 11), (56, 54, 17), (98, 56, 16), (105, 46, 26),
                       (117, 52, 20), (126, 49, 24), (135, 41, 31), (146, 32, 42), (157, 43, 31)]:
        tree(x, y, size, 15 if x % 2 else 2, 17)
    for _ in range(105):
        x, y = rng.randrange(w), rng.randrange(69, 75)
        if shore.getpixel((x, y)):
            d.point((x, y), fill=rng.choice([16, 17, 18, 19]))
    add(shore, "forest", tr('森と岸辺'), parallax=65, wrap=True)

    cabin, d = art()
    d.rectangle((68, 53, 92, 69), fill=13)
    d.rectangle((70, 54, 89, 68), fill=23)
    for y in (56, 59, 62, 65, 68):
        d.line((71, y, 90, y), fill=24)
    d.rectangle((85, 44, 88, 54), fill=12)
    d.line((84, 44, 89, 44), fill=23)
    d.polygon([(63, 55), (75, 43), (79, 43), (97, 54), (95, 56), (69, 56)], fill=12)
    d.line((63, 55, 75, 43, 79, 43, 96, 54), fill=11)
    d.line((72, 49, 80, 49, 92, 55), fill=10)
    d.line((69, 54, 74, 49, 77, 45), fill=8)
    d.rectangle((73, 57, 78, 63), fill=9)
    d.rectangle((74, 58, 77, 61), fill=32)
    d.line((75, 58, 75, 63), fill=23)
    d.rectangle((84, 60, 88, 68), fill=12)
    d.point((85, 64), fill=9)
    d.line((68, 69, 95, 69), fill=22)
    d.line((85, 70, 94, 70), fill=23)
    d.line((89, 71, 99, 72), fill=20)
    d.line((95, 67, 95, 72), fill=13)
    d.point((95, 66), fill=9)
    add(cabin, "cabin", tr('山小屋'), parallax=65)

    foreground, d = art()
    d.polygon([(0, 83), (8, 86), (18, 89), (28, 91), (39, 94), (55, 99), (0, 99)], fill=15)
    d.polygon([(159, 83), (151, 86), (146, 92), (131, 94), (122, 99), (159, 99)], fill=15)
    for _ in range(155):
        x, y = rng.randrange(w), rng.randrange(80, h)
        if foreground.getpixel((x, y)):
            d.point((x, y), fill=rng.choice([16, 17, 18, 19, 20]))
            if x % 5 == 0:
                d.line((x - 1, y - 2, x, y), fill=17)
    for x, y in [(7, 91), (12, 94), (22, 96), (144, 93), (151, 89), (155, 93)]:
        d.line((x, y + 3, x, y - 3), fill=19)
        d.line((x - 2, y - 1, x, y + 1, x + 2, y - 1), fill=18)
        d.point((x, y - 3), fill=22)
    add(foreground, "grass", tr('手前の草'), parallax=100, wrap=True)

    smoke, d = art()
    for x, y in [(87, 41), (88, 40), (89, 38), (88, 37), (88, 35), (89, 34), (91, 32), (94, 31)]:
        d.point((x, y), fill=6 if y < 37 else 7)
    top = add(smoke, "smoke", tr('煙'), parallax=65, opacity=68)
    top.keys.update({0: {"x": 0, "y": 0, "opacity": 65}, 12: {"x": 2, "y": -1, "opacity": 90},
                     24: {"x": 4, "y": -2, "opacity": 30}, 36: {"x": 2, "y": -1, "opacity": 48}})
    scene.camera_x = 3
    scene.effects["particles"].update(enabled=True, count=39, speed=2, color=9, seed=96)
    scene.effects["light"].update(enabled=True, x=76, y=61, radius=18, strength=37)
    scene.effects["water"].update(enabled=True, line=76, amplitude=2, opacity=52, color=27)

    for tile_id, name, colors in [("moss", tr('苔石'), [16, 17, 18, 19]), ("water", tr('さざ波'), [26, 27, 28]),
                                  ("glow", tr('小花'), [17, 19, 20, 9])]:
        values = bytearray(64)
        for y in range(8):
            for x in range(8):
                if tile_id == "water" or ((x - 3.5) ** 2 + (y - 3.5) ** 2 < 14 and rng.random() > .13):
                    values[y * 8 + x] = rng.choice(colors)
        scene.tiles.append(Tile(tile_id, name, values))
    return scene
