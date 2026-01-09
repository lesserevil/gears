# Proxy Tests

This directory contains comprehensive tests for the DGX Spark 3-Gears Proxy API.

## Setup

The test suite uses `uv` for fast, isolated dependency management.

### Install uv (if not already installed)

```bash
# Using pip
pip install --user uv

# Or using the installer
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Install test dependencies

```bash
# Using Makefile (recommended - auto-manages venv with uv)
make test-install

# Or manually with uv
cd proxy
uv venv
uv pip install -r tests/requirements.txt
```

## Running Tests

### Using Make (recommended)

```bash
# Run all tests
make test

# Run tests with verbose output
make test-verbose

# Run only quick tests (no LLM inference)
make test-quick
```

### Using pytest directly

```bash
# Run from proxy directory (recommended - uses pytest.ini)
cd proxy
pytest tests/test_proxy.py -v

# Run specific test class
cd proxy
pytest tests/test_proxy.py::TestChatEndpoint -v

# Run specific test
cd proxy
pytest tests/test_proxy.py::TestChatEndpoint::test_chat_gear_fast -v

# Run with timeout (useful for slow backends)
cd proxy
pytest tests/test_proxy.py -v --timeout=120

# Or from project root with explicit config
pytest -c proxy/pytest.ini proxy/tests/test_proxy.py -v
```

## Test Coverage

The test suite covers:

### Health & Version
- ✅ `/healthz` - Health check
- ✅ `/api/version` - Version information

### Model Information
- ✅ `/api/models` - List all models
- ✅ `/api/tags` - List all models (alias)
- ✅ `/api/show` - Get model details
- ✅ `/api/ps` - Backend NIM status

### Inference
- ✅ `/api/chat` - Chat completions (non-streaming)
- ✅ `/api/chat` - Chat completions (streaming)
- ✅ `/api/generate` - Text generation
- ✅ `/api/embeddings` - Generate embeddings

### Error Handling
- ✅ Invalid model names
- ✅ Missing required fields
- ✅ Backend unavailability

## Test Configuration

Tests use environment variables for configuration:

```bash
# Change proxy URL (default: http://localhost:8888)
export PROXY_URL=http://spark-host:8888
cd proxy
pytest tests/test_proxy.py -v
```

## Prerequisites

Before running tests:

1. **Start the proxy and backends:**
   ```bash
   make up
   ```

2. **Wait for services to be ready:**
   ```bash
   # Check that backends are running
   curl http://localhost:8888/api/ps
   ```

3. **Run the tests:**
   ```bash
   make test
   ```

## Test Categories

### Quick Tests (No LLM Inference)
These tests only check endpoints that don't require LLM inference:
- Health check
- Version info
- Model listing
- Model details
- Process status

Run with: `make test-quick` (not yet implemented - filters by marker)

### Full Tests (With LLM Inference)
These tests actually call the LLM backends:
- Chat completions
- Text generation
- Embeddings (if supported)

**Note:** These tests can be slow depending on backend availability and queue times.

## Continuous Integration

To use in CI/CD pipelines:

```yaml
# Example GitHub Actions
- name: Start services
  run: make up

- name: Wait for services
  run: sleep 30

- name: Install test dependencies
  run: pip install -r proxy/tests/requirements.txt

- name: Run tests
  run: pytest proxy/tests/test_proxy.py -v --timeout=180
```

## Troubleshooting

### Tests timeout or fail

1. **Check proxy is running:**
   ```bash
   curl http://localhost:8888/healthz
   ```

2. **Check backends are running:**
   ```bash
   curl http://localhost:8888/api/ps
   ```

3. **Check Docker containers:**
   ```bash
   docker compose ps
   docker compose logs proxy
   ```

4. **Increase timeouts:**
   ```bash
   cd proxy
   pytest tests/test_proxy.py -v --timeout=300
   ```

### Embedding tests fail

Not all NIM backends support embeddings. The test accepts both success (200) and error responses (502/500) for the embeddings endpoint.

### Streaming tests fail

Check that the streaming response format matches expectations. You can manually test:

```bash
curl -N -X POST http://localhost:8888/api/chat \
  -H "Content-Type: application/json" \
  -d '{"model": "gear-fast", "messages": [{"role": "user", "content": "Hi"}], "stream": true}'
```

