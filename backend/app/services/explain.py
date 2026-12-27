"""Explanations. Rules-based text by default; an optional language model may only
rephrase it, and any reply containing a number absent from the facts is rejected."""
import json
import re

import httpx

from ..config import get_settings

NUMBER = re.compile(r"\d+(?:\.\d+)?")


def template(d: dict) -> str:
    if d["differential"] is None:
        return f"There is not enough data to compare the two currencies of {d['pair']}."
    text = f"{d['pair']}: {d['direction']} outlook with a score gap of {d['differential']:+.1f}. "
    text += " ".join(d.get("positive", [])[:2])
    if d.get("risks"):
        text += f" Main risk: {d['risks'][0]}."
    return text.strip()


def numbers(text: str) -> set[float]:
    return {float(n) for n in NUMBER.findall(text)}


def summarise(detail: dict) -> dict:
    s = get_settings()
    base = template(detail)
    if not (s.llm_base_url and s.llm_model):
        return {"text": base, "generated_by": "rules"}
    facts = json.dumps({k: detail.get(k) for k in ("pair", "direction", "differential", "positive", "negative", "risks")}, default=str)
    response = httpx.post(f"{s.llm_base_url.rstrip('/')}/v1/chat/completions", timeout=60, json={
        "model": s.llm_model, "temperature": 0,
        "messages": [
            {"role": "system", "content": "Explain these FX fundamentals in under 90 words. Use only the facts given. No advice, no technical analysis, no new numbers."},
            {"role": "user", "content": facts},
        ],
    })
    response.raise_for_status()
    text = response.json()["choices"][0]["message"]["content"].strip()
    if numbers(text) - numbers(facts):
        return {"text": base, "generated_by": "rules"}
    return {"text": text, "generated_by": s.llm_model}
