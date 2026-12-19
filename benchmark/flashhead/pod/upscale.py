"""Real-time 2x-class super-resolution for the live call (512 -> 1024 frames), the same model for idle and speech.
Model: Real-ESRGAN realesr-general-x4v3 (SRVGGNetCompact, BSD-3-Clause, xinntao/Real-ESRGAN v0.2.5.0,
sha256 8dc7edb9...). Architecture re-implemented here (no basicsr dependency). The x4 output is area-downscaled
to the target size, which keeps detail and removes most upscaler artefacts."""
from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


class SRVGGNetCompact(nn.Module):
    def __init__(self, num_feat=64, num_conv=32, upscale=4):
        super().__init__()
        self.upscale = upscale
        body = [nn.Conv2d(3, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
        for _ in range(num_conv):
            body += [nn.Conv2d(num_feat, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
        body += [nn.Conv2d(num_feat, 3 * upscale * upscale, 3, 1, 1)]
        self.body = nn.ModuleList(body)
        self.up = nn.PixelShuffle(upscale)

    def forward(self, x):
        out = x
        for m in self.body:
            out = m(out)
        return self.up(out) + F.interpolate(x, scale_factor=self.upscale, mode="nearest")


class Upscaler:
    def __init__(self, weights: str, out_size: int = 1024, device: str = "cuda", half: bool = True):
        self.size, self.dev = out_size, device
        net = SRVGGNetCompact()
        sd = torch.load(weights, map_location="cpu")
        net.load_state_dict(sd.get("params", sd), strict=True)
        self.dtype = torch.float16 if half and device == "cuda" else torch.float32
        self.net = net.eval().to(device, self.dtype)
        self.stream = torch.cuda.Stream() if device == "cuda" else None

    @torch.inference_mode()
    def __call__(self, frames: np.ndarray, batch: int = 8) -> np.ndarray:
        """frames uint8 BGR (N, H, W, 3) -> uint8 BGR (N, size, size, 3)."""
        out = []
        ctx = torch.cuda.stream(self.stream) if self.stream is not None else _Null()
        with ctx:
            for i in range(0, len(frames), batch):
                x = torch.from_numpy(np.ascontiguousarray(frames[i:i + batch][..., ::-1])).to(self.dev)
                x = x.permute(0, 3, 1, 2).to(self.dtype) / 255.0
                y = self.net(x).clamp_(0, 1)
                y = F.interpolate(y.float(), size=(self.size, self.size), mode="area")
                out.append((y * 255 + 0.5).byte().permute(0, 2, 3, 1).flip(-1).cpu().numpy())
            if self.stream is not None:
                self.stream.synchronize()
        return np.concatenate(out)


class _Null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False
