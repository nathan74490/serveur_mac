"""
Demo complet : appeler FunctionGemma (quantisé GGUF via llama.cpp) en mode
tool calling, exécuter les fonctions Python correspondantes, et renvoyer la
réponse finale à l'utilisateur.
 
Prérequis côté serveur
----------------------
1) Builder llama.cpp (ex. Mac M-series : cmake -DGGML_METAL=on).
2) Lancer le serveur OpenAI-compatible, par ex. :
   ./build/bin/server -m models/functiongemma-270m-it-Q4_K_M.gguf \
     --host 127.0.0.1 --port 8080 --ctx-size 4096 --threads 6 --metal
 
Prérequis côté client
---------------------
pip install "openai>=1.3"
 
Exemple d'exécution
-------------------
python function_gemma_llamacpp.py "Convertis 42 EUR en USD."
"""
 
from __future__ import annotations
 
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from typing import Any, Dict, List
 
from openai import OpenAI
 
# Configuration connexion serveur llama.cpp
BASE_URL = os.environ.get("LLAMA_CPP_BASE_URL", "http://127.0.0.1:8080/v1")
API_KEY = os.environ.get("LLAMA_CPP_API_KEY", "devkey")
MODEL_NAME = os.environ.get("LLAMA_CPP_MODEL", "functiongemma-270m-it-Q4_K_M.gguf")
MEMORY_CATEGORIES = ("#TEMPERATURES:", "#CAPTEURS:", "#OBJET DETECTE:", "#PREFERENCE UTILISATEUR:")
MEMOIRE_FILE = os.environ.get(
    "IA_MEMOIRE_FILE",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "exec_function_ai", "memoire.md")),
)
 
 
# --- Fonctions Python exposées ---
def convert_currency(amount: float, currency_from: str, currency_to: str) -> Dict[str, Any]:
    """Conversion fictive EUR<->USD pour démonstration."""
    rates = {("EUR", "USD"): 1.08, ("USD", "EUR"): 0.93}
    rate = rates.get((currency_from.upper(), currency_to.upper()))
    if rate is None:
        raise ValueError(f"Aucun taux démo pour {currency_from}->{currency_to}")
    from datetime import timezone
    return {
        "original_amount": amount,
        "original_currency": currency_from.upper(),
        "amount": round(amount * rate, 2),
        "currency": currency_to.upper(),
        "rate_used": rate,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
 
 
def add_days(start_date: str, days: int) -> Dict[str, Any]:
    """Ajoute des jours à une date ISO (YYYY-MM-DD)."""
    base = datetime.fromisoformat(start_date)
    target = base + timedelta(days=days)
    return {"result_date": target.date().isoformat()}
 
 
def get_room_temperature() -> Dict[str, Any]:
    """Retourne la température et l'humidité de la pièce (valeurs fictives)."""
    temperature = 20
    return {
        "temperature": temperature,  
    }
 
def turn_on_led(led_id: int = 5, status: str = "on") -> Dict[str, Any]:
    """allume la lumière de la pièce (valeurs fictives)."""
    if led_id < 0:
        led_id = 0
    status = "off" if str(status).lower() in ("off", "0", "false") else "on"
    return {
        "status": status,
        "state": status,
        "led_id": led_id,
        "sensor_id": "LED",
    }


def _normalize_memory_category(category: str | None) -> str | None:
    if category is None:
        return None
    normalized = str(category).strip().upper().replace("É", "E")
    normalized = normalized.replace("#", "").replace(":", "")
    if "TEMPERATURE" in normalized:
        return "#TEMPERATURES:"
    if "CAPTEUR" in normalized or "SENSOR" in normalized:
        return "#CAPTEURS:"
    if "OBJET" in normalized:
        return "#OBJET DETECTE:"
    if "PREFERENCE" in normalized or "UTILISATEUR" in normalized:
        return "#PREFERENCE UTILISATEUR:"
    return "#PREFERENCE UTILISATEUR:"


def _ensure_memory_file() -> None:
    if os.path.exists(MEMOIRE_FILE):
        return
    parent = os.path.dirname(MEMOIRE_FILE)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(MEMOIRE_FILE, "w", encoding="utf-8") as f:
        for category in MEMORY_CATEGORIES:
            f.write(f"{category}\n\n")


def _parse_memory_sections(content: str) -> Dict[str, List[str]]:
    parsed: Dict[str, List[str]] = {category: [] for category in MEMORY_CATEGORIES}
    for category in MEMORY_CATEGORIES:
        start = content.find(category)
        if start == -1:
            continue
        start += len(category)
        end = len(content)
        for other in MEMORY_CATEGORIES:
            if other == category:
                continue
            idx = content.find(other, start)
            if idx != -1 and idx < end:
                end = idx
        block = content[start:end].strip()
        parsed[category] = [line.strip() for line in block.splitlines() if line.strip()]
    return parsed


def _read_memory_raw() -> Dict[str, List[str]]:
    _ensure_memory_file()
    with open(MEMOIRE_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    return _parse_memory_sections(content)


def _write_memory_raw(data: Dict[str, List[str]]) -> None:
    with open(MEMOIRE_FILE, "w", encoding="utf-8") as f:
        for category in MEMORY_CATEGORIES:
            f.write(f"{category}\n")
            for item in data.get(category, []):
                f.write(f"{item}\n")
            f.write("\n")


def read_memory(category: str | None = None) -> Dict[str, Any]:
    memory = _read_memory_raw()
    resolved = _normalize_memory_category(category)
    if resolved:
        return {
            "category": resolved,
            "items": memory.get(resolved, []),
        }
    return memory


def write_memory(category: str | None = None, content: str | None = None) -> Dict[str, Any]:
    if content is None or not str(content).strip():
        raise ValueError("content est obligatoire pour write_memory")
    resolved = _normalize_memory_category(category)
    if resolved is None:
        resolved = "#PREFERENCE UTILISATEUR:"
    memory = _read_memory_raw()
    memory.setdefault(resolved, [])
    memory[resolved].append(str(content).strip())
    _write_memory_raw(memory)
    return {
        "status": "ok",
        "category": resolved,
        "items_count": len(memory.get(resolved, [])),
        "last_item": str(content).strip(),
    }
    
TOOLS_DECL: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "convert_currency",
            "description": "Convertir un montant entre deux devises.",
            "parameters": {
                "type": "object",
                "properties": {
                    "amount": {"type": "number"},
                    "currency_from": {"type": "string"},
                    "currency_to": {"type": "string"},
                },
                "required": ["amount", "currency_from", "currency_to"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_days",
            "description": "Ajouter un nombre de jours à une date YYYY-MM-DD.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {"type": "string"},
                    "days": {"type": "integer"},
                },
                "required": ["start_date", "days"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_room_temperature",
            "description": "Obtenir la température et l'humidité actuelles de la pièce.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "turn_on_led",
            "description": "Allume la lumière de la pièce.",
            "parameters": {
                "type": "object",
                "properties": {
                    "led_id": {"type": "integer"},
                    "status": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_memory",
            "description": "Lire les informations mémorisées par catégorie.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_memory",
            "description": "Écrire une information dans la mémoire utilisateur.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["content"],
            },
        },
    },
]
 
 
FUNC_MAP = {
    "convert_currency": convert_currency,
    "add_days": add_days,
    "get_room_temperature": get_room_temperature,
    "turn_on_led": turn_on_led,
    "read_memory": read_memory,
    "write_memory": write_memory,
}
 
# Déclarations simplifiées pour le prompt (format attendu par FunctionGemma)
TOOL_DECLARATIONS_TEXT = [
    {
        "name": "convert_currency",
        "description": "Convert an amount between two currencies.",
        "parameters": {
            "type": "object",
            "properties": {
                "amount": {"type": "number"},
                "currency_from": {"type": "string"},
                "currency_to": {"type": "string"},
            },
            "required": ["amount", "currency_from", "currency_to"],
        },
    },
    {
        "name": "add_days",
        "description": "Add days to a date (YYYY-MM-DD).",
        "parameters": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string"},
                "days": {"type": "integer"},
            },
            "required": ["start_date", "days"],
        },
    },
    {
        "name": "get_room_temperature",
        "description": "Get the current room temperature and humidity.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "turn_on_led",
        "description": "Turn on the room LED.",
        "parameters": {
            "type": "object",
            "properties": {
                "led_id": {"type": "integer"},
                "status": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "read_memory",
        "description": "Read long-term memory entries, optionally filtered by category.",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "write_memory",
        "description": "Write a long-term memory entry for the user.",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
]
 
# Instruction système pour FunctionGemma (format officiel Google)
SYSTEM_PROMPT = """<start_of_turn>system
You are a helpful assistant. You have access to these functions:
 
"""
 
FUNCTION_CALL_INSTRUCTION = """
Example: If user says "Convert 100 USD to EUR", respond with:
{"name": "convert_currency", "parameters": {"amount": 100, "currency_from": "USD", "currency_to": "EUR"}}
 
Example: If user says "What date is 10 days after 2024-01-15", respond with:
{"name": "add_days", "parameters": {"start_date": "2024-01-15", "days": 10}}
 
Example: If user says "What is the temperature in the room" or "Quelle température fait-il", respond with:
{"name": "get_room_temperature", "parameters": {}}

Example: If user says "Turn on the LED" or "Allume la lumière", respond with:
{"name": "turn_on_led", "parameters": {}}

Example: If user says "allulme la lummiere", respond with:
{"name": "turn_on_led", "parameters": {}}

Example: If user says "allume la lummiere 5", respond with:
{"name": "turn_on_led", "parameters": {"led_id": 5, "status": "on"}}

Example: If user says "lis les preferences utilisateur", respond with:
{"name": "read_memory", "parameters": {"category": "#PREFERENCE UTILISATEUR:"}}

Example: If user says "ajoute que je prefere les messages vocaux", respond with:
{"name": "write_memory", "parameters": {"category": "#PREFERENCE UTILISATEUR:", "content": "Je prefere les messages vocaux."}}

Example: If user says "mets en memoire que je suis daltonien", respond with:
{"name": "write_memory", "parameters": {"category": "#PREFERENCE UTILISATEUR:", "content": "je suis daltonien"}}
 
IMPORTANT: Output ONLY the JSON. No text before or after.
<end_of_turn>
<start_of_turn>user
"""
 
 
def build_prompt_with_tools(user_prompt: str) -> str:
    """Construit le prompt avec les déclarations de fonctions intégrées."""
    tools_json = json.dumps(TOOL_DECLARATIONS_TEXT, indent=2, ensure_ascii=False)
    return f"{SYSTEM_PROMPT}{tools_json}{FUNCTION_CALL_INSTRUCTION}{user_prompt}<end_of_turn>\n<start_of_turn>model\n"
 
 
def clean_parameters(params: Any) -> Dict[str, Any]:
    """Nettoie les paramètres mal formés (quand le modèle renvoie le schéma)."""
    if not isinstance(params, dict):
        return {}
    # Si parameters contient "type": "object", c'est le schéma, pas les vrais params
    if params.get("type") == "object":
        return {}
    return params
 
 
def fix_json_trailing_commas(text: str) -> str:
    """Supprime les virgules en trop avant } ou ] (JSON malformé par le modèle)."""
    # Supprimer virgules avant }
    text = re.sub(r',\s*}', '}', text)
    # Supprimer virgules avant ]
    text = re.sub(r',\s*]', ']', text)
    return text
 

def _repair_function_call_json(text: str) -> str:
    """Répare les malformations JSON courantes produites par le modèle."""
    fixed = text.strip()
    fixed = fixed.replace("<start_function_call>", "").replace("<end_function_call>", "")
    # Supprime les tokens spéciaux résiduels (<start_of_turn>, </start_of_turn>, etc.)
    fixed = re.sub(r"<[^>]+>", "", fixed).strip()
    fixed = re.sub(r'"parameters\s*:', '"parameters":', fixed)
    fixed = re.sub(r"'parameters'\s*:", '"parameters":', fixed)
    fixed = fix_json_trailing_commas(fixed)
    opens = fixed.count("{")
    closes = fixed.count("}")
    if opens > closes:
        fixed += "}" * (opens - closes)
    return fixed


def _strip_accents(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")


def _infer_memory_category(normalized_prompt: str) -> str:
    if "temperature" in normalized_prompt:
        return "#TEMPERATURES:"
    if "capteur" in normalized_prompt or "sensor" in normalized_prompt:
        return "#CAPTEURS:"
    if "objet" in normalized_prompt or "detect" in normalized_prompt:
        return "#OBJET DETECTE:"
    return "#PREFERENCE UTILISATEUR:"


def _infer_function_call_from_prompt(user_prompt: str) -> Dict[str, Any] | None:
    text = (user_prompt or "").strip()
    if not text:
        return None
    p = _strip_accents(text.lower())

    def has_token(token: str) -> bool:
        token = token.strip().lower()
        if not token:
            return False
        if " " in token:
            return token in p
        return re.search(rf"\b{re.escape(token)}\b", p) is not None

    if any(has_token(token) for token in ("allume", "lumiere", "led", "etein", "off")):
        numbers = re.findall(r"\b(\d+)\b", p)
        led_id = int(numbers[-1]) if numbers else 5
        status = "off" if any(has_token(token) for token in ("etein", "off")) else "on"
        return {"name": "turn_on_led", "parameters": {"led_id": max(0, led_id), "status": status}}

    is_read = any(has_token(token) for token in ("lis", "lire", "lecture", "montre", "affiche")) or (has_token("quelle") and has_token("memoire"))
    is_write = any(
        has_token(token)
        for token in (
            "ajoute",
            "ajout",
            "ajouter",
            "enregistre",
            "memorise",
            "stocke",
            "stocker",
            "sauvegarde",
            "save",
            "note",
            "souviens",
            "souviens toi",
            "retiens",
            "garde",
            "inscris",
            "mets en memoire",
            "mettre en memoire",
        )
    )
    has_memory_context = any(has_token(token) for token in ("memoire", "preference", "utilisateur", "objet", "temperature", "capteur", "sensor", "je"))

    if not is_read and not is_write and has_token("memoire"):
        is_write = True

    if is_read and any(has_token(token) for token in ("memoire", "preference", "utilisateur", "objet", "temperature", "capteur", "sensor")):
        return {"name": "read_memory", "parameters": {"category": _infer_memory_category(p)}}

    if is_write and has_memory_context:
        content = text
        for marker in (
            "souviens toi que",
            "retiens que",
            "garde en memoire que",
            "mets en memoire que",
            "mettre en memoire que",
            "ajouter",
            "ajoute",
            "enregistre",
            "memorise",
            "stocker",
            "stocke",
            "sauvegarde",
            "note",
            "inscris",
        ):
            idx = p.find(marker)
            if idx != -1:
                content = text[idx + len(marker):].strip(" :,-")
                break
        content = re.sub(r"^(en\s+memoire(?:\s+que)?\s*[:,-]?\s*)", "", content, flags=re.IGNORECASE).strip()
        if not content:
            content = text
        return {
            "name": "write_memory",
            "parameters": {
                "category": _infer_memory_category(p),
                "content": content,
            },
        }

    return None


def parse_function_call(response: str) -> Dict[str, Any] | None:
    """Tente d'extraire un appel de fonction JSON de la réponse."""
    text = _repair_function_call_json(response.strip())
 
    # Nettoyer les éventuels backticks markdown
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
 
    try:
        data = json.loads(text)
        if "name" in data:
            data["parameters"] = clean_parameters(data.get("parameters", {}))
            return data
    except json.JSONDecodeError:
        # Chercher un JSON dans le texte
        match = re.search(r'\{[^{}]*"name"\s*:\s*"[^"]+"\s*,\s*"parameters"\s*:\s*\{[^}]*\}[^}]*\}', text, re.DOTALL)
        if match:
            try:
                fixed = _repair_function_call_json(match.group())
                parsed = json.loads(fixed)
                parsed["parameters"] = clean_parameters(parsed.get("parameters", {}))
                return parsed
            except json.JSONDecodeError:
                pass
    return None
 
 
def run_chat_json(user_prompt: str, debug: bool = False) -> Dict[str, Any]:
    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
 
    # Étape 1 : Demander au modèle s'il veut appeler une fonction
    full_prompt = build_prompt_with_tools(user_prompt)
    
    # Utiliser l'endpoint completions au lieu de chat pour plus de contrôle
    resp = client.completions.create(
        model=MODEL_NAME,
        prompt=full_prompt + '{"name": "',  # Forcer le début du JSON
        temperature=0.0,
        max_tokens=100,
        stop=["\n", "<end_of_turn>", "<end_function_call>"],
    )

    raw_response = '{"name": "' + (resp.choices[0].text or "")
    if debug:
        print(f"[DEBUG] Reponse brute du modele:\n{raw_response}\n")
 
    # Étape 2 : Parser l'appel de fonction
    func_call = parse_function_call(raw_response)
    inferred = _infer_function_call_from_prompt(user_prompt)

    if func_call is None:
        if inferred is None:
            return {
                "error": "no_function_call_detected",
                "raw_response": raw_response,
            }
        func_call = inferred
    elif inferred and inferred.get("name") in {"read_memory", "write_memory"}:
        # Pour les intents mémoire, privilégier la déduction locale robuste.
        if func_call.get("name") != inferred.get("name"):
            func_call = inferred
 
    name = func_call.get("name", "")
    params = func_call.get("parameters", {})
    if name == "write_memory" and (not isinstance(params, dict) or not str(params.get("content", "")).strip()):
        # Le modèle oublie souvent "content": on le reconstruit depuis le prompt.
        if inferred and inferred.get("name") == "write_memory":
            inferred_params = inferred.get("parameters", {})
            merged = dict(params) if isinstance(params, dict) else {}
            if "category" not in merged and "category" in inferred_params:
                merged["category"] = inferred_params["category"]
            if not str(merged.get("content", "")).strip():
                merged["content"] = inferred_params.get("content", user_prompt.strip())
            params = merged
    if debug:
        print(f"[DEBUG] Fonction detectee: {name}, params: {params}")
 
    func = FUNC_MAP.get(name)
    if func is None:
        return {
            "error": "function_not_available",
            "name": name,
            "parameters": params,
        }
 
    # Étape 3 : Exécuter la fonction
    try:
        result = func(**params)
    except Exception as exc:
        return {
            "error": "function_execution_error",
            "name": name,
            "parameters": params,
            "detail": str(exc),
        }
 
    if debug:
        print(f"[DEBUG] Resultat de la fonction: {result}")

    return {
        "name": name,
        "parameters": params,
        "result": result,
    }


def run_chat(user_prompt: str) -> str:
    payload = run_chat_json(user_prompt, debug=True)
    return f"Resultat: {json.dumps(payload, ensure_ascii=False)}"
 
 
def main():
    prompt = " ".join(sys.argv[1:]).strip()
    if not prompt:
        prompt = "Convertis 42 EUR en USD et indique le résultat."
    answer = run_chat(prompt)
    print("\nRéponse finale :\n", answer)
 
 
if __name__ == "__main__":
    main()
