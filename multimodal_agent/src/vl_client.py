from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import GenerationConfig


class VLClient:
    def __init__(self, model_path: str | Path, generation: GenerationConfig | None = None):
        self.model_path = Path(model_path)
        self.generation = generation or GenerationConfig()
        self.model = None
        self.processor = None

    def load(self) -> None:
        if self.model is not None:
            return
        try:
            import torch
            from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration
        except ImportError as exc:
            raise RuntimeError(
                "VL model dependencies are missing. Install torch, transformers, accelerate, "
                "bitsandbytes and qwen-vl-utils before loading Qwen2.5-VL."
            ) from exc

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Qwen2.5-VL model directory not found: {self.model_path}. "
                "Download Qwen/Qwen2.5-VL-7B-Instruct into models/Qwen2.5-VL-7B-Instruct."
            )

        quant_config = None
        if self.generation.load_in_4bit:
            quant_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.float16,
            )

        self.model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            str(self.model_path),
            quantization_config=quant_config,
            device_map="auto",
            torch_dtype=torch.float16,
        )
        self.processor = AutoProcessor.from_pretrained(
            str(self.model_path),
            min_pixels=self.generation.min_pixels,
            max_pixels=self.generation.max_pixels,
        )

    def generate(
        self,
        prompt: str,
        image_paths: list[str | Path] | None = None,
        max_new_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        self.load()
        try:
            import torch
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("Pillow and torch are required for VL generation.") from exc

        images = [Image.open(path).convert("RGB") for path in image_paths or []]
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for image in images:
            content.insert(0, {"type": "image", "image": image})

        messages = [{"role": "user", "content": content}]
        text = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.processor(text=[text], images=images or None, padding=True, return_tensors="pt").to(self.model.device)

        max_new_tokens = max_new_tokens or self.generation.max_new_tokens
        temperature = self.generation.temperature if temperature is None else temperature
        with torch.inference_mode():
            output_ids = self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                temperature=temperature,
                do_sample=temperature > 0,
                use_cache=True,
                pad_token_id=self.processor.tokenizer.pad_token_id,
            )

        trimmed = [out_ids[len(in_ids):] for in_ids, out_ids in zip(inputs.input_ids, output_ids)]
        return self.processor.batch_decode(
            trimmed,
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        )[0].strip()

