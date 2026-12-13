"""Stand-in for diffusers with the real 0.27 call signatures: a wrong or missing argument raises like the real library."""
from PIL import Image


class _Sched:
    ALLOWED = {"algorithm_type", "use_karras_sigmas"}

    def __init__(self, config, **opts):
        self.config, self.opts = config, opts

    @classmethod
    def from_config(cls, config, **opts):
        bad = set(opts) - cls.ALLOWED
        if bad:
            raise TypeError(f"{cls.__name__}: unexpected {bad}")
        return cls(config, **opts)


for _n in ("EulerAncestralDiscreteScheduler", "EulerDiscreteScheduler", "LMSDiscreteScheduler", "HeunDiscreteScheduler",
           "KDPM2DiscreteScheduler", "KDPM2AncestralDiscreteScheduler", "DPMSolverSinglestepScheduler",
           "DPMSolverMultistepScheduler", "DDIMScheduler", "PNDMScheduler", "UniPCMultistepScheduler"):
    globals()[_n] = type(_n, (_Sched,), {})


class _Out:
    def __init__(self, images):
        self.images = images


class _Pipe:
    LOADS = []

    def __init__(self, **components):
        self.components = components or {"unet": "u", "vae": "v"}
        self.scheduler = _Sched({"num_train_timesteps": 1000})
        self.tokenizer, self.text_encoder = "tok", "enc"
        self.calls, self.log = [], []
        self.loras = []

    @classmethod
    def from_single_file(cls, path, torch_dtype=None, safety_checker="x", requires_safety_checker=True, config=None,
                         local_files_only=False):
        pipe = cls()
        pipe.dtype, pipe.config_repo, pipe.local_only, pipe.path = torch_dtype, config, local_files_only, path
        _Pipe.LOADS.append(pipe)
        return pipe

    def to(self, device):
        self.log.append(("to", str(getattr(device, "type", device))))
        return self

    def enable_model_cpu_offload(self):
        self.log.append(("model_offload",))

    def enable_sequential_cpu_offload(self):
        self.log.append(("sequential_offload",))

    def enable_attention_slicing(self):
        self.log.append(("attention_slicing",))

    def enable_vae_slicing(self):
        self.log.append(("vae_slicing",))

    def set_progress_bar_config(self, **k):
        pass

    def unload_lora_weights(self):
        self.loras = []

    def load_lora_weights(self, folder, weight_name=None, adapter_name=None):
        self.loras.append((folder, weight_name, adapter_name))

    def set_adapters(self, names, adapter_weights=None):
        self.adapters = (list(names), list(adapter_weights or []))

    def _run(self, steps, w, h, n, generator, callback, kind, **info):
        assert hasattr(generator, "manual_seed"), "generator must be a torch.Generator"
        assert w % 8 == 0 and h % 8 == 0, "`height` and `width` have to be divisible by 8"
        self.calls.append(dict(kind=kind, steps=steps, size=(w, h), n=n, seed=generator.seed, **info))
        for i in range(steps):
            out = callback(self, i, 0, {"latents": 0}) if callback else None
            assert out is None or isinstance(out, dict), "the callback must return a dict"
        return _Out([Image.new("RGB", (w, h), (generator.seed % 255, 60, 90)) for _ in range(n)])


class StableDiffusionPipeline(_Pipe):
    def __call__(self, prompt=None, height=None, width=None, num_inference_steps=50, timesteps=None, guidance_scale=7.5,
                 negative_prompt=None, num_images_per_prompt=1, eta=0.0, generator=None, latents=None, prompt_embeds=None,
                 negative_prompt_embeds=None, ip_adapter_image=None, output_type="pil", return_dict=True,
                 cross_attention_kwargs=None, guidance_rescale=0.0, clip_skip=None, callback_on_step_end=None,
                 callback_on_step_end_tensor_inputs=("latents",)):
        assert prompt is not None or prompt_embeds is not None
        return self._run(num_inference_steps, width or 512, height or 512, num_images_per_prompt, generator,
                         callback_on_step_end, "txt2img", prompt=prompt, negative=negative_prompt, cfg=guidance_scale,
                         clip_skip=clip_skip, embeds=prompt_embeds)


class StableDiffusionImg2ImgPipeline(_Pipe):
    def __call__(self, prompt=None, image=None, strength=0.8, num_inference_steps=50, timesteps=None, guidance_scale=7.5,
                 negative_prompt=None, num_images_per_prompt=1, eta=0.0, generator=None, prompt_embeds=None,
                 negative_prompt_embeds=None, ip_adapter_image=None, output_type="pil", return_dict=True,
                 cross_attention_kwargs=None, clip_skip=None, callback_on_step_end=None,
                 callback_on_step_end_tensor_inputs=("latents",)):
        assert image is not None and 0 < strength <= 1
        steps = max(1, int(num_inference_steps * strength))
        return self._run(steps, image.width, image.height, num_images_per_prompt, generator, callback_on_step_end,
                         "img2img", prompt=prompt, negative=negative_prompt, cfg=guidance_scale, strength=strength,
                         clip_skip=clip_skip, embeds=prompt_embeds)


class StableDiffusionXLPipeline(StableDiffusionPipeline):
    pass


class StableDiffusionXLImg2ImgPipeline(StableDiffusionImg2ImgPipeline):
    pass
