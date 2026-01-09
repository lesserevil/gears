# DGX Spark 3 Gears (NIM + Ollama-style Proxy)

This repo runs three NVIDIA NIM LLM microservices on a single DGX Spark:

* **gear-fast**: Llama-3.1-8B-Instruct-DGX-Spark (fast chat)
* **gear-balanced**: NVIDIA-Nemotron-Nano-9B-v2-DGX-Spark (better reasoning/coding)
* **gear-max**: Qwen-3-32B-DGX-Spark (max-quality)

All are exposed through a single Ollama-style proxy on `http://<spark-host>:8888`.

## Quick Start

See [Setup](#setup) above to configure your NGC API key first, then:

```bash
# Pull images and start services
make install

# Or just start if already installed
make up
```

### Auto-start at Boot (Systemd)

To have the proxy start automatically at boot:

```bash
# Install the systemd service
sudo ./scripts/install-service.sh

# Add NGC API key if needed
sudo systemctl edit spark4omoc
# Add: Environment="NGC_API_KEY=your_key_here"

# Start the service
sudo systemctl start spark4omoc

# Check status
sudo systemctl status spark4omoc
```

See [SYSTEMD.md](SYSTEMD.md) for detailed instructions.

## API Endpoints

The proxy exposes an Ollama-compatible API:

- **POST /api/chat** - Chat completions (supports streaming)
- **POST /api/generate** - Text generation
- **POST /api/embeddings** - Generate embeddings
- **GET /api/models** - List available models
- **POST /api/show** - Get model details
- **GET /api/version** - Proxy version info
- **GET /api/ps** - Backend NIM status
- **GET /healthz** - Health check

## Usage Examples

### Using curl

```bash
# Chat completion
curl -X POST http://localhost:8888/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gear-fast",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'

# Streaming chat
curl -X POST http://localhost:8888/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gear-balanced",
    "messages": [{"role": "user", "content": "Tell me a story"}],
    "stream": true
  }'

# List models
curl http://localhost:8888/api/models

# Check status
curl http://localhost:8888/api/ps
```

### Using Python

```python
import requests

response = requests.post(
    "http://localhost:8888/api/chat",
    json={
        "model": "gear-fast",
        "messages": [{"role": "user", "content": "Hello!"}]
    }
)
print(response.json()["message"]["content"])
```

## Available Models

- `gear-fast` - Llama 3.1 8B (fastest response)
- `gear-balanced` - Nemotron Nano 9B (balanced performance)
- `gear-max` - Qwen3 32B (best quality)

## Management Commands

```bash
make up           # Start services (rebuilds proxy if code changed)
make start        # Start services without rebuilding
make down         # Stop services
make restart      # Restart services
make build        # Build only the proxy image
make health       # Check proxy and backend health
make status       # Check Docker container status
make logs         # View all logs
make logs-proxy   # View proxy logs only
make clean        # Stop and remove containers
make clean-cache  # Remove NIM model cache (forces re-download)
```

## Model Caching

NIM models are cached locally in `.nim-cache/` to avoid re-downloading on each startup. Each gear has its own subdirectory:
- `.nim-cache/fast/` - Llama 3.1 8B models
- `.nim-cache/balanced/` - Nemotron Nano 9B models  
- `.nim-cache/max/` - Qwen3 32B models

The cache location can be customized with the `NIM_CACHE_DIR` environment variable:

```bash
export NIM_CACHE_DIR=/data/nim-cache
make up
```

To clear all caches:

```bash
make clean-cache
```

**Note:** The first startup will download models (~5-15GB per model, ~20-45GB total). Subsequent startups will reuse cached models and start much faster.

## Testing

The proxy includes a comprehensive test suite covering all API endpoints:
- ✅ Health & version checks
- ✅ Model listing & details
- ✅ Chat completions (streaming & non-streaming)
- ✅ Text generation
- ✅ Embeddings
- ✅ Backend status monitoring
- ✅ Error handling

### Setup and Run Tests

Tests use `uv` for fast, isolated dependency management:

```bash
# Install uv (if needed)
pip install --user uv

# Run full test (restarts services, waits for readiness)
make test

# Run tests assuming services are already running (faster)
make test-dirty

# Run quick tests (no LLM inference, assumes services running)
make test-quick

# Run specific test category (assumes services running)
make test-chat

# Run with verbose output (assumes services running)
make test-verbose
```

**Documentation:**
- [TESTING.md](TESTING.md) - Complete testing guide
- [proxy/tests/README.md](proxy/tests/README.md) - Detailed test documentation

## Requirements

- DGX Spark with NVIDIA GPUs
- Docker with NVIDIA Container Toolkit
- NGC account and API key ([Get one here](https://org.ngc.nvidia.com/setup/api-key))
- Access to NVIDIA NIM images

## Setup

### 1. Set NGC API Key

The NIM containers require an NGC API key to download models:

```bash
# Set in your environment
export NGC_API_KEY="your_ngc_api_key_here"

# Or add to your shell profile (~/.bashrc, ~/.zshrc, etc.)
echo 'export NGC_API_KEY="your_ngc_api_key_here"' >> ~/.bashrc
source ~/.bashrc
```

### 2. Configure Context Length (Optional)

By default, context lengths are configured as follows:
- `gear-fast` and `gear-balanced`: **16K tokens**
- `gear-max`: **40K tokens** (native context)

You can customize these for your workload:

```bash
# For 32K context on fast/balanced gears
export NIM_MAX_MODEL_LEN=32768

# For custom context on max gear
export NIM_MAX_MODEL_LEN_MAX=65536  # 64K tokens

# Adjust GPU memory utilization (0.0-1.0)
export NIM_GPU_MEMORY_UTILIZATION=0.95       # fast/balanced (default)
export NIM_GPU_MEMORY_UTILIZATION_MAX=0.70   # max (default, allows all 3 gears)
```

**Model Native Context Limits:**
- `gear-fast` (Llama 3.1 8B): Up to **128K tokens**
- `gear-balanced` (Nemotron Nano 9B): Up to **8K tokens**
- `gear-max` (Qwen3 32B): **40K tokens** native

**Extending Beyond Native Context (Experimental):**

You can extend context beyond native limits, but this may reduce output quality:

```bash
export NIM_MAX_MODEL_LEN_MAX=262144           # 256K tokens
export VLLM_ALLOW_LONG_MAX_MODEL_LEN=1        # Allow override
make restart
```

**Note:** Higher context uses more GPU memory. Test with your workload to find the right balance.

### 3. Start Services

```bash
make up
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.