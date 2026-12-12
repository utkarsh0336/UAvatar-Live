"""Exact PyTorch-SDPA replacements for flash-attn entry points (no flash-attn wheel exists for sm_120 / RTX PRO 6000).

Adapted from Nancy p10_run/pod/run_animate.py (tested there on Wan2.2 with RTX PRO 6000). Generalised so it can patch any
Wan-derived codebase (InfiniteTalk `wan.*`, LiveAvatar `liveavatar.*`) without editing the upstream repo:

  * `sdpa_flash_attention` — drop-in for Wan's `flash_attention(q, k, v, q_lens, k_lens, ...)`, q/k/v [B, L, N, C].
    Keeps the key-padding mask (the official no-flash fallback drops it).
  * `sdpa_flash_attn_func` — drop-in for `flash_attn.flash_attn_func(q, k, v, dropout_p, softmax_scale, causal)`,
    q/k/v [B, S, H, D] -> [B, S, H, D].
  * `install(prefixes)` — post-import hook: whenever a module under one of `prefixes` is imported and flash-attn is NOT
    importable, module attributes `flash_attention` (if it is Wan's flash path) and `flash_attn_func` (if None/missing
    while referenced) are replaced. Every patch is recorded in `PATCHED` for the run manifest.
If real flash-attn is importable, nothing is patched.
"""
from __future__ import annotations

import importlib.abc
import importlib.util
import sys

PATCHED: list[str] = []
SKIP_FULL_MASK = False


def flash_available() -> bool:
    return importlib.util.find_spec("flash_attn") is not None or importlib.util.find_spec("flash_attn_interface") is not None


def sdpa_flash_attention(q, k, v, q_lens=None, k_lens=None, dropout_p=0., softmax_scale=None, q_scale=None,
                         causal=False, window_size=(-1, -1), deterministic=False, dtype=None, version=None):
    """q/k/v: [B, L, N, C]. Returns [B, Lq, N, C] in q's dtype."""
    import torch
    import torch.nn.functional as F
    half = (torch.float16, torch.bfloat16)
    dt = dtype if dtype in half else torch.bfloat16
    out_dtype = q.dtype
    if tuple(window_size) != (-1, -1):
        raise NotImplementedError("sliding-window attention not supported by the SDPA shim")
    if q_scale is not None:
        q = q * q_scale
    b, lq, lk = q.size(0), q.size(1), k.size(1)
    qq, kk, vv = (x.to(dt).transpose(1, 2) for x in (q, k, v))  # [B, N, L, C]
    if k.size(2) != q.size(2):  # grouped heads
        rep = q.size(2) // k.size(2)
        kk, vv = kk.repeat_interleave(rep, 1), vv.repeat_interleave(rep, 1)
    mask = None
    if k_lens is not None and not (SKIP_FULL_MASK and bool((k_lens == lk).all())):
        kl = k_lens.to(q.device).view(b, 1, 1, 1)
        mask = torch.arange(lk, device=q.device).view(1, 1, 1, lk) < kl  # True = attend
    qmask = None
    if q_lens is not None:  # flash varlen leaves padded query rows undefined; zero them
        qmask = torch.arange(lq, device=q.device).view(1, lq) < q_lens.to(q.device).view(b, 1)
    o = F.scaled_dot_product_attention(qq, kk, vv, attn_mask=mask, dropout_p=dropout_p, is_causal=causal,
                                       scale=softmax_scale)
    o = o.transpose(1, 2).contiguous()
    if qmask is not None:
        o = o * qmask[..., None, None].to(o.dtype)
    return o.to(out_dtype)


def sdpa_flash_attn_func(q, k, v, dropout_p=0.0, softmax_scale=None, causal=False, *args, **kwargs):
    """flash_attn_func layout: [B, S, H, D] -> [B, S, H, D]."""
    import torch.nn.functional as F
    if kwargs.get("window_size", (-1, -1)) not in ((-1, -1), [-1, -1]):
        raise NotImplementedError("sliding-window attention not supported by the SDPA shim")
    qq, kk, vv = (x.transpose(1, 2) for x in (q, k, v))
    if kk.size(1) != qq.size(1):
        rep = qq.size(1) // kk.size(1)
        kk, vv = kk.repeat_interleave(rep, 1), vv.repeat_interleave(rep, 1)
    o = F.scaled_dot_product_attention(qq, kk, vv, dropout_p=dropout_p, is_causal=causal, scale=softmax_scale)
    return o.transpose(1, 2).contiguous()


