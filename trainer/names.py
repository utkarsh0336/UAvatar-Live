"""The words that the pages show for the names in the lists of trainer/data and in the contract."""

# The 27 pictures of one avatar. "Left" and "right" are the sides of the picture.
PICTURES = {
    "head_front": "Front, smiling",
    "head_neutral": "Front, neutral",
    "head_speaking": "Speaking",
    "head_listening": "Listening",
    "head_looking_up": "Looking up",
    "head_45_left": "45° left",
    "head_45_right": "45° right",
    "head_90_left": "Left side",
    "head_90_right": "Right side",
    "head_135_left": "135° left",
    "head_135_right": "135° right",
    "head_back": "Back of the head",
    "body_front": "Whole body, front",
    "body_45_left": "Whole body, 45° left",
    "body_45_right": "Whole body, 45° right",
    "body_90_left": "Whole body, left side",
    "body_90_right": "Whole body, right side",
    "body_135_left": "Whole body, 135° left",
    "body_135_right": "Whole body, 135° right",
    "body_back": "Whole body, back",
    "board_explaining": "At the board, explaining",
    "board_writing": "At the board, writing",
    "board_looking_back": "Looking back at the class",
    "board_pointing": "Pointing at the board",
    "board_listening": "At the board, listening",
    "board_closeup": "Close to the camera",
    "hand_with_stylus": "Hand with the stylus",
}
# These show no face, or perhaps none. Every other picture shows exactly one.
MAYBE_NO_FACE = ("head_back", "body_back", "hand_with_stylus")
# The eight places on the page with the photos. More photos are welcome, these help most.
UPLOAD = ("head_front", "head_45_left", "head_45_right", "head_90_left", "head_90_right", "head_back", "body_front", "body_back")

# The eight steps of an avatar.
STEPS = {
    "upload": ("Upload", "The photos arrive."),
    "check": ("Check", "Missing sides are added."),
    "look": ("Look", "The avatar must look like the photos."),
    "movements": ("Movements", "Teaching at the board, clip by clip."),
    "voice": ("Voice", "The voice that you chose learns to read."),
    "face": ("Face and lips", "The lips must fit the voice."),
    "teach": ("Teach", "The avatar gives a first lesson."),
    "publish": ("Publish", "Only after your yes."),
}
# What is made without a page of its own: the step to which it belongs, its name, its folder.
OTHERS = {
    "look": ("look", "The look add-on", "look"),
    "voice_text": ("voice", "Ten minutes of the chosen voice", "voice/text"),
    "voice_addon": ("voice", "The voice add-on", "voice/addon"),
    "voice_test": ("voice", "Twenty test sentences", "voice/test"),
    "lips": ("face", "Lips and voice", "face/lips"),
    "lesson": ("teach", "The sample lesson", "lesson"),
}
OPTIONAL = ("look",)  # good to have, and an avatar is ready without it: 27 pictures and 8 poses passed every check in December 2026 without the look add-on, and no tool makes it yet
LESSON = "lesson.json"  # the file of the sample lesson, in the form of contract.Lesson
STARTS = "start.png"  # beside the clip of an expression: its best picture, where the live face begins
TIMELINE = "timeline.json"  # beside it: its timeline, worked out by the service each time (trainer/live/timeline.py)
SPEAKING = "speaking.json"  # beside it, if there are any: his speaking films, and which sentence is in which (trainer/steps/speaking_lesson.py)
TRACK = "clip.json"  # beside a finished clip.mp4: where the tip of the stylus and the head are in each picture (trainer/steps/finish.py)
# What I judge: the first two at the first yes, the other six at the second.
PARTS = {
    "pictures": "Pictures",
    "voices": "Voices",
    "look": "Look",
    "movements": "Movements",
    "expressions": "Facial expressions",
    "voice": "Voice",
    "writing": "Writing on the smart board",
    "questions": "Answering questions",
}
MOST_AGAIN = 3  # so often a part that I mark is made again
NOT_YET = "This place cannot do it yet: it comes with one of the next prompts."
