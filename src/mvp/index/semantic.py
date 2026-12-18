from functools import lru_cache

import numpy as np

from mvp.model_registry import verified_model


@lru_cache(maxsize=2)
def encoder(settings):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(settings.llm_threads)
    model = SentenceTransformer(str(verified_model(settings, "e5")), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    if model.get_sentence_embedding_dimension() != 384 or model.max_seq_length != 512:
        raise ValueError("Dimensión o límite de E5 incompatible con el contrato")
    return model


def encode(settings, texts, prefix, progress=None):
    model = encoder(settings)
    values = [prefix + ": " + text for text in texts]
    lengths = model.tokenizer(values, truncation=False, return_length=True, verbose=False)["length"]
    accepted = [i for i, size in enumerate(lengths) if size <= 512]
    rejected = [i for i, size in enumerate(lengths) if size > 512]
    vectors = np.zeros((len(texts), 384), dtype=np.float32)
    accepted.sort(key=lengths.__getitem__)
    step = settings.e5_batch * 24
    for start in range(0, len(accepted), step):
        indices = accepted[start:start + step]
        vectors[indices] = model.encode(
            [values[i] for i in indices], batch_size=settings.e5_batch,
            normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False,
        )
        if progress:
            progress(len(indices))
    return vectors, rejected
