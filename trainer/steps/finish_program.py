"""The three small networks that finish a clip, in the Python that has torch (envs/finish), never in the service: BiRefNet, RIFE 4.25 and SAM 2.1 small.

One JSON line in, one out. Pictures travel as NumPy files, 0 to 255:

    {"do": "masks", "pictures": "a.npy", "to": "b.npy"}      how much every pixel belongs to the person: n x h x w
    {"do": "between", "pictures": "a.npy", "layers": "c.npy", "times": [0, 0.64, 1.28], "to": "b.npy"}
                                                             the pictures at these times (1.5 lies between the second and the third). RIFE sees `pictures`, and
                                                             moves `layers` (n x h x w x any number of colours) in the same way
    {"do": "follow", "pictures": "a.npy", "points": {"0": [[x, y], [x, y]]}, "to": "b.npy"}     the thing at these points in every picture: n x h x w, yes or no

Each answer: {"seconds": 4.0, "memory_gb": 2.1}. A network is on the card only while it works. It works without the internet.
"""
from __future__ import annotations

import importlib
import importlib.machinery
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "USE_HUB_KERNELS": "NO"}

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402
from safetensors.torch import load_file  # noqa: E402
from torch import nn  # noqa: E402

CARD = "cuda" if torch.cuda.is_available() else "cpu"  # without a card everything works too, only slowly


# --- RIFE 4.25: the network that finds how everything moves. After IFNet_HDv3.py of https://github.com/hzwer/Practical-RIFE (MIT, © 2021 hzwer), made shorter ---
def _conv(into: int, out: int) -> nn.Sequential:
    return nn.Sequential(nn.Conv2d(into, out, 3, 2, 1), nn.LeakyReLU(0.2, True))


class _Residual(nn.Module):
    def __init__(self, c: int) -> None:
        super().__init__()
        self.conv, self.beta, self.relu = nn.Conv2d(c, c, 3, 1, 1), nn.Parameter(torch.ones(1, c, 1, 1)), nn.LeakyReLU(0.2, True)

    def forward(self, x):
        return self.relu(self.conv(x) * self.beta + x)


