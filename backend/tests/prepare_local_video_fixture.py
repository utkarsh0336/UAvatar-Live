"""Generate non-human motion-cue test cards, no portraits, camera or GPU."""
from pathlib import Path
import os
from PIL import Image, ImageDraw, ImageFont
from uav_backend.local_video_fixture import JPEG_NAMES

root=Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"/"video-rehearsal"
root.mkdir(parents=True,exist_ok=True)
fonts=Path(os.environ["WINDIR"])/"Fonts"
title=ImageFont.truetype(str(fonts/"segoeui.ttf"),26)
small=ImageFont.truetype(str(fonts/"segoeui.ttf"),17)
for name in JPEG_NAMES:
    im=Image.new("RGB",(480,270),"#121125")
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((28,28,452,242),radius=21,fill="#292248",outline="#9085ca",width=2)
    d.text((240,64),"LOCAL VIDEO REHEARSAL",font=title,anchor="mm",fill="#ffffff")
    d.text((240,96),"Test graphic only - no Nancy likeness",font=small,anchor="mm",fill="#dfd9ff")
    active=name.startswith("speak")
    color={"idle":"#c4b5fd","listening":"#85e2bf","thinking":"#93c5fd"}.get(name,"#ffa2d2")
    for i in range(5):
        height=(15+4*((i+int(name[-1]))%3)) if active else 10+(1 if i==2 else 0)*6
        d.rounded_rectangle((191+i*21,150-height,201+i*21,150+height),radius=4,fill=color)
    d.text((240,195),"Speaking cue" if active else name.capitalize()+" cue",font=small,anchor="mm",fill=color)
    im.save(root/(name+".jpg"), quality=86, format="JPEG")
print("Prepared six synthetic local video wire-test frames.")
