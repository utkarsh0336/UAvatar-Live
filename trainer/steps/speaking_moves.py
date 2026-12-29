"""What his hands and his head do while he speaks, step by step, for a model that can be told (AptAvatar, to be tested). SoulX-FlashTalk cannot: it has one sentence for the whole
film, and his hands opened the same way again and again (three judges, 27 December 2026).

The makers write these sentences in Chinese, in a form with numbers of pictures: "步骤1：*帧 0~20*... 步骤2：*帧 25~45*... 步骤3：*帧 50~70*..." ("step 1: *pictures 0 to 20* ...",
examples/woman_template.txt in their code). The model learned them so, and here they have the same form. The English beside each one says what stands there.

Only small, slow movements that end where they began, in front of the belly: fast hands melt into mittens. No thing is named: what is named comes into the picture.
"""
from __future__ import annotations

from .speaking_program import APT, PER_SECOND, steps

PARTS = ((0, 20), (25, 45), (50, 70))  # pictures of one step, as in the examples of the makers
STANDS = "男老师面向镜头站立，"  # The teacher (a man) stands and faces the camera,
BREATH = 0.5  # seconds: a pause between two sentences is no rest
AT_REST = "双手自然合拢放在身前，嘴唇闭合，安静地看着镜头，轻轻呼吸，身体保持稳定。"  # his hands lie together before him, lips closed, he looks quietly into the camera, breathes gently, stands steady
WITH_HANDS = (
    "右手缓缓抬至腹部前方，掌心向上，随后慢慢放回身前，目光注视镜头。",  # the right hand rises slowly to the belly, palm up, and goes slowly back
    "双手自然合拢放在身前，头部轻轻点一下，目光注视镜头。",  # hands together before him, one small nod
    "左手缓缓抬至腹部前方，手指自然弯曲，随后慢慢放回身前，目光注视镜头。",  # the left hand rises slowly to the belly, fingers bent as they are at rest, and goes back
    "双手在身前掌心相对，保持一小段距离，随后慢慢合拢，目光注视镜头。",  # the palms face each other with a small space between them, then the hands come together
    "双手自然合拢放在身前，身体微微前倾，随后回正，目光注视镜头。",  # hands together, he leans a little forward and back
    "右手轻轻放在胸前，随后慢慢放回身前，目光注视镜头。",  # the right hand rests on his chest for a moment and goes back
)
WITH_HIS_HEAD = (  # the near camera sees no hands
    "头部轻轻点一下，目光注视镜头，表情亲切。",  # one small nod, a friendly face
    "头部微微偏向一侧，随后回正，目光注视镜头。",  # the head leans a little to one side and comes back
    "身体保持稳定，眉毛轻轻抬起，随后放松，目光注视镜头。",  # he stands steady, the eyebrows rise a little and relax
)


def of(pictures: int, sentences: list[dict], near: bool = False, first: int = 0) -> list[str]:
    """One sentence for each step of a film with so many pictures. `sentences`: where his words are ([{"at", "seconds"}], in seconds); beside them his hands are at rest.
    `first`: with which movement he begins, so that two films of a lesson do not move in the same way."""
    does, out, turn = WITH_HIS_HEAD if near else WITH_HANDS, [], first
    for n in range(steps(pictures, APT)):
        said = ""
        for k, (begin, end) in enumerate(PARTS, 1):
            middle = (n * APT.new + (begin + end) / 2) / PER_SECOND
            speaks = any(s["at"] - BREATH <= middle <= s["at"] + s["seconds"] + BREATH for s in sentences)
            said += f"步骤{k}：*帧 {begin}~{end}*{STANDS if k == 1 else ''}{does[turn % len(does)] if speaks else AT_REST}"
            turn += speaks
        out.append(said)
    return out