def patch_module(name: str, mod) -> None:
    fa = getattr(mod, "flash_attention", None)
    if callable(fa) and fa is not sdpa_flash_attention and getattr(fa, "__name__", "") == "flash_attention":
        mod.flash_attention = sdpa_flash_attention
        PATCHED.append(f"{name}.flash_attention")
    if "flash_attn_func" in vars(mod) and vars(mod)["flash_attn_func"] is None:
        mod.flash_attn_func = sdpa_flash_attn_func
        PATCHED.append(f"{name}.flash_attn_func")
    # modules that did `from .attention import flash_attention` before we saw `attention` are handled because
    # we patch every module under the prefixes as it finishes importing (and re-scan already-loaded ones).


class _PostImportFinder(importlib.abc.MetaPathFinder):
    def __init__(self, prefixes):
        self.prefixes = tuple(prefixes)

    def find_spec(self, fullname, path, target=None):
        if not fullname.startswith(self.prefixes):
            return None
        for finder in sys.meta_path:
            if finder is self:
                continue
            spec = getattr(finder, "find_spec", lambda *a: None)(fullname, path, target)
            if spec is not None and spec.loader is not None:
                orig_exec = spec.loader.exec_module

                def exec_module(module, _orig=orig_exec, _name=fullname):
                    _orig(module)
                    if not flash_available():
                        patch_module(_name, module)
                        for n, m in list(sys.modules.items()):  # re-bind stale references in earlier modules
                            if n.startswith(self.prefixes) and m is not None:
                                patch_module(n, m)
                spec.loader.exec_module = exec_module
                return spec
        return None


def patch_xformers_cutlass() -> bool:
    """Blackwell (sm_120): xformers 0.0.32 dispatches to its flash-hopper kernel, which fails ("invalid argument").
    Default memory_efficient_attention to the Cutlass op (verified on RTX PRO 6000: identical to SDPA incl.
    BlockDiagonalMask). Explicit op= arguments are respected. No-op without xformers or on other GPUs."""
    try:
        import torch
        import xformers.ops as xo
    except Exception:
        return False
    if not torch.cuda.is_available() or torch.cuda.get_device_capability(0)[0] < 12 or getattr(xo, "_avtar_cutlass", 0):
        return False
    orig = xo.memory_efficient_attention

    def mea(*a, **kw):
        if kw.get("op") is None and len(a) < 6:
            kw["op"] = xo.MemoryEfficientAttentionCutlassOp
        return orig(*a, **kw)
    xo.memory_efficient_attention, xo._avtar_cutlass = mea, 1
    PATCHED.append("xformers.ops.memory_efficient_attention->cutlass")
    return True


def patch_xfuser_torch_attn() -> bool:
    """InfiniteTalk multi-GPU (USP/Ulysses) builds xFuserLongContextAttention(), whose default kernel is flash-attn.
    Without flash-attn (our torch 2.8 / sm_120 stack) default it to yunchang's torch SDPA kernel instead; an explicit
    attn_type is respected. No-op if xfuser/yunchang are not installed."""
    try:
        from xfuser.core.long_ctx_attention import xFuserLongContextAttention as X
    except Exception:
        return False
    AttnType = None
    for mod in ("yunchang.kernels", "yunchang.globals", "yunchang"):
        try:
            AttnType = getattr(__import__(mod, fromlist=["AttnType"]), "AttnType")
            break
        except Exception:
            continue
    if AttnType is None or not hasattr(AttnType, "TORCH") or getattr(X, "_avtar_torch", 0):
        return False
    orig = X.__init__

    def init(self, *a, **kw):
        kw.setdefault("attn_type", AttnType.TORCH)
        orig(self, *a, **kw)
    X.__init__, X._avtar_torch = init, 1
    PATCHED.append("xfuser.xFuserLongContextAttention->attn_type TORCH")
    return True


def install(prefixes=("wan.", "liveavatar.", "src.")) -> bool:
    """Returns True if the shim is active (flash-attn unavailable)."""
    if flash_available():
        return False
    if not any(isinstance(f, _PostImportFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _PostImportFinder(prefixes))
    return True
