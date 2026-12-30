"""How long until the first sound of VoxCPM2, when it is given out piece by piece (0.16 s each) and not only at the end. Runs in envs/voxcpm, started by voxcpm_voices.py.

in: {"name": {"say", "about", "like"}, ...}   out: {"each": {"name": {"first", "heard", "share", "gap"}}, "memory_gb", "gpu"}

first: from the text to the first piece in the main memory. heard: to the first piece in which the voice is to be heard (what a caller would notice, without the way over the net).
share: seconds of work for a second of sound. gap: the longest wait for a piece beyond what had been given out before (0: it never runs dry). The reference voice is worked out before.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "TQDM_DISABLE": "1"}
sys.path[0] = str(Path(__file__).resolve().parents[2] / "trainer/steps")

import torch  # noqa: E402
from voice_loop import Loop  # noqa: E402
from voice_program import GUIDE, STEPS, load  # noqa: E402


class Pieces(Loop):
    """Loop.__call__ of the trainer, but every step is given out at once."""

    @torch.inference_mode()
    def __call__(self, text, text_mask, feat, feat_mask, min_len=2, max_len=2000, inference_timesteps=10, cfg_value=2.0, streaming=True, streaming_prefix_len=4):
        v, way = self.voice, (inference_timesteps, cfg_value)
        if way not in self.recorded:
            self.recorded[way] = self._record(*way)
        graph, (made, ends), _ = self.recorded[way]
        heard = v.enc_to_lm_proj(v.feat_encoder(feat))
        scale = v.config.lm_config.scale_emb if v.config.lm_config.use_mup else 1.0
        out, kept = v.base_lm(inputs_embeds=text_mask.unsqueeze(-1) * v.base_lm.embed_tokens(text) * scale + feat_mask.unsqueeze(-1) * heard, is_causal=True)
        v.base_lm.kv_cache.fill_caches(kept)
        out = v.fsq_layer(out) * feat_mask.unsqueeze(-1) + out * text_mask.unsqueeze(-1)
        fine, kept = v.residual_lm(inputs_embeds=v.fusion_concat_proj(torch.cat((out, feat_mask.unsqueeze(-1) * heard), -1)), is_causal=True)
        v.residual_lm.kv_cache.fill_caches(kept)
        self.lm.copy_(out[:, -1]), self.fine.copy_(fine[:, -1]), self.before.copy_(feat[:, -1]), self.at.fill_(text.shape[1])
        for n in range(max_len):
            self.noise.copy_(torch.randn_like(self.noise))
            graph.replay()
            piece = made.clone()
            yield piece.transpose(1, 2), [piece], 0
            if ends.item() == 1 and n > min_len:
                break


def main(folder: Path) -> dict:
    voice = load(folder)
    voice._inference = Pieces(voice)
    asked, likes, each = json.load(sys.stdin), {}, {}
    for m in asked.values():
        if m["like"] not in likes:
            likes[m["like"]] = voice.build_prompt_cache(reference_wav_path=m["like"])
    torch.cuda.reset_peak_memory_stats()

    def once(m: dict) -> dict:
        torch.manual_seed(1)
        torch.cuda.synchronize()
        began, at, long, loud = time.perf_counter(), [], [], []
        for sound, _, _ in voice.generate_with_prompt_cache_streaming(f"({m['about']}){m['say']}", likes[m["like"]], max_len=12 + 4 * len(m["say"].split()), inference_timesteps=STEPS, cfg_value=GUIDE):
            at.append(time.perf_counter() - began)
            long.append(sound.shape[-1] / voice.sample_rate)
            loud.append(float(sound.abs().max()))
        gone, gap = at[0], 0.0
        for n in range(1, len(at)):
            gone += long[n - 1]  # when the piece before has been played
            gap = max(gap, at[n] - gone)
            gone = max(gone, at[n])
        heard = next((t for t, x in zip(at, loud) if x > 0.05), at[-1])
        return {"first": round(at[0], 3), "heard": round(heard, 3), "share": round(at[-1] / sum(long), 3), "gap": round(gap, 3), "pieces": len(at)}

    once(next(iter(asked.values())))  # the first one records the loop
    for name, m in asked.items():
        rows = sorted((once(m) for _ in range(3)), key=lambda r: r["heard"])
        each[name] = rows[1]
    return {"each": each, "memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2), "gpu": torch.cuda.get_device_name(0)}


if __name__ == "__main__":
    out = sys.stdout
    sys.stdout = sys.stderr
    print(json.dumps(main(Path(sys.argv[1]))), file=out)
