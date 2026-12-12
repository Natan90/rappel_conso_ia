import json
import os
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import requests
from requests import exceptions as requests_exceptions

from src.taxonomy import CATEGORIES


DEFAULT_PROVIDER = "gemini"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OLLAMA_MODEL = "llama3.2:3b"
DEFAULT_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MAX_ATTEMPTS = 5


class LLMRequestError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMClassification:
    categories: List[str]
    ambiguous: bool
    raw_response: str
    valid: bool
    error: Optional[str] = None


def build_prompt(
    motif: str,
    examples: Optional[Sequence[Dict[str, object]]] = None,
) -> List[Dict[str, str]]:
    categories_text = ", ".join(CATEGORIES)
    system = (
        "Tu es un classificateur technique de motifs de rappels de produits.\n"
        "Ton unique tâche est de classer le motif fourni.\n"
        "N'écris aucun conseil sanitaire, justification ou texte hors JSON.\n"
        f"Utilise uniquement ces catégories exactes : {categories_text}.\n"
        "Une fiche peut appartenir à plusieurs catégories si le motif le dit clairement.\n"
        "Si aucune catégorie n'est justifiée, utilise autre_indetermine.\n"
        "Ne rajoute jamais autre_indetermine à une autre catégorie sauf si l'ambiguïté "
        "empêche réellement tout classement.\n"
        'Réponds uniquement avec: {"categories":["..."],"ambiguous":true|false}'
    )

    messages: List[Dict[str, str]] = [
        {"role": "system", "content": system},
    ]
    if examples:
        examples_text = "\n".join(
            f"Motif: {example['motif']}\n"
            "Réponse: "
            + json.dumps(
                {
                    "categories": example["categories"],
                    "ambiguous": example["ambiguous"],
                },
                ensure_ascii=False,
            )
            for example in examples
        )
        messages.append(
            {
                "role": "user",
                "content": "Exemples à reproduire sans les utiliser comme texte final:\n"
                + examples_text,
            }
        )
        messages.append(
            {
                "role": "assistant",
                "content": "J'ai compris le format et les catégories autorisées.",
            }
        )

    messages.append({"role": "user", "content": motif})
    return messages


def _gemini_payload(
    motif: str,
    examples: Optional[Sequence[Dict[str, str]]],
) -> Dict[str, object]:
    messages = build_prompt(motif, examples)
    system_instruction = messages[0]["content"]
    contents = []
    for message in messages[1:]:
        contents.append(
            {
                "role": (
                    "model"
                    if message["role"] == "assistant"
                    else "user"
                ),
                "parts": [{"text": message["content"]}],
            }
        )

    return {
        "systemInstruction": {
            "parts": [{"text": system_instruction}],
        },
        "contents": contents,
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "categories": {
                        "type": "ARRAY",
                        "items": {
                            "type": "STRING",
                            "enum": list(CATEGORIES),
                        },
                    },
                    "ambiguous": {"type": "BOOLEAN"},
                },
                "required": ["categories", "ambiguous"],
            },
        },
    }


def parse_llm_response(raw_response: str) -> LLMClassification:
    try:
        payload = json.loads(raw_response)
    except json.JSONDecodeError as exc:
        return LLMClassification(
            categories=[],
            ambiguous=True,
            raw_response=raw_response,
            valid=False,
            error=f"Invalid JSON: {exc}",
        )

    if not isinstance(payload, dict):
        return LLMClassification(
            categories=[],
            ambiguous=True,
            raw_response=raw_response,
            valid=False,
            error="JSON root is not an object",
        )

    categories = payload.get("categories")
    ambiguous = payload.get("ambiguous")
    if not isinstance(categories, list):
        return LLMClassification(
            categories=[],
            ambiguous=True,
            raw_response=raw_response,
            valid=False,
            error="categories is not a list",
        )
    if not all(isinstance(category, str) for category in categories):
        return LLMClassification(
            categories=[],
            ambiguous=True,
            raw_response=raw_response,
            valid=False,
            error="categories contains a non-string value",
        )

    unknown = sorted(set(categories) - set(CATEGORIES))
    if unknown:
        return LLMClassification(
            categories=[],
            ambiguous=True,
            raw_response=raw_response,
            valid=False,
            error="Unknown categories: " + ", ".join(unknown),
        )

    unique_categories = list(dict.fromkeys(categories))
    if ambiguous is not None and not isinstance(ambiguous, bool):
        ambiguous = True

    return LLMClassification(
        categories=unique_categories,
        ambiguous=bool(ambiguous),
        raw_response=raw_response,
        valid=True,
    )


def classify_motif(
    motif: str,
    examples: Optional[Sequence[Dict[str, object]]] = None,
    model: Optional[str] = None,
    provider: Optional[str] = None,
    url: Optional[str] = None,
    timeout: float = 120.0,
    max_attempts: int = MAX_ATTEMPTS,
) -> LLMClassification:
    if timeout <= 0:
        raise ValueError("timeout must be greater than zero")
    if max_attempts <= 0:
        raise ValueError("max_attempts must be greater than zero")

    selected_provider = (
        provider or os.getenv("LLM_PROVIDER", DEFAULT_PROVIDER)
    ).lower()
    if selected_provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. See "
                "rapports/guide_gemini_prive.md."
            )
        selected_model = (
            model
            or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        )
        endpoint = (
            url or DEFAULT_GEMINI_URL
        ) + f"/{selected_model}:generateContent"
        request_headers = {"x-goog-api-key": api_key}
        request_payload = _gemini_payload(motif, examples)
    elif selected_provider == "ollama":
        selected_model = (
            model
            or os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        )
        endpoint = url or DEFAULT_OLLAMA_URL
        request_headers = {}
        request_payload = {
            "model": selected_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": build_prompt(motif, examples),
        }
    else:
        raise ValueError(
            f"Unsupported LLM_PROVIDER: {selected_provider}"
        )

    last_error: Optional[str] = None
    for attempt in range(max_attempts):
        try:
            response = requests.post(
                endpoint,
                headers=request_headers,
                json=request_payload,
                timeout=timeout,
            )
            if response.status_code == 429 or response.status_code >= 500:
                if attempt + 1 == max_attempts:
                    raise LLMRequestError(
                        f"{selected_provider} API returned HTTP "
                        f"{response.status_code}: "
                        f"{response.text[:1000]}"
                    )
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(float(retry_after), 60.0)
                except (TypeError, ValueError):
                    delay = min(2**attempt, 30)
                time.sleep(delay)
                continue
            response.raise_for_status()
            payload = response.json()
            if selected_provider == "gemini":
                raw_response = payload["candidates"][0]["content"][
                    "parts"
                ][0]["text"]
            else:
                raw_response = payload["message"]["content"]
            return parse_llm_response(raw_response)
        except (
            requests_exceptions.Timeout,
            requests_exceptions.ConnectionError,
        ) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt + 1 < max_attempts:
                time.sleep(min(2**attempt, 30))
    raise LLMRequestError(
        last_error or f"{selected_provider} request failed"
    )
