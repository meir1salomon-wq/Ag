"""קול עברי קטן על המעבד. קובצי Piper ו־ReNikud מקומיים בלבד."""

import json
from pathlib import Path

import numpy as np


class Noa:
    name = "piper-he-noa-medium"

    def __init__(self, folder: Path):
        import onnxruntime as ort
        from renikud_onnx import G2P

        model = folder / "he_IL-noa-medium.onnx"
        config = json.loads(model.with_suffix(".onnx.json").read_text(encoding="utf-8"))
        self.rate = config["audio"]["sample_rate"]
        self.ids = config["phoneme_id_map"]
        self.defaults = config["inference"]
        self.speaker = config["speaker_id_map"]["noa"]
        self.g2p = G2P(str(folder / "model.onnx"))
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.model = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])

    def voices(self) -> list[str]:
        return ["noa"]

    def synthesize(self, text: str, voice: str, listener: str | None, speed: float) -> np.ndarray:
        # Piper expects the start symbol and each phoneme followed by padding.
        ids = self.ids
        sequence = [i for p in "^" + self.g2p.phonemize(text) if p in ids for i in (*ids[p], *ids["_"])]
        sequence.extend(ids["$"])
        cfg = self.defaults
        scales = [cfg["noise_scale"], cfg["length_scale"] / speed, cfg["noise_w"]]
        audio = self.model.run(None, {
            "input": np.asarray([sequence], np.int64),
            "input_lengths": np.asarray([len(sequence)], np.int64),
            "scales": np.asarray(scales, np.float32),
            "sid": np.asarray([self.speaker], np.int64),
        })[0].ravel()
        return audio * (0.90 / max(0.01, float(np.max(np.abs(audio)))))
