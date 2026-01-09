import json
import os
import time
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

app = FastAPI(title="Gears Proxy")

import yaml # Added import


# ---- Config from gears.yml -----------------------------------------------

GEARS_FILE = os.getenv("GEARS_FILE", "gears.yml")
GEAR_MAP = {}
NAME_MAP = {}

# Load Gears
if os.path.exists(GEARS_FILE):
    try:
        with open(GEARS_FILE, "r") as f:
            config = yaml.safe_load(f)
            for gear in config.get("gears", []):
                name = gear["name"]
                alias = gear.get("alias", f"gear-{name}")
                
                # Handle virtual gears targeting another gear
                if "target" in gear:
                    target = gear["target"]
                    if target in NAME_MAP:
                        target_config = NAME_MAP[target]
                        model_id = target_config["model"]
                        base_url = target_config["base_url"]
                    else:
                        print(f"Warning: Gear '{name}' targets unknown or not-yet-loaded gear '{target}'. Skipping.")
                        continue
                else:
                    model_id = gear["model_id"]
                    # Dynamic base_url based on service name convention {name}-nim
                    # Allow override via environment variable for local dev
                    host = gear.get("host", f"{name}-nim")
                    default_base_url = f"http://{host}:8000"
                    env_var_name = f"{name.upper()}_BASE_URL"
                    base_url = os.getenv(env_var_name, default_base_url)
                
                gear_config = {
                    "base_url": base_url,
                    "model": model_id,
                    "name": name
                }
                GEAR_MAP[alias] = gear_config
                NAME_MAP[name] = gear_config
                
    except Exception as e:
        print(f"Error loading {GEARS_FILE}: {e}")
else:
    print(f"Warning: {GEARS_FILE} not found. Running with empty config.")

# Helper to get base url for heuristic fallbacks
def get_base_url_by_name(name: str, default: str = "") -> str:
    return NAME_MAP.get(name, {}).get("base_url", default)

FAST_BASE_URL = get_base_url_by_name("fast")
BALANCED_BASE_URL = get_base_url_by_name("balanced")
MAX_BASE_URL = get_base_url_by_name("max")


def resolve_model(model: str) -> Dict[str, str]:
    """
    Map a user-facing model name to (base_url, model_id).

    - If model is one of our gear aliases, use that mapping.
    - Otherwise assume it's a full NIM model id and route:
      * Fast gear for small models
      * Balanced gear for Nemotron Nano
      * Max gear for 32B+ (simple heuristic)
    """
    if model in GEAR_MAP:
        return GEAR_MAP[model]

    # Simple heuristics; tweak as desired.
    # Note: These rely on specific gears ('fast', 'balanced', 'max') existing.
    if "8b" in model.lower() and FAST_BASE_URL:
        return {"base_url": FAST_BASE_URL, "model": model}
    if ("nano" in model.lower() or "9b" in model.lower() or "11b" in model.lower()) and BALANCED_BASE_URL:
        return {"base_url": BALANCED_BASE_URL, "model": model}
    
    # Default: max gear (if available), else fast, else balanced
    default_url = MAX_BASE_URL or FAST_BASE_URL or BALANCED_BASE_URL
    if default_url:
        return {"base_url": default_url, "model": model}
        
    # No gears available
    raise HTTPException(status_code=503, detail="No gears configured.")


# ---- Ollama-style request/response models --------------------------------


class OllamaChatMessage(BaseModel):
    role: str
    content: str


class OllamaChatRequest(BaseModel):
    model: str
    messages: List[OllamaChatMessage]
    stream: Optional[bool] = False
    options: Optional[Dict[str, Any]] = None


class OllamaChatResponseMessage(BaseModel):
    role: str
    content: str


class OllamaChatResponse(BaseModel):
    model: str
    created_at: str
    message: OllamaChatResponseMessage
    done: bool = True


class OllamaGenerateRequest(BaseModel):
    model: str
    prompt: str
    stream: Optional[bool] = False
    options: Optional[Dict[str, Any]] = None


class OllamaGenerateResponse(BaseModel):
    model: str
    created_at: str
    response: str
    done: bool = True


class ModelInfo(BaseModel):
    name: str
    model: str
    modified_at: str
    size: int = 0
    digest: str = ""
    details: Dict[str, Any] = {}


class ModelsResponse(BaseModel):
    models: List[ModelInfo]


class ShowRequest(BaseModel):
    name: str


