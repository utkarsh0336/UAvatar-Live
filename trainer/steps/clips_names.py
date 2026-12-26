"""What the program for the clips has to know about its files, without the libraries that need a graphics card."""
from __future__ import annotations

import re

# As the makers of the add-on use it for a first and a last picture (LightX2V, configs/wan22/wan_distill_moe_flf2v_with_lora.json). For a first picture alone they shift by 5
SHIFT, STEPS = 16.0, (1000, 750, 500, 250)
ROUGH = 2  # so many steps belong to the rough part of the model, the others to the fine one


def noise(shift: float = SHIFT) -> list[float]:
    """How much of the clip is noise before each step, and nothing at the end."""
    return [shift * s / (1000 + (shift - 1) * s) for s in STEPS] + [0.0]


# The names of the original file → the names in diffusers
VIDEO = [(r"\bself_attn\.", "attn1."), (r"\bcross_attn\.", "attn2."), (r"\.(q|k|v)\.(?=weight|bias)", r".to_\1."), (r"\.o\.(?=weight|bias)", ".to_out.0."), (r"\bnorm3\.", "norm2."),
         (r"\bffn\.0\.", "ffn.net.0.proj."), (r"\bffn\.2\.", "ffn.net.2."), (r"\bhead\.head\.", "proj_out."), (r"\b(head\.)?modulation$", "scale_shift_table"),
         (r"^text_embedding\.0\.", "condition_embedder.text_embedder.linear_1."), (r"^text_embedding\.2\.", "condition_embedder.text_embedder.linear_2."),
         (r"^time_embedding\.0\.", "condition_embedder.time_embedder.linear_1."), (r"^time_embedding\.2\.", "condition_embedder.time_embedder.linear_2."),
         (r"^time_projection\.1\.", "condition_embedder.time_proj.")]
TEXT = [(r"^enc\.blk\.", "block."), (r"\.attn_(q|k|v|o)\.", r".layer.0.SelfAttention.\1."), (r"\.attn_rel_b\.", ".layer.0.SelfAttention.relative_attention_bias."),
        (r"\.attn_norm\.", ".layer.0.layer_norm."), (r"\.ffn_gate\.", ".layer.1.DenseReluDense.wi_0."), (r"\.ffn_up\.", ".layer.1.DenseReluDense.wi_1."),
        (r"\.ffn_down\.", ".layer.1.DenseReluDense.wo."), (r"\.ffn_norm\.", ".layer.1.layer_norm."), (r"^enc\.output_norm\.", "final_layer_norm.")]


def renamed(name: str, rules: list[tuple[str, str]]) -> str:
    for old, new in rules:
        name = re.sub(old, new, name)
    return name


def addon_names(name: str) -> tuple[str, str, str]:
    """Where the add-on has its change for one weight of the original: the two narrow tables, whose product is added, or the change itself."""
    base, _, last = name.rpartition(".")
    if last == "modulation":
        return "", "", f"{base}.diff_m"
    return (f"{base}.lora_up.weight", f"{base}.lora_down.weight", f"{base}.diff") if last == "weight" else ("", "", f"{base}.diff_b")
