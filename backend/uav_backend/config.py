"""Backend settings from backend/.env plus the process environment (environment wins).

Secrets are held in memory only. `describe()` never includes secret values.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATH = BACKEND_DIR / ".env"
SECRET_KEYS = {"GROQ_API_KEY", "SESSION_SECRET"}
MODELS = Path.home() / ".cache" / "uavatar-live" / "models"
PRIVATE = Path.home() / "Documents" / "UAvatar-private"
PARTS = ("listen", "stop", "pause", "languages", "manner")  # of UAV_INTERACTION and SOFIA_INTERACTION (docs/STRICT_INTERACTION.md)
ALONE = ("hush",)  # not in "all": only by its own name ("all,hush"), until the owner has heard it


def parts_of(name: str, text: str, alone: tuple = ALONE) -> tuple[str, ...]:
    """"listen, stop" or "all" -> the parts, always in the same order. Empty, "0" and "off": none. A word that is no part is refused at the start: nobody should think that something is on."""
    words = [w for w in text.lower().replace(";", ",").replace(" ", ",").split(",") if w]
    if not words or words in (["0"], ["off"], ["none"]):
        return ()
    if wrong := [w for w in words if w not in PARTS + alone and w != "all"]:
        raise ValueError(f"{name}: there is no part {wrong[0]!r}; the parts are {', '.join(PARTS)}, or all{''.join(f', and beside all: {p}' for p in alone)}")
    if "hush" in words and not {"stop", "all"} & {*words}:
        raise ValueError(f"{name}: hush needs stop")
    return tuple(p for p in PARTS if p in words or "all" in words) + tuple(p for p in alone if p in words)


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


@dataclass
class Settings:
    llm_provider: str = "groq"
    groq_api_key: str = field(default="", repr=False)
    groq_free_plan_confirmed: bool = False  # explicit owner declaration, not provider billing proof
    groq_model: str = "openai/gpt-oss-20b"
    groq_reasoning_effort: str = "low"
    groq_max_completion_tokens: int = 400
    groq_base_url: str = "https://api.groq.com/openai/v1"
    whisper_model_dir: str = ""
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_languages_dir: str = ""  # a Whisper of many languages (small, MIT); loaded only with the part "languages" of UAV_INTERACTION
    kokoro_model: str = ""
    kokoro_voices: str = ""
    kokoro_voice: str = "af_heart"
    kokoro_speed: float = 1.0
    host: str = "127.0.0.1"
    port: int = 8787
    env_path: str = ""
    # --- Video replies (optional) ---
    video_renderer: str = "none"        # none | fixture | infinitetalk
    live_avatar: str = "none"           # none | musetalk (streaming benchmark via SSH tunnel; never in hosted)
    live_avatar_port: int = 8790
    live_speech_port: int = 0           # GPU speech worker port (0 = keep CPU Whisper/Kokoro) for LIVE_AVATAR=musetalk
    live_label: str = "benchmark"       # label next to "AI-generated" for a static (tunnel/fake) live renderer
    live_gpu: str = "none"              # none | runpod | modal (a GPU on demand with spending caps; needs RUNPOD_API_KEY, or the Modal token)
    presenter_image: str = ""
    video_out_dir: str = ""
    fixture_render_delay_s: float = 3.0
    fixture_fail_turns: str = ""        # comma list of turn ids that the fixture renderer fails (tests)
    it_ssh_host: str = ""
    it_ssh_port: int = 22
    it_ssh_key: str = ""
    it_known_hosts: str = ""
    it_remote_root: str = "/root/uav-it"
    # --- Hosted deployment (DEPLOY_MODE=hosted) ---
    deploy_mode: str = "local"          # local | hosted
    public_origins: str = ""            # comma list, e.g. https://nancy.example.com
    access_code_hashes: str = ""        # comma list of sha256 hex digests (python -m uav_backend.access hash)
    session_secret: str = field(default="", repr=False)
    static_dir: str = ""                # built frontend (frontend/dist), served in hosted mode
    media_dir: str = ""                 # private portrait folder, served at /local-media/
    max_call_s: int = 900
    max_calls: int = 1                  # concurrent calls (pilot limit)
    video_max_waiting: int = 1          # render jobs from all callers allowed to wait behind the running one
    trust_proxy: bool = False           # read the client address from X-Forwarded-For (behind the edge proxy)
    sales_pilot_prewarm: bool = True     # first audio chunks; only used by sales-pilot-local
    sales_variation: bool = False        # SALES_VARIATION=1: varied wording of the same reviewed lines (site)
    sales_coaching_brief: bool = True    # coaching turns get the distilled KB playbook (rollback: SALES_COACHING_BRIEF=0)
    sales_router_provider: str = "groq"   # "local": fine-tuned router on this PC, Groq router as fallback
    sales_router_model: str = "nancy-router-qwen35-0.8b"
    sales_router_url: str = "http://127.0.0.1:11500"   # Ollama /api/chat protocol (router_cls.py serve, or Ollama)
    sales_router: bool = True            # groq-sales-local: model labels the turn, cards speak (rollback: SALES_ROUTER=0)
    knowledge: str = ""                  # KNOWLEDGE=spm: every avatar answers by profile and approved cards (brain.py); "": as before
    knowledge_dir: str = field(default="", repr=False)  # private folder, one folder for each pack with its cards.json
    voices: dict = field(default_factory=dict)  # VOICE_<ID OF THE AVATAR>: which voice he has (voice_choice.py); none: as before
    voice_ready_dir: str = field(default="", repr=False)  # private folder, one folder for each avatar with index.json and its sentences as sound
    voice_kept_dir: str = field(default="", repr=False)   # private folder for the sentences of the cards once they are made (voices.py); "": only in memory
    brain_topics: bool = True            # with KNOWLEDGE: the language model names the topic of an open turn, a card speaks (topics.py; rollback: BRAIN_TOPICS=0)
    sees: bool = False                   # SEES=1: after the visitor's yes his own browser says what he does: nods, looks away (seeing.py). No picture leaves it. Needs KNOWLEDGE
    reactions: bool = False              # UAV_REACTIONS=1: nods, smiles and the voice follow what was said (reactions.py, docs/REACTIONS.md); needs KNOWLEDGE. Off: as before, to the last byte
    interaction: tuple = ()              # UAV_INTERACTION=listen,stop,pause,languages,manner or all: he listens while the person speaks (docs/STRICT_INTERACTION.md); needs KNOWLEDGE. Empty: as before, to the last byte
    interaction_log: bool = False        # UAV_INTERACTION_LOG=1: with it, the times that the page has measured go into the log of the server; numbers only
    public_calls: bool = False           # PUBLIC_CALLS=1: 2-minute calls for visitors without an account (visitors.py); needs KNOWLEDGE
    public_call_s: int = 120
    public_calls_a_day: int = 3          # of one browser and one address; the page says 3
    public_gap_s: int = 60               # between two calls of one browser or one address
    live_gpu_usual_start_s: int = 0      # what the first visitors read as long as this server has measured no start itself; 0: no number
    costs_file: str = ""                 # private cost log, one line a day (costs.py); "": beside VISITORS_FILE or in LIVE_GPU_KEY_DIR
    visitors_file: str = ""              # counts of today (hashes, no address), private; "": in memory only
    sales_nancy: bool = False           # SALES_NANCY=1: Sales Nancy instructions + meeting state (rollback: 0)

    sofia_live: bool = False
    sofia_voice_dir: str = ""
    sofia_ollama: str = "http://127.0.0.1:11634"
    sofia_per_minute: int = 6  # questions of one visitor
    sofia_spoken_dir: str = ""  # a private folder with spoken sentences of the cards (python -m uav_backend.sofia_live speak)
    sofia_interaction: tuple = ()  # SOFIA_INTERACTION=listen,stop,pause,languages,manner or all: Sofia listens while the visitor speaks (docs/STRICT_INTERACTION.md); empty: as before, to the last byte

    @property
    def hosted(self) -> bool:
        return self.deploy_mode == "hosted"

    @property
    def groq_key_configured(self) -> bool:
        k = self.groq_api_key.strip()
        return bool(k) and not k.startswith("your-")

    def describe(self) -> dict:
        """Safe summary for /api/health and logs: no secret values."""
        return {
            "llm_provider": self.llm_provider,
            "groq_model": self.groq_model,
            "groq_key_configured": self.groq_key_configured,
            "stt": {"model": Path(self.whisper_model_dir).name, "device": self.whisper_device,
                    "compute_type": self.whisper_compute_type},
            "tts": {"engine": "kokoro-onnx", "voice": self.kokoro_voice},
            "env_file": self.env_path,
            "video_renderer": self.video_renderer,
            "deploy_mode": self.deploy_mode,
            "sales_nancy": self.sales_nancy,
            "knowledge": self.knowledge,
            "sees": self.sees,
            **({"reactions": True} if self.reactions else {}),
            **({"interaction": list(self.interaction)} if self.interaction else {}),
        }


    @property
    def sales_pipeline(self) -> bool:
        """Grounded cards, router, coaching and pacing: the local pilot, or the same pipeline on the hosted site."""
        return self.llm_provider in ("groq-sales-local", "groq-sales")

def load_settings(env_path: Path | None = None) -> Settings:
    path = env_path or Path(os.environ.get("UAV_ENV_FILE", DEFAULT_ENV_PATH))
    v = {**read_env_file(path), **{k: os.environ[k] for k in os.environ if k.isupper()}}

    def get(key: str, default: str) -> str:
        val = v.get(key, "")
        return val if val != "" else default

    interaction = parts_of("UAV_INTERACTION", get("UAV_INTERACTION", ""))
    return Settings(
        sofia_live=get("SOFIA_LIVE", "0") == "1",
        sofia_voice_dir=get("SOFIA_VOICE_DIR", ""),
        sofia_per_minute=int(get("SOFIA_PER_MINUTE", "6")),
        sofia_spoken_dir=get("SOFIA_SPOKEN_DIR", ""),
        sofia_interaction=parts_of("SOFIA_INTERACTION", get("SOFIA_INTERACTION", ""), ()),
        sofia_ollama="" if (small := get("SOFIA_OLLAMA", "http://127.0.0.1:11634")) == "off" else small,  # off: her prepared lines and the cards, no free talk
        llm_provider=get("LLM_PROVIDER", "groq").lower(),
        groq_api_key=v.get("GROQ_API_KEY", ""),
        groq_free_plan_confirmed=v.get("GROQ_FREE_PLAN_CONFIRMED", "") == "1",
        groq_model=get("GROQ_MODEL", "openai/gpt-oss-20b"),
        groq_reasoning_effort=v.get("GROQ_REASONING_EFFORT", "low"),
        groq_max_completion_tokens=int(get("GROQ_MAX_COMPLETION_TOKENS", "400")),
        groq_base_url=get("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        whisper_model_dir=get("WHISPER_MODEL_DIR", str(MODELS / "whisper" / "base.en")),
        whisper_device=get("WHISPER_DEVICE", "cpu"),
        whisper_compute_type=get("WHISPER_COMPUTE_TYPE", "int8"),
        whisper_languages_dir=get("WHISPER_LANGUAGES_DIR", str(MODELS / "whisper" / "small")),
        kokoro_model=get("KOKORO_MODEL", str(MODELS / "kokoro" / "kokoro-v1.0.onnx")),
        kokoro_voices=get("KOKORO_VOICES", str(MODELS / "kokoro" / "voices-v1.0.bin")),
        kokoro_voice=get("KOKORO_VOICE", "af_heart"),
        kokoro_speed=float(get("KOKORO_SPEED", "1.0")),
        host=get("BACKEND_HOST", "127.0.0.1"),
        port=int(get("BACKEND_PORT", "8787")),
        env_path=str(path),
        live_speech_port=int(get("LIVE_SPEECH_PORT", "0")),
        live_label=get("LIVE_LABEL", "benchmark"),
        live_gpu=get("LIVE_GPU", "none").lower(),
        video_renderer=get("VIDEO_RENDERER", "none").lower(),
        live_avatar=get("LIVE_AVATAR", "none").lower(),
        live_avatar_port=int(get("LIVE_AVATAR_PORT", "8790")),
        presenter_image=get("PRESENTER_IMAGE", str(PRIVATE / "fh-pro-smoke-01" / "presenter.png")),
        video_out_dir=get("VIDEO_OUT_DIR", str(PRIVATE / "video-replies")),
        fixture_render_delay_s=float(get("FIXTURE_RENDER_DELAY_S", "3.0")),
        fixture_fail_turns=get("FIXTURE_FAIL_TURNS", ""),
        it_ssh_host=get("IT_SSH_HOST", ""),
        it_ssh_port=int(get("IT_SSH_PORT", "22")),
        it_ssh_key=get("IT_SSH_KEY", str(PRIVATE / "it-pod" / "id_it_pod")),
        it_known_hosts=get("IT_KNOWN_HOSTS", str(PRIVATE / "it-pod" / "known_hosts")),
        it_remote_root=get("IT_REMOTE_ROOT", "/root/uav-it"),
        deploy_mode=get("DEPLOY_MODE", "local").lower(),
        public_origins=get("PUBLIC_ORIGINS", ""),
        access_code_hashes=get("ACCESS_CODE_HASHES", ""),
        session_secret=v.get("SESSION_SECRET", ""),
        static_dir=get("STATIC_DIR", ""),
        media_dir=get("MEDIA_DIR", ""),
        max_call_s=int(get("MAX_CALL_S", "900")),
        max_calls=max(1, int(get("MAX_CALLS", "1"))),
        video_max_waiting=max(0, int(get("VIDEO_MAX_WAITING", "1"))),
        trust_proxy=get("TRUST_PROXY", "0") in ("1", "true", "yes"),
        sales_pilot_prewarm=get("SALES_PILOT_PREWARM", "1").strip().lower() in ("1", "true", "yes", "on"),
        sales_variation=get("SALES_VARIATION", "0").strip().lower() in ("1", "true", "yes", "on"),
        sales_coaching_brief=get("SALES_COACHING_BRIEF", "1").strip().lower() in ("1", "true", "yes", "on"),
        sales_router_provider=get("SALES_ROUTER_PROVIDER", "groq").strip().lower(),
        sales_router_model=get("SALES_ROUTER_MODEL", "nancy-router-qwen35-0.8b"),
        sales_router_url=get("SALES_ROUTER_URL", "http://127.0.0.1:11500"),
        sales_router=get("SALES_ROUTER", "1").strip().lower() in ("1", "true", "yes", "on"),
        knowledge="" if get("KNOWLEDGE", "").strip().lower() in ("", "0", "off", "none") else get("KNOWLEDGE", "").strip().lower(),
        brain_topics=get("BRAIN_TOPICS", "1").strip().lower() not in ("0", "off", "false", "no"),
        knowledge_dir=get("KNOWLEDGE_DIR", str(PRIVATE / "live-avatars")),
        voices={k[6:].lower(): x for k, x in v.items() if k.startswith("VOICE_") and k not in ("VOICE_READY_DIR", "VOICE_KEPT_DIR") and x.strip()},
        voice_ready_dir=get("VOICE_READY_DIR", str(PRIVATE / "live-avatars/voices-ready")),
        voice_kept_dir=get("VOICE_KEPT_DIR", ""),
        sees=get("SEES", "0").strip().lower() in ("1", "true", "yes", "on"),
        reactions=get("UAV_REACTIONS", "0").strip().lower() in ("1", "true", "yes", "on") or "listen" in interaction,  # the part brings them along
        interaction=interaction,
        interaction_log=get("UAV_INTERACTION_LOG", "0").strip().lower() in ("1", "true", "yes", "on"),
        public_calls=get("PUBLIC_CALLS", "0").strip().lower() in ("1", "true", "yes", "on"),
        public_call_s=max(30, int(get("PUBLIC_CALL_S", "120"))),
        public_calls_a_day=max(1, int(get("PUBLIC_CALLS_A_DAY", "3"))),
        public_gap_s=max(0, int(get("PUBLIC_CALL_GAP_S", "60"))),
        live_gpu_usual_start_s=max(0, int(get("LIVE_GPU_USUAL_START_S", "0"))),
        visitors_file=get("VISITORS_FILE", ""),
        costs_file=get("COSTS_FILE", ""),
        sales_nancy=get("SALES_NANCY", "0").strip().lower() in ("1", "true", "yes", "on"),
    )
