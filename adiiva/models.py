import hashlib
import time
from pathlib import Path

import httpx
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from . import usage

BERT = "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"
MODELS = {
    "mobilebert-uncased-mnli": (
        "8b0ea66ab7b190bba77418ba03b67d69cfc9a1ee",
        BERT,
        "1dc36bc1f41b1d1da9e8f28f69f8dc6fa316410b2cde057756ddfb7083a48021",
    ),
    "toxic-bert": (
        "65cbc2607cb7fad64f98d1e8a5a3d1f8577895fd",
        BERT,
        "620012c9bed13e3c58b9c959d160d955ff033a1a27528212b9da5b0aa4ac3f73",
    ),
    "all-MiniLM-L6-v2": (
        "751bff37182d3f1213fa05d7196b954e230abad9",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    ),
}


def load(root, name, download):
    rev, tok, weights = MODELS[name]
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    for remote, digest in [("tokenizer.json", tok), ("onnx/model_quantized.onnx", weights)]:
        path = folder / Path(remote).name
        if download and not path.exists():
            url = f"https://huggingface.co/Xenova/{name}/resolve/{rev}/{remote}"
            with httpx.stream("GET", url, timeout=120, follow_redirects=True) as r:
                r.raise_for_status()
                with path.open("xb") as stream:
                    for chunk in r.iter_bytes():
                        stream.write(chunk)
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected contents in {path}")
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(folder / "model_quantized.onnx"), opts, providers=["CPUExecutionProvider"]
    )

    def predict(text, pair=None):
        started = time.perf_counter()
        token = tokenizer.encode(text, pair)
        data = {
            "input_ids": token.ids,
            "attention_mask": token.attention_mask,
            "token_type_ids": token.type_ids,
        }
        inputs = {i.name: np.array([data[i.name]], dtype=np.int64) for i in session.get_inputs()}
        try:
            return session.run(None, inputs)[0][0]
        finally:
            usage.record(name, len(token.ids), time.perf_counter() - started)

    return predict