class ShowResponse(BaseModel):
    modelfile: str = ""
    parameters: str = ""
    template: str = ""
    details: Dict[str, Any] = {}
    model_info: Dict[str, Any] = {}


class EmbeddingsRequest(BaseModel):
    model: str
    prompt: str


class EmbeddingsResponse(BaseModel):
    embedding: List[float]


class VersionResponse(BaseModel):
    version: str
    proxy_name: str
    capabilities: List[str]


class ProcessInfo(BaseModel):
    name: str
    model: str
    size: str
    status: str
    base_url: str


class ProcessStatusResponse(BaseModel):
    models: List[ProcessInfo]


# ... existing code ...

# ---- OpenAI-style request/response models --------------------------------

class OpenAIModelInfo(BaseModel):
    id: str
    object: str = "model"
    created: int
    owned_by: str = "spark-proxy"

class OpenAIModelsResponse(BaseModel):
    object: str = "list"
    data: List[OpenAIModelInfo]

class OpenAIChatRequest(BaseModel):
    model: str
    messages: List[Dict[str, Any]]
    stream: Optional[bool] = False
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    max_tokens: Optional[int] = None
    # Add other common parameters as needed to pass through

class OpenAICompletionRequest(BaseModel):
    model: str
    prompt: str
    stream: Optional[bool] = False
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    top_p: Optional[float] = None

class OpenAIEmbeddingRequest(BaseModel):
    model: str
    input: str | List[str]

# ... existing HTTP Client ... (keep client)

# ---- HTTP client ---------------------------------------------------------

client = httpx.AsyncClient(timeout=120.0)

# ---- OpenAI Compatible Routes --------------------------------------------

@app.get("/v1/models", response_model=OpenAIModelsResponse)
async def list_models_openai():
    """
    List available models in OpenAI format.
    """
    models = []
    current_time = int(time.time())
    for gear_name, config in GEAR_MAP.items():
        models.append(
            OpenAIModelInfo(
                id=gear_name,
                created=current_time,
                owned_by=config["model"] # Show underlying model ID as owner
            )
        )
    return OpenAIModelsResponse(data=models)

@app.post("/v1/chat/completions")
async def chat_completions_openai(req: OpenAIChatRequest):
    """
    OpenAI-compatible chat completions.
    """
    route = resolve_model(req.model)
    base_url = route["base_url"]
    model_id = route["model"]

    # Construct payload for backend
    # Since NIMs are OpenAI compatible, we can largely pass through the request,
    # but we MUST ensure the 'model' field matches what the backend expects (the real model ID).
    payload = req.model_dump(exclude_none=True)
    payload["model"] = model_id

    if req.stream:
        async def stream_generator():
            try:
                async with client.stream(
                    "POST",
                    f"{base_url}/v1/chat/completions",
                    json=payload,
                    timeout=120.0,
                ) as nim_resp:
                    if nim_resp.status_code != 200:
                        error_text = await nim_resp.aread()
                        yield json.dumps({"error": error_text.decode()}) + "\n"
                        return

                    async for line in nim_resp.aiter_lines():
                        if line: # Pass through all lines (data: ...)
                            yield line + "\n"
            except httpx.RequestError as e:
                yield json.dumps({"error": f"NIM request failed: {str(e)}"}) + "\n"

        return StreamingResponse(stream_generator(), media_type="text/event-stream")

    # Non-streaming
    try:
        nim_resp = await client.post(f"{base_url}/v1/chat/completions", json=payload)
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"NIM request failed: {e}") from e

    if nim_resp.status_code != 200:
        raise HTTPException(status_code=nim_resp.status_code, detail=nim_resp.text)

    return nim_resp.json()

@app.post("/v1/completions")
async def completions_openai(req: OpenAICompletionRequest):
    """
    OpenAI-compatible completions (legacy/instruct).
    """
    route = resolve_model(req.model)
    base_url = route["base_url"]
    model_id = route["model"]

    payload = req.model_dump(exclude_none=True)
    payload["model"] = model_id

    if req.stream:
         async def stream_generator():
            try:
                async with client.stream(
                    "POST",
                    f"{base_url}/v1/completions",
                    json=payload,
                    timeout=120.0,
                ) as nim_resp:
                    if nim_resp.status_code != 200:
                        error_text = await nim_resp.aread()
                        yield json.dumps({"error": error_text.decode()}) + "\n"
                        return

                    async for line in nim_resp.aiter_lines():
                         if line:
                            yield line + "\n"
            except httpx.RequestError as e:
                yield json.dumps({"error": f"NIM request failed: {str(e)}"}) + "\n"
         
         return StreamingResponse(stream_generator(), media_type="text/event-stream")

    try:
        nim_resp = await client.post(f"{base_url}/v1/completions", json=payload)
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"NIM request failed: {e}") from e

    if nim_resp.status_code != 200:
        raise HTTPException(status_code=nim_resp.status_code, detail=nim_resp.text)

    return nim_resp.json()

