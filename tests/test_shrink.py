"""Exercise the CT2 record format across batch boundaries without downloading a model."""

import struct

import numpy as np
import pytest

from sochen.shrink import shrink


def name(value):
    return struct.pack("<H", len(value) + 1) + value.encode() + b"\0"


def tensor(label, array, kind):
    return (name(label) + struct.pack("<B", array.ndim) + struct.pack("<" + "I"*array.ndim, *array.shape)
            + struct.pack("<BI", kind, array.nbytes) + array.tobytes())


@pytest.mark.parametrize("dtype,code", [(np.float16, 4), (np.float32, 0)])
def test_quantize_chunks_and_aliases(tmp_path, dtype, code):
    weights = np.random.default_rng(11).normal(size=(1049, 32)).astype(dtype)
    weights[[0, 511, 512, 1024]] = 0
    data = tmp_path / "model.bin"
    prefix = struct.pack("<I", 6) + name("WhisperSpec") + struct.pack("<I", 1)
    alias = name("share") + name("token/weight")
    bias = tensor("bias", weights[1], code)
    data.write_bytes(prefix + struct.pack("<I", 2) + tensor("token/weight", weights, code)
                     + bias + struct.pack("<I", 1) + alias)
    shrink(data, data)
    w = weights.astype(np.float32)
    top = np.abs(w).max(axis=1)
    scale = np.divide(127.0, top, out=np.ones_like(top), where=top > 0)
    packed = tensor("token/weight", np.rint(w * scale[:, None]).astype(np.int8), 1)
    expected = (prefix + struct.pack("<I", 3) + packed + tensor("token/weight_scale", scale, 0)
                + bias + struct.pack("<I", 2) + alias + name("share_scale") + name("token/weight_scale"))
    assert data.read_bytes() == expected
    shrink(data, data)
    assert data.read_bytes() == expected


def test_damaged_tensor_does_not_replace_original(tmp_path):
    original = struct.pack("<I", 6) + name("WhisperSpec") + struct.pack("<II", 1, 1)
    original += tensor("bad/weight", np.ones((5, 5), np.float32), 0)[:-24]
    data = tmp_path / "model.bin"
    data.write_bytes(original)
    with pytest.raises(ValueError):
        shrink(data, data)
    assert data.read_bytes() == original