class _Block(nn.Module):
    def __init__(self, into: int, c: int) -> None:
        super().__init__()
        self.conv0 = nn.Sequential(_conv(into, c // 2), _conv(c // 2, c))
        self.convblock = nn.Sequential(*[_Residual(c) for _ in range(8)])
        self.lastconv = nn.Sequential(nn.ConvTranspose2d(c, 4 * 13, 4, 2, 1), nn.PixelShuffle(2))

    def forward(self, x, flow, scale: int):
        def sized(p, by):
            return F.interpolate(p, scale_factor=by, mode="bilinear", align_corners=False)
        x = sized(x, 1 / scale)
        if flow is not None:
            x = torch.cat((x, sized(flow, 1 / scale) / scale), 1)
        out = sized(self.lastconv(self.convblock(self.conv0(x))), scale)
        return out[:, :4] * scale, out[:, 4:5], out[:, 5:]


class _Head(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.cnn0, self.cnn1, self.cnn2 = nn.Conv2d(3, 16, 3, 2, 1), nn.Conv2d(16, 16, 3, 1, 1), nn.Conv2d(16, 16, 3, 1, 1)
        self.cnn3, self.relu = nn.ConvTranspose2d(16, 4, 4, 2, 1), nn.LeakyReLU(0.2, True)

    def forward(self, x):
        for layer in (self.cnn0, self.cnn1, self.cnn2):
            x = self.relu(layer(x))
        return self.cnn3(x)


class Between(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.encode = _Head()
        for i, (into, c) in enumerate(((15, 192), (28, 128), (28, 96), (28, 64), (28, 32))):
            setattr(self, f"block{i}", _Block(into, c))

    def forward(self, a, b, t: float):
        """For the picture at `t` (0 to 1) between two: from where in `a` and in `b` each pixel comes, and how much of `a` it gets."""
        fa, fb, when = self.encode(a), self.encode(b), torch.full_like(a[:, :1], t)
        flow, mask, feat = self.block0(torch.cat((a, b, fa, fb, when), 1), None, 16)
        for i, scale in ((1, 8), (2, 4), (3, 2), (4, 1)):
            parts = moved(a, flow[:, :2]), moved(b, flow[:, 2:]), moved(fa, flow[:, :2]), moved(fb, flow[:, 2:]), when, mask, feat
            more, mask, feat = getattr(self, f"block{i}")(torch.cat(parts, 1), flow, scale)
            flow = flow + more
        return flow[:, :2], flow[:, 2:], torch.sigmoid(mask)


def evenly(net: Between, a, b, t: float):
    """The same, but right in time. Close to one of the two pictures RIFE simply gives that one, and he would go in jerks. So it is asked for the nearest moment that it
    knows, and from there everything goes on evenly, on its way from the one picture to the other."""
    known = min(max(t, 0.25), 0.75)
    from_a, from_b, share = net(a, b, known)
    way = from_b - from_a
    way, share = moved(torch.cat((way, share), 1), (known - t) * way).split((2, 1), 1)
    share = 1 - (1 - share) * t / known if t < known else share * (1 - t) / (1 - known)
    return -t * way, (1 - t) * way, share


def moved(picture, flow, how: str = "bilinear"):
    _, _, h, w = picture.shape
    y, x = torch.meshgrid(torch.arange(h, device=flow.device, dtype=torch.float32), torch.arange(w, device=flow.device, dtype=torch.float32), indexing="ij")
    grid = torch.stack(((x + flow[:, 0]) * 2 / (w - 1) - 1, (y + flow[:, 1]) * 2 / (h - 1) - 1), -1)
    return F.grid_sample(picture, grid.to(picture.dtype), mode=how, padding_mode="border", align_corners=True)


def rife_names(weights: dict) -> dict:
    """The copy of the weights has the names and the order of the numbers of another program: back to those of the makers."""
    out = {}
    for name, w in weights.items():
        name = name.replace("conv0.0.conv.", "conv0.0.0.").replace("conv0.1.conv.", "conv0.1.0.").replace("lastconv.", "lastconv.0.")
        order = (3, 0, 1, 2) if "lastconv" in name or "cnn3" in name else (0, 3, 1, 2)  # those that make a picture larger
        out[name] = w.permute(order).contiguous() if w.ndim == 4 else w
    return out


# --- the three works ---
class Program:
    def __init__(self, cutout: Path, between: Path, tip: Path) -> None:
        self.folders, self.nets = {"masks": cutout, "between": between, "follow": tip}, {}

    def net(self, name: str):
        """Loaded once. The others wait in the main memory."""
        if name not in self.nets:
            self.nets[name] = {"masks": self._cutout, "between": self._between, "follow": self._tip}[name](self.folders[name])
        for other, net in self.nets.items():
            net.to(CARD if other == name else "cpu")
        torch.cuda.empty_cache()
        return self.nets[name]

    def _cutout(self, folder: Path):
        """BiRefNet brings its own program text (MIT). The store has compared it with its checksum."""
        spec = importlib.machinery.ModuleSpec("cutout_model", None, is_package=True)
        spec.submodule_search_locations = [str(folder)]
        sys.modules["cutout_model"] = importlib.util.module_from_spec(spec)
        code, config = importlib.import_module("cutout_model.birefnet"), importlib.import_module("cutout_model.BiRefNet_config")
        net = code.BiRefNet(config=config.BiRefNetConfig(bb_pretrained=False))
        net.load_state_dict(load_file(folder / "model.safetensors"))
        return net.eval().half()

    def _between(self, folder: Path):
        net = Between()
        net.load_state_dict(rife_names(load_file(folder / "model.safetensors")))
        return net.eval()

    def _tip(self, folder: Path):
        from transformers import Sam2VideoModel
        return Sam2VideoModel.from_pretrained(folder, dtype=torch.float32).eval()

    def masks(self, m: dict) -> np.ndarray:
        net, pictures = self.net("masks"), np.load(m["pictures"], mmap_mode="r")
        middle, wide = (torch.tensor(v, device=CARD).view(1, 3, 1, 1) for v in ((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)))
        out = np.empty(pictures.shape[:3], np.uint8)
        for i, picture in enumerate(pictures):
            x = torch.from_numpy(np.array(picture)).to(CARD).permute(2, 0, 1)[None].float() / 255
            x = F.interpolate(x, (1024, 1024), mode="bicubic", align_corners=False)  # the size for which it was made
            mask = net(((x - middle) / wide).half())[-1].float().sigmoid()
            out[i] = (F.interpolate(mask, picture.shape[:2], mode="area")[0, 0] * 255).round().byte().cpu().numpy()
        return out

    def between(self, m: dict) -> np.ndarray:
        net, pictures, layers = self.net("between"), np.load(m["pictures"], mmap_mode="r"), np.load(m["layers"], mmap_mode="r")
        n, h, w = pictures.shape[:3]
        room = (0, -w % 64, 0, -h % 64)

        def on_card(p):
            return F.pad(torch.from_numpy(np.array(p)).to(CARD).permute(2, 0, 1)[None].float() / 255, room, mode="replicate")
        out = np.empty((len(m["times"]), *layers.shape[1:]), np.uint8)
        for i, time_ in enumerate(m["times"]):
            at = min(int(time_ + 1e-6), n - 1)
            part = time_ - at
            if part < 1e-3 or at == n - 1:
                out[i] = layers[at]
                continue
            from_a, from_b, share = evenly(net, on_card(pictures[at]), on_card(pictures[at + 1]), part)
            before, after = moved(on_card(layers[at]), from_a, "bicubic"), moved(on_card(layers[at + 1]), from_b, "bicubic")
            # Where both do not show the same, an arm flies or uncovers something: only the nearer one there, or both are seen half transparent
            apart = F.avg_pool2d((before - after).abs().amax(1, keepdim=True), 9, 1, 4, count_include_pad=False)
            other = ((apart - 0.08) / 0.08).clamp(0, 1)
            share = share * (1 - other) + float(part < 0.5) * other
            new = before * share + after * (1 - share)
            out[i] = (new[0, :, :h, :w].clamp(0, 1) * 255).round().byte().permute(1, 2, 0).cpu().numpy()
        return out

    def follow(self, m: dict) -> np.ndarray:
        from transformers import Sam2VideoProcessor
        net, pictures = self.net("follow"), np.load(m["pictures"])
        processor = Sam2VideoProcessor.from_pretrained(self.folders["follow"])
        h, w = pictures.shape[1:3]
        with torch.autocast(CARD, torch.bfloat16, enabled=CARD == "cuda"):  # a processor is much faster with 32 bit
            session = processor.init_video_session(video=list(pictures), inference_device=CARD, video_storage_device="cpu", inference_state_device=CARD, dtype=torch.float32)
            for at, points in m["points"].items():
                known = [p[2] if len(p) > 2 else 1 for p in points]  # 1: this is it, 0: this is something else
                processor.add_inputs_to_inference_session(session, frame_idx=int(at), obj_ids=1, input_points=[[[p[:2] for p in points]]], input_labels=[[known]])
                net(inference_session=session, frame_idx=int(at))
            out = np.zeros((len(pictures), h, w), np.uint8)
            for back in (False, True):
                for seen in net.propagate_in_video_iterator(session, reverse=back):
                    mask = processor.post_process_masks([seen.pred_masks], original_sizes=[[h, w]], binarize=False)[0]
                    out[seen.frame_idx] = np.maximum(out[seen.frame_idx], (mask[0, 0].float().sigmoid() * 255).round().byte().cpu().numpy())
        return out

    def answer(self, m: dict) -> dict:
        began = time.monotonic()
        if CARD == "cuda":
            torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            np.save(m["to"], {"masks": self.masks, "between": self.between, "follow": self.follow}[m["do"]](m))
        used = torch.cuda.max_memory_reserved() / 2**30 if CARD == "cuda" else 0
        for net in self.nets.values():
            net.to("cpu")
        torch.cuda.empty_cache()
        return {"seconds": round(time.monotonic() - began, 1), "memory_gb": round(used, 2)}


def main(folders: list[Path], answer) -> None:
    program = Program(*folders)
    answer({"ready": True, "gpu": torch.cuda.get_device_name(0) if CARD == "cuda" else ""})
    for line in sys.stdin:
        try:
            out = program.answer(json.loads(line))
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            out = {"problem": "The graphics memory is not enough"}
        except Exception as e:  # one bad clip must not end the program
            out = {"problem": f"{type(e).__name__}: {e}".splitlines()[0]}
        answer(out)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    main([Path(folder) for folder in sys.argv[1:]], lambda m: (to_caller.write(json.dumps(m) + "\n"), to_caller.flush()))