@app.post("/v1/embeddings")
async def embeddings_openai(req: OpenAIEmbeddingRequest):
    """
    OpenAI-compatible embeddings.
    """
    route = resolve_model(req.model)
    base_url = route["base_url"]
    model_id = route["model"]

    payload = req.model_dump(exclude_none=True)
    payload["model"] = model_id

    try:
        nim_resp = await client.post(f"{base_url}/v1/embeddings", json=payload)
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"NIM request failed: {e}") from e

    if nim_resp.status_code != 200:
        raise HTTPException(status_code=nim_resp.status_code, detail=nim_resp.text)

    return nim_resp.json()

# ... existing routes ...



@app.post("/api/chat")
async def api_chat(req: OllamaChatRequest):
    route = resolve_model(req.model)
    base_url = route["base_url"]
    model_id = route["model"]

    payload: Dict[str, Any] = {
        "model": model_id,
        "messages": [{"role": m.role, "content": m.content} for m in req.messages],
        "stream": req.stream if req.stream else False,
    }

    # Map some common options if provided
    if req.options:
        if "temperature" in req.options:
            payload["temperature"] = req.options["temperature"]
        if "top_p" in req.options:
            payload["top_p"] = req.options["top_p"]
        if "max_tokens" in req.options:
            payload["max_tokens"] = req.options["max_tokens"]

    # Handle streaming
    if req.stream:
        async def stream_generator():
            try:
                async with client.stream(
                    "POST",
                    f"{base_url}/v1/chat/completions",
                    json=payload,
                    timeout=120.0,
                ) as nim_resp:
                    if nim_resp.status_code != 200:
                        error_text = await nim_resp.aread()
                        yield json.dumps({"error": error_text.decode()}) + "\n"
                        return

                    async for line in nim_resp.aiter_lines():
                        if line.startswith("data: "):
                            data_str = line[6:]
                            if data_str.strip() == "[DONE]":
                                # Send final done message
                                yield json.dumps({
                                    "model": req.model,
                                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                    "message": {"role": "assistant", "content": ""},
                                    "done": True,
                                }) + "\n"
                                break
                            try:
                                chunk = json.loads(data_str)
                                delta = chunk.get("choices", [{}])[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    yield json.dumps({
                                        "model": req.model,
                                        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                        "message": {"role": "assistant", "content": content},
                                        "done": False,
                                    }) + "\n"
                            except json.JSONDecodeError:
                                continue
            except httpx.RequestError as e:
                yield json.dumps({"error": f"NIM request failed: {str(e)}"}) + "\n"

        return StreamingResponse(stream_generator(), media_type="application/x-ndjson")

    # Non-streaming response
    try:
        nim_resp = await client.post(f"{base_url}/v1/chat/completions", json=payload)
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"NIM request failed: {e}") from e

    if nim_resp.status_code != 200:
        raise HTTPException(status_code=nim_resp.status_code, detail=nim_resp.text)

    data = nim_resp.json()
    # OpenAI-style: choices[0].message.content
    content = data["choices"][0]["message"]["content"]

    return OllamaChatResponse(
        model=req.model,
        created_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        message=OllamaChatResponseMessage(role="assistant", content=content),
    )


@app.post("/api/generate", response_model=OllamaGenerateResponse)
async def api_generate(req: OllamaGenerateRequest):
    route = resolve_model(req.model)
    base_url = route["base_url"]
    model_id = route["model"]

    payload: Dict[str, Any] = {
        "model": model_id,
        "prompt": req.prompt,
        "stream": False,
    }

    if req.options:
        if "temperature" in req.options:
            payload["temperature"] = req.options["temperature"]
        if "top_p" in req.options:
            payload["top_p"] = req.options["top_p"]
        if "max_tokens" in req.options:
            payload["max_tokens"] = req.options["max_tokens"]

    try:
        nim_resp = await client.post(f"{base_url}/v1/completions", json=payload)
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"NIM request failed: {e}") from e

    if nim_resp.status_code != 200:
        raise HTTPException(status_code=nim_resp.status_code, detail=nim_resp.text)

    data = nim_resp.json()
    # OpenAI-style: choices[0].text
    text = data["choices"][0]["text"]

    return OllamaGenerateResponse(
        model=req.model,
        created_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        response=text,
    )


