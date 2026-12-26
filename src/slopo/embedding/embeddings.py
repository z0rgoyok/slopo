import math
import os

from slopo.config import Config
from slopo.embedding.models import UnembeddedUnit, EmbeddedUnit


class EmbeddingError(Exception):
    pass


def embed_units(batch: list[UnembeddedUnit], config: Config) -> list[EmbeddedUnit]:
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    import litellm  # type: ignore[import-untyped]

    litellm.suppress_debug_info = True
    try:
        response = litellm.embedding(  # type: ignore[call-overload]
            model=config.embedding_model,
            input=[u.body for u in batch],
            dimensions=config.embedding_dimensions,
            api_key=config.embedding_api_key,
            **config.embedding_params,
        )
    except tuple(litellm.LITELLM_EXCEPTION_TYPES) as e:  # type: ignore[misc]
        raise EmbeddingError(str(e)) from e

    if len(response.data) != len(batch):
        raise EmbeddingError(
            f"Embedding model '{config.embedding_model}' returned "
            f"{len(response.data)} vectors for a batch of {len(batch)} units."
        )

    result = []
    for unit, item in zip(batch, response.data):
        vector = item["embedding"]
        if len(vector) != config.embedding_dimensions:
            raise EmbeddingError(
                f"Embedding model '{config.embedding_model}' returned a vector of "
                f"size {len(vector)}, but embedding_dimensions is configured as "
                f"{config.embedding_dimensions}."
            )
        if not all(
            isinstance(v, (int, float))
            and not isinstance(v, bool)
            and math.isfinite(v)
            for v in vector
        ):
            raise EmbeddingError(
                f"Embedding model '{config.embedding_model}' returned a non-finite "
                f"embedding value for unit '{unit.body_hash}'."
            )
        norm_sq = math.fsum(float(v) * float(v) for v in vector)
        if not math.isfinite(norm_sq) or norm_sq <= 0.0:
            raise EmbeddingError(
                f"Embedding model '{config.embedding_model}' returned a zero-norm "
                f"embedding vector for unit '{unit.body_hash}'."
            )
        result.append(EmbeddedUnit(body_hash=unit.body_hash, vector=vector))
    return result
