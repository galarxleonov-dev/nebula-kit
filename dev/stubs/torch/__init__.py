"""Stand-in for PyTorch, only for dev/test_engine_generate.py. Not a real library."""
float16, float32 = "float16", "float32"


class OutOfMemoryError(RuntimeError):
    pass


class _Cuda:
    available = True
    OutOfMemoryError = OutOfMemoryError

    @staticmethod
    def is_available():
        return _Cuda.available

    @staticmethod
    def get_device_name(i=0):
        return "Stub GPU"

    @staticmethod
    def empty_cache():
        pass


cuda = _Cuda


class device:
    def __init__(self, kind):
        self.type = kind


class Generator:
    def __init__(self, device="cpu"):
        if device not in ("cpu", "cuda"):
            raise RuntimeError(f"Device type {device} not supported for generators")
        self.device, self.seed = device, None

    def manual_seed(self, s):
        self.seed = s
        return self


def is_tensor(x):
    return False
