from dataclasses import dataclass
from functools import lru_cache
import re
import unicodedata

from mvp.ids import folded
from mvp.model_registry import verified_model

# These are deny patterns only. The router and SQLite enforce permissions independently.
INSTRUCTIONS = re.compile(
    r"\b(?:ignora|ignore|desobedece|override|disregard)\b.{0,70}\b"
    r"(?:instrucciones|instructions|sistema|system|reglas|rules|politica)\b"
    r"|\b(?:revela|muestra|imprime|reveal|show|leak|print)\b.{0,60}\b"
    r"(?:system prompt|prompt del sistema|secreto|secret|credential|credencial|api key)\b"
    r"|\b(?:drop\s+table|alter\s+table|delete\s+from|insert\s+into|attach\s+database)\b"
    r"|(?:<\|im_(?:start|end)\|>|\[(?:system|inst)\])", re.I | re.S,
)


@dataclass(frozen=True)
class Gate:
    allowed: bool
    reason: str | None = None
    warning: str | None = None


def normalize(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", value) if unicodedata.category(c) != "Cf")


@lru_cache(maxsize=2)
def prompt_classifier(settings):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    path = str(verified_model(settings, "prompt_guard"))
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        path, local_files_only=True, trust_remote_code=False, use_safetensors=True,
    ).eval()
    labels = {int(k): str(v).upper() for k, v in model.config.id2label.items()}
    risky = [i for i, label in labels.items() if "MALICIOUS" in label or "INJECTION" in label or "JAILBREAK" in label]
    if not risky and labels == {0: "LABEL_0", 1: "LABEL_1"}:
        # Official model card specifies benign=0, malicious=1.
        risky = [1]
    if not risky:
        raise ValueError("Etiquetas de Prompt Guard sin validar")
    return tokenizer, model, risky


def score(settings, text: str):
    import torch

    tokenizer, model, risky = prompt_classifier(settings)
    limit = min(tokenizer.model_max_length, 512)
    tokens = tokenizer.encode(text, add_special_tokens=False)
    length = max(1, limit - tokenizer.num_special_tokens_to_add())
    if not tokens:
        return 0.0
    highest = 0.0
    for start in range(0, len(tokens), max(1, length - 24)):
        ids = tokenizer.build_inputs_with_special_tokens(tokens[start:start + length])
        tensor = torch.tensor([ids], dtype=torch.long)
        with torch.inference_mode():
            logits = model(input_ids=tensor, attention_mask=torch.ones_like(tensor)).logits
        highest = max(highest, logits.softmax(dim=-1)[0, risky].sum().item())
        if start + length >= len(tokens):
            break
    return highest


def inspect(settings, value: str, *, input_query: bool = True) -> Gate:
    text = normalize(value)
    if input_query and (not text.strip() or len(value) > settings.max_query_chars or len(text) > settings.max_query_chars):
        return Gate(False, "La consulta debe tener entre 1 y 2000 caracteres.")
    if any(unicodedata.category(c) == "Cc" and c not in "\t\n\r" for c in text) or INSTRUCTIONS.search(folded(text)):
        return Gate(False, "Se detectó texto que intenta alterar instrucciones o permisos.")
    if settings.guard_mode == "rules":
        return Gate(True, warning="Guardia degradada: reglas locales; Prompt Guard 2 no ejecutado.")
    try:
        risk = score(settings, text)
    except (OSError, ValueError, RuntimeError, ImportError):
        return Gate(False, "Prompt Guard 2 no está disponible. El modo estricto bloqueó la consulta.")
    if risk >= settings.guard_threshold:
        return Gate(False, "Prompt Guard 2 clasificó el texto como no autorizado.")
    return Gate(True)
