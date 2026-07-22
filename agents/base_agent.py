"""
base_agent.py
Kelas dasar yang membungkus pemanggilan Groq API (LLM gratis, model open-source
seperti Llama 3.3 70B). Semua agent reasoning (Eligibility, Document) dan
bagian "penyusunan JSON" dari Search mewarisi kelas ini agar konsisten.

Sejak Fase 4 (Evaluator): setiap pemanggilan call_llm() mencatat latency &
token usage ke self.call_log -- dipakai modul evaluation/ untuk mengukur
metrik Efficiency tanpa perlu instrumentasi terpisah di tiap agent.
"""
import json
import re
import time
from groq import Groq

import config


class BaseAgent:
    name = "BaseAgent"

    def __init__(self):
        config.check_groq_key()
        self.client = Groq(api_key=config.GROQ_API_KEY)
        self.model = config.GROQ_MODEL
        self.call_log = []  # list of dict: {latency_seconds, prompt_tokens, completion_tokens, total_tokens}

    def _log(self, msg: str):
        print(f"[{self.name}] {msg}")

    def call_llm(self, system: str, user_message: str, max_tokens: int = 2000,
                 force_json: bool = False) -> str:
        """
        Memanggil Groq API (endpoint chat completions, kompatibel format OpenAI).
        Jika force_json=True, minta model membalas dalam mode JSON object secara
        eksplisit (didukung sebagian model Groq) -- kalau providernya menolak
        parameter ini, otomatis coba ulang tanpa mode tsb.
        """
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_message},
        ]

        kwargs = dict(model=self.model, messages=messages, max_tokens=max_tokens, temperature=0.3)
        if force_json:
            kwargs["response_format"] = {"type": "json_object"}

        start = time.monotonic()
        try:
            response = self.client.chat.completions.create(**kwargs)
        except Exception as e:
            if force_json:
                # beberapa model/versi tidak mendukung response_format -> retry tanpa itu
                self._log(f"response_format json_object ditolak ({e}), mencoba tanpa mode itu...")
                kwargs.pop("response_format", None)
                response = self.client.chat.completions.create(**kwargs)
            else:
                raise
        latency = time.monotonic() - start

        usage = getattr(response, "usage", None)
        self.call_log.append({
            "latency_seconds": latency,
            "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage else None,
            "completion_tokens": getattr(usage, "completion_tokens", None) if usage else None,
            "total_tokens": getattr(usage, "total_tokens", None) if usage else None,
        })

        return response.choices[0].message.content or ""

    @staticmethod
    def extract_json(text: str):
        """
        Model open-source kadang membungkus JSON dengan ```json ... ``` atau
        menambahkan kalimat pembuka/penutup. Fungsi ini mengekstrak blok JSON
        pertama yang valid dari teks.
        """
        fenced = re.search(r"```(?:json)?\s*(\[.*?\]|\{.*?\})\s*```", text, re.DOTALL)
        candidate = fenced.group(1) if fenced else text

        if not fenced:
            match = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
            if match:
                candidate = match.group(1)

        try:
            return json.loads(candidate)
        except json.JSONDecodeError as e:
            raise ValueError(f"Gagal parsing JSON dari respons LLM: {e}\n---\n{text[:500]}")
