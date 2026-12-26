"""The loop of VoxCPM2 as one recorded piece of work. A step gives 0.16 seconds of sound and is about 7,000 small calculations on the graphics card, always the same
ones. Python starts them one by one and is slower than the card; recorded once (a CUDA graph) they are started all together. A part of voice_program.py.

What is calculated, and in which order, is that of the package (voxcpm 2.0.3, voxcpm2.py, `_inference`, Apache 2.0). Its other parts are used as they are.
"""
from __future__ import annotations

import time

import torch


class Loop:
    """Takes the place of `_inference`. It belongs to one loaded model; an add-on is exchanged in place, so the record stays right."""

    def __init__(self, voice) -> None:
        self.voice, self.recorded, self.until = voice, {}, float("inf")
        make = lambda *shape, dtype=torch.bfloat16: torch.zeros(1, *shape, dtype=dtype, device="cuda")  # noqa: E731
        many, wide = voice.patch_size, voice.config.lm_config.hidden_size
        # What goes from one step to the next: always in the same place on the card.
        self.lm, self.fine, self.before, self.noise, self.at = make(wide), make(wide), make(many, voice.feat_dim), make(voice.feat_dim, many), torch.zeros(1, dtype=torch.long, device="cuda")

    def _step(self, times: torch.Tensor, guide: float) -> tuple[torch.Tensor, torch.Tensor]:
        v = self.voice
        hidden = torch.cat((v.lm_to_dit_proj(self.lm), v.res_to_dit_proj(self.fine)), -1)
        made = v.feat_decoder.solve_euler(self.noise, times, hidden, self.before.transpose(1, 2).contiguous(), guide, True).transpose(1, 2)
        ends = v.stop_head(v.stop_actn(v.stop_proj(self.lm))).argmax(-1)
        heard = v.enc_to_lm_proj(v.feat_encoder(made.unsqueeze(1)))[:, 0]
        lm = v.fsq_layer(v.base_lm.forward_step(heard, self.at))
        fine = v.residual_lm.forward_step(v.fusion_concat_proj(torch.cat((lm, heard), -1)), self.at)
        self.lm.copy_(lm), self.fine.copy_(fine), self.before.copy_(made), self.at.add_(1)
        return made, ends

    def _record(self, steps: int, guide: float) -> tuple:
        times = torch.linspace(1, 0, steps + 1, device="cuda", dtype=torch.bfloat16)
        times = times + (torch.cos(torch.pi / 2 * times) - 1 + times)
        self._step(times, guide)  # once as usual: everything that is made at the first time is made now
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph):
            out = self._step(times, guide)
        return graph, out, times

    @torch.inference_mode()
    def __call__(self, text, text_mask, feat, feat_mask, min_len=2, max_len=2000, inference_timesteps=10, cfg_value=2.0, streaming=False, streaming_prefix_len=4):
        v, way = self.voice, (inference_timesteps, cfg_value)
        if way not in self.recorded:
            self.recorded[way] = self._record(*way)
        graph, (made, ends), _ = self.recorded[way]

        # the description, the voice to follow and the text, all at once
        heard = v.enc_to_lm_proj(v.feat_encoder(feat))
        scale = v.config.lm_config.scale_emb if v.config.lm_config.use_mup else 1.0
        both = text_mask.unsqueeze(-1) * v.base_lm.embed_tokens(text) * scale + feat_mask.unsqueeze(-1) * heard
        out, kept = v.base_lm(inputs_embeds=both, is_causal=True)
        v.base_lm.kv_cache.fill_caches(kept)
        out = v.fsq_layer(out) * feat_mask.unsqueeze(-1) + out * text_mask.unsqueeze(-1)
        fine, kept = v.residual_lm(inputs_embeds=v.fusion_concat_proj(torch.cat((out, feat_mask.unsqueeze(-1) * heard), -1)), is_causal=True)
        v.residual_lm.kv_cache.fill_caches(kept)
        self.lm.copy_(out[:, -1]), self.fine.copy_(fine[:, -1]), self.before.copy_(feat[:, -1]), self.at.fill_(text.shape[1])

        pieces = []
        for n in range(min(max_len, v.base_lm.kv_cache.max_length - text.shape[1])):
            self.noise.copy_(torch.randn_like(self.noise))
            graph.replay()
            pieces.append(made.clone())
            if ends.item() == 1 and n > min_len:
                break
            if time.monotonic() > self.until:
                raise TimeoutError("The time for this sentence is over")
        whole = torch.cat(pieces, 1)  # [1, steps * 4, 64]
        yield whole.transpose(1, 2), whole.reshape(-1, v.patch_size, v.feat_dim).cpu(), 0
