"""Makes pictures with FLUX.2 [klein] 4B, in the Python that has torch and diffusers (envs/pictures), never in the service. One JSON line in, one out:

    {"text": "...", "pictures": ["in/head_front.png"], "seed": 1, "width": 1024, "height": 1024, "to": "out/1.png"}   → {"seconds": 41.0, "memory_gb": 5.2}

For a card with 8 GB: both large parts are kept in 4 bit, and the part that reads the text goes to the main memory while the picture is made. The model stays
loaded until the input is closed. It works without the internet.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "USE_HUB_KERNELS": "NO"}  # transformers would load program code from the internet
STEPS = 4  # the model was made for four


def main(model: Path, answer) -> None:
    import torch
    from diffusers import BitsAndBytesConfig as ForPicture
    from diffusers import Flux2KleinPipeline, Flux2Transformer2DModel
    from PIL import Image, ImageOps
    from transformers import BitsAndBytesConfig as ForText
    from transformers import Qwen3ForCausalLM

    small = {"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_compute_dtype": torch.bfloat16}
    picture = Flux2Transformer2DModel.from_pretrained(model, subfolder="transformer", quantization_config=ForPicture(**small), dtype=torch.bfloat16)
    reader = Qwen3ForCausalLM.from_pretrained(model, subfolder="text_encoder", quantization_config=ForText(**small), dtype=torch.bfloat16, device_map={"": 0})
    pipe = Flux2KleinPipeline.from_pretrained(model, transformer=picture, text_encoder=reader, dtype=torch.bfloat16)
    pipe.vae.to("cuda")
    pipe.vae.enable_tiling()
    pipe.set_progress_bar_config(disable=True)
    texts: dict[str, torch.Tensor] = {}  # the four tries of one picture share their text

    def make(m: dict) -> dict:
        began = time.monotonic()
        torch.cuda.reset_peak_memory_stats()
        if m["text"] not in texts:
            texts.clear()
            pipe.transformer.to("cpu")
            pipe.text_encoder.to("cuda")
            with torch.no_grad():
                texts[m["text"]] = pipe.encode_prompt(prompt=m["text"], device="cuda")[0]
            pipe.text_encoder.to("cpu")
            torch.cuda.empty_cache()
        pipe.transformer.to("cuda")
        given = [ImageOps.exif_transpose(Image.open(name)).convert("RGB") for name in m["pictures"]]  # the pipeline makes more than a megapixel smaller
        made = pipe(image=given or None, prompt_embeds=texts[m["text"]], width=m["width"], height=m["height"], num_inference_steps=STEPS, guidance_scale=1.0,
                    generator=torch.Generator("cuda").manual_seed(m["seed"])).images[0]
        made.save(m["to"])
        return {"seconds": round(time.monotonic() - began, 1), "memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2)}

    answer({"ready": True, "gpu": torch.cuda.get_device_name(0)})
    for line in sys.stdin:
        try:
            out = make(json.loads(line))
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            out = {"problem": "The graphics memory is not enough"}
        except Exception as e:  # one bad picture must not end the program
            out = {"problem": f"{type(e).__name__}: {e}".splitlines()[0]}
        answer(out)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    main(Path(sys.argv[1]), lambda m: (to_caller.write(json.dumps(m) + "\n"), to_caller.flush()))