@app.get("/api/models", response_model=ModelsResponse)
@app.get("/api/tags", response_model=ModelsResponse)
async def list_models():
    """
    Return a list of available models.
    Compatible with Ollama's /api/tags endpoint.
    """
    models = []
    for gear_name, config in GEAR_MAP.items():
        models.append(
            ModelInfo(
                name=gear_name,
                model=config["model"],
                modified_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                details={
                    "base_url": config["base_url"],
                    "gear": gear_name,
                },
            )
        )
    return ModelsResponse(models=models)


@app.post("/api/show", response_model=ShowResponse)
async def show_model(req: ShowRequest):
    """
    Show details about a specific model/gear.
    """
    # Map the model name to get configuration
    route = resolve_model(req.name)
    base_url = route["base_url"]
    model_id = route["model"]

    # Extract size from model name (simple heuristic)
    size = "unknown"
    if "8b" in model_id.lower():
        size = "8B"
    elif "9b" in model_id.lower():
        size = "9B"
    elif "32b" in model_id.lower():
        size = "32B"

    # Determine gear
    gear = "custom"
    for gear_name, config in GEAR_MAP.items():
        if config["base_url"] == base_url and config["model"] == model_id:
            gear = gear_name
            break

    return ShowResponse(
        modelfile=f"# Model: {model_id}\n# Gear: {gear}\n# Base URL: {base_url}",
        parameters=f"temperature 0.7\ntop_p 0.9\nmax_tokens 512",
        template="",
        details={
            "parent_model": "",
            "format": "gguf",
            "family": model_id.split("/")[0] if "/" in model_id else "unknown",
            "families": [model_id.split("/")[0]] if "/" in model_id else [],
            "parameter_size": size,
            "quantization_level": "unknown",
        },
        model_info={
            "base_url": base_url,
            "model_id": model_id,
            "gear": gear,
            "size": size,
        },
    )


@app.post("/api/embeddings", response_model=EmbeddingsResponse)
async def generate_embeddings(req: EmbeddingsRequest):
    """
    Generate embeddings for the given text.
    Routes to the appropriate NIM backend.
    """
    route = resolve_model(req.model)
    base_url = route["base_url"]
    model_id = route["model"]

    payload = {
        "input": req.prompt,
        "model": model_id,
    }

    try:
        nim_resp = await client.post(f"{base_url}/v1/embeddings", json=payload)
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=502,
            detail=f"NIM embeddings request failed: {e}. Note: Not all NIMs support embeddings.",
        ) from e

    if nim_resp.status_code != 200:
        raise HTTPException(
            status_code=nim_resp.status_code,
            detail=f"NIM returned error: {nim_resp.text}. This model may not support embeddings.",
        )

    data = nim_resp.json()
    # OpenAI-style: data[0].embedding
    embedding = data["data"][0]["embedding"]

    return EmbeddingsResponse(embedding=embedding)


@app.get("/api/version", response_model=VersionResponse)
async def get_version():
    """
    Return version and capability information.
    """
    return VersionResponse(
        version="1.0.0",
        proxy_name="DGX Spark 3-Gears Proxy",
        capabilities=[
            "chat",
            "generate",
            "embeddings",
            "streaming",
            "models",
            "show",
            "ps",
        ],
    )


@app.get("/api/ps", response_model=ProcessStatusResponse)
async def process_status():
    """
    Return status of all backend NIMs (running/stopped).
    """
    processes = []

    for gear_name, config in GEAR_MAP.items():
        base_url = config["base_url"]
        model_id = config["model"]

        # Extract size
        size = "unknown"
        if "8b" in model_id.lower():
            size = "8B"
        elif "9b" in model_id.lower():
            size = "9B"
        elif "32b" in model_id.lower():
            size = "32B"

        # Check if the backend is responding
        status = "stopped"
        try:
            health_resp = await client.get(f"{base_url}/v1/models", timeout=5.0)
            if health_resp.status_code == 200:
                status = "running"
        except (httpx.RequestError, httpx.TimeoutException):
            status = "stopped"

        processes.append(
            ProcessInfo(
                name=gear_name,
                model=model_id,
                size=size,
                status=status,
                base_url=base_url,
            )
        )

    return ProcessStatusResponse(models=processes)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}
