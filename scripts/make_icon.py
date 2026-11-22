"""Creates assets/nitro.ico (same lightning icon as the tray). Already included - only needed if you change the design."""
import os
from PIL import Image, ImageDraw

def draw(size):
    s = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4 * s, 4 * s, 60 * s, 60 * s), radius=12 * s, fill=(20, 20, 25), outline=(255, 0, 80), width=max(1, round(4 * s)))
    d.polygon([(x * s, y * s) for x, y in [(36, 12), (20, 36), (32, 36), (26, 52), (44, 28), (32, 28)]], fill=(0, 240, 255))
    return img

here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, "..", "assets", "nitro.ico")
draw(256).save(out, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("written", os.path.abspath(out))
