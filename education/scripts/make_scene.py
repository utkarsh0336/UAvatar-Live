"""Build the classroom scene: Nancy (approved portrait) matted onto a classroom wall
next to an empty whiteboard.  Outputs (build/scene/):
  scene_full.png  1600x900  full scene (wall + board frame + Nancy)       -> page background
  nancy_src.png   800x900   left panel (x 0..800) of scene_full           -> Ditto source image
  alpha.png       matte used, for review
  layout.json     board rectangle etc. in scene pixels
Matting: rembg (MIT) with BiRefNet-portrait (MIT); foreground colour
decontamination with pymatting (MIT) so the old bright-window halo is removed.
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
SRC = "/mnt/c/Users/USER/Documents/UAvatar-private/fh-pro-smoke-01/presenter.png"
out = f"{E}/build/scene"; os.makedirs(out, exist_ok=True)
W, H = 1600, 900

img = Image.open(SRC).convert("RGB")            # 1672x941
alpha_path = f"{out}/alpha_raw.png"
if not os.path.exists(alpha_path):
    from rembg import new_session, remove
    sess = new_session(sys.argv[1] if len(sys.argv) > 1 else "birefnet-portrait")
    m = remove(img, session=sess, only_mask=True)
    m.save(alpha_path)
alpha = np.asarray(Image.open(alpha_path).convert("L"), np.float64) / 255.0

# remove the office chair: it is dark and sits outside the hair/body silhouette.
rgb = np.asarray(img, np.float64) / 255.0
lum = rgb.mean(2)
dark = (lum < 0.16)
yy, xx = np.mgrid[0:alpha.shape[0], 0:alpha.shape[1]]
# chair back is roughly x 340..1330, y 270..941 and very dark & desaturated
sat = rgb.max(2) - rgb.min(2)
# BiRefNet keeps one patch of the chair back beside her right shoulder (portrait x>1090, y 380..610).
# Only there, drop dark pixels (her hair there is blonde, the chair is near-black).
region = (xx > 1090) & (yy > 380) & (yy < 610)
chair = region & (lum < 0.30)
alpha = np.where(chair, 0.0, alpha)
# and anything that is left in that patch and isolated: fade it
alpha = np.where(region & (alpha < 0.6), 0.0, alpha)
# chair armrests at the bottom corners (below her sleeves): dark pixels only
arm = ((xx > 1230) | (xx < 440)) & (yy > 680) & (lum < 0.30)
alpha = np.where(arm, 0.0, alpha)
alpha = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3)), np.float64) / 255

# decontaminate edge colours (estimate true foreground behind semi-transparent hair)
from pymatting import estimate_foreground_ml
small = 0.5
im_s = img.resize((img.width // 2, img.height // 2), Image.LANCZOS)
a_s = Image.fromarray((alpha * 255).astype(np.uint8)).resize(im_s.size, Image.LANCZOS)
fg_s = estimate_foreground_ml(np.asarray(im_s, np.float64) / 255, np.asarray(a_s, np.float64) / 255)
fg = np.asarray(Image.fromarray((np.clip(fg_s, 0, 1) * 255).astype(np.uint8)).resize(img.size, Image.LANCZOS), np.float64) / 255
# keep original pixels where fully opaque (identity preserved), estimated colour only at edges
w_edge = np.clip((1 - alpha) * 4, 0, 1)[..., None]
fg = rgb * (1 - w_edge) + fg * w_edge
# semi-transparent outer strands that were in front of the black chair come out grey:
# thin those out (blonde strands keep their alpha, dark contaminated ones fade).
fl = fg.mean(2)
grey = (alpha < 0.85) & (fl < 0.45) & (yy > 250)
alpha = np.where(grey, alpha * np.clip((fl - 0.15) / 0.30, 0, 1) ** 1.5, alpha)

# ---- wall plate ----
def lerp(c1, c2, t): return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))
wall = Image.new("RGB", (W, H))
px = wall.load()
top, bot = (226, 229, 219), (203, 210, 198)      # warm sage painted wall
for y in range(H):
    c = lerp(top, bot, y / H)
    for x in range(W): px[x, y] = c
wall = np.asarray(wall, np.float64) / 255
# soft key light from upper-left (matches Nancy's key) + vignette
yy2, xx2 = np.mgrid[0:H, 0:W]
light = np.exp(-(((xx2 - 380) / 900) ** 2 + ((yy2 - 150) / 700) ** 2)) * 0.06
vig = 1 - 0.10 * (((xx2 - W / 2) / (W / 2)) ** 2 + ((yy2 - H / 2) / (H / 2)) ** 2)
wall = np.clip((wall + light[..., None]) * vig[..., None], 0, 1)
# skirting / dado rail line low on the wall
wall[700:706, :, :] = wall[700:706, :, :] * 0.86

scene = Image.fromarray((wall * 255).astype(np.uint8))
d = ImageDraw.Draw(scene)
BX0, BY0, BX1, BY1 = 836, 64, 1572, 650           # board outer frame
d.rounded_rectangle([BX0 + 6, BY0 + 10, BX1 + 6, BY1 + 14], 8, fill=(170, 176, 166))   # drop shadow (blurred below)
scene = scene.filter(ImageFilter.GaussianBlur(0))
sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).rounded_rectangle([BX0 + 4, BY0 + 10, BX1 + 10, BY1 + 18], 10, fill=90)
sh = sh.filter(ImageFilter.GaussianBlur(14))
scene = Image.composite(Image.new("RGB", (W, H), (120, 126, 116)), scene, sh)
d = ImageDraw.Draw(scene)
d.rounded_rectangle([BX0, BY0, BX1, BY1], 8, fill=(132, 92, 56))                   # wood frame
d.rectangle([BX0 + 14, BY0 + 14, BX1 - 14, BY1 - 14], fill=(250, 250, 245))         # writing surface
d.rounded_rectangle([BX0 + 20, BY1 - 2, BX1 - 20, BY1 + 16], 4, fill=(107, 69, 41)) # marker tray
for i, c in enumerate([(29, 79, 184), (224, 83, 63), (31, 122, 77)]):
    d.rounded_rectangle([BX0 + 70 + i * 64, BY1 - 8, BX0 + 118 + i * 64, BY1 + 2], 3, fill=c)
# subtle sheen on the board
sheen = Image.new("L", (W, H), 0); ImageDraw.Draw(sheen).polygon([(BX0 + 60, BY0 + 14), (BX0 + 260, BY0 + 14), (BX0 + 120, BY1 - 14), (BX0 - 80, BY1 - 14)], fill=22)
sheen = sheen.filter(ImageFilter.GaussianBlur(30))
scene = Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), scene, sheen)

# ---- place Nancy ----
S = 0.85
nw, nh = int(img.width * S), int(img.height * S)
fg_i = Image.fromarray((fg * 255).astype(np.uint8)).resize((nw, nh), Image.LANCZOS)
a_i = Image.fromarray((alpha * 255).astype(np.uint8)).resize((nw, nh), Image.LANCZOS)
ox = 400 - int(850 * S)        # her body centre (x~850 in the portrait) -> x=400
oy = H - nh                    # bottom-aligned (framed at mid-torso)
# light grading so she sits in the room: slightly lower contrast + warm-neutral balance
f = np.asarray(fg_i, np.float64) / 255
f = 0.035 + f * 0.95
f = f * np.array([1.0, 0.995, 0.985])
fg_i = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8))
# soft contact shadow on the wall behind her (key light from upper left -> shadow to the right)
shadow = Image.new("L", (W, H), 0); shadow.paste(a_i, (ox + 26, oy + 18))
shadow = shadow.filter(ImageFilter.GaussianBlur(28)).point(lambda v: int(v * 0.22))
scene = Image.composite(Image.new("RGB", (W, H), (70, 76, 66)), scene, shadow)
full_a = Image.new("L", (W, H), 0); full_a.paste(a_i, (ox, oy))
full_fg = Image.new("RGB", (W, H)); full_fg.paste(fg_i, (ox, oy))
scene = Image.composite(full_fg, scene, full_a)

scene.save(f"{out}/scene_full.png")
scene.crop((0, 0, 800, 900)).save(f"{out}/nancy_src.png")
full_a.save(f"{out}/alpha.png")
os.makedirs(f"{E}/inspect", exist_ok=True)
scene.crop((100, 80, 800, 700)).save(f"{E}/inspect/scene_zoom.png")
json.dump({"W": W, "H": H, "board_outer": [BX0, BY0, BX1, BY1],
           "board_inner": [BX0 + 14, BY0 + 14, BX1 - 14, BY1 - 14], "nancy_panel": [0, 0, 800, 900],
           "nancy_scale": S, "nancy_offset": [ox, oy]}, open(f"{out}/layout.json", "w"), indent=1)
print("ok", ox, oy, nw, nh)
