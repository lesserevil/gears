# Testing Guide for spark4omoc Proxy

This document provides an overview of the testing infrastructure for the DGX Spark 3-Gears Proxy.

## Quick Start

### Option 1: Full Test (Recommended for CI/CD)

```bash
# Install uv (if not already installed)
pip install --user uv

# Restarts services, waits for readiness, runs all tests
make test
```

### Option 2: Quick Iteration (Services Already Running)

```bash
# 1. Start services once
make up

# 2. Install uv (if needed)
pip install --user uv

# 3. Run tests (assumes services running - faster)
make test-dirty
```

**Note:** Tests use `uv` to manage an isolated virtual environment in `proxy/.venv/`. This avoids conflicts with system Python packages (PEP 668).

- **`make test`** - Full test: restarts services, waits for backends, runs all tests
- **`make test-dirty`** - Fast test: assumes services already running
- **`make test-quick`** - Quick tests only (no LLM inference)

## Test Suite Overview

The test suite provides comprehensive coverage of all proxy endpoints:

### Endpoints Tested

#### Health & Metadata
- ✅ `GET /healthz` - Health check
- ✅ `GET /api/version` - Version and capabilities
- ✅ `GET /api/models` - List available models
- ✅ `GET /api/tags` - List models (Ollama alias)
- ✅ `POST /api/show` - Get model details
- ✅ `GET /api/ps` - Backend NIM status

#### Inference Endpoints
- ✅ `POST /api/chat` - Chat completions (non-streaming)
- ✅ `POST /api/chat` - Chat completions (streaming)
- ✅ `POST /api/generate` - Text generation
- ✅ `POST /api/embeddings` - Generate embeddings

#### Error Handling
- ✅ Invalid model names
- ✅ Missing required fields
- ✅ Backend unavailability scenarios

## Test Categories

### 1. Quick Tests (No LLM Inference)
Fast tests that don't require LLM inference:

```bash
make test-quick
```

Tests:
- Health check
- Version information
- Model listing
- Model details
- Process status

**Typical runtime:** < 5 seconds

### 2. Chat Tests
Tests specifically for chat endpoints:

```bash
make test-chat
```

Tests:
- Non-streaming chat
- Streaming chat
- Custom options (temperature, top_p, max_tokens)
- All three gears (fast, balanced, max)

**Typical runtime:** 30-60 seconds (depends on backend queue)

### 3. Full Test Suite
All tests including LLM inference:

```bash
make test
```

**Typical runtime:** 2-5 minutes (depends on backend availability)

## Test Commands

### Basic Commands

```bash
make test-install      # Install test dependencies
make test              # Full test: restart services, wait, run all tests
make test-dirty        # Run tests (assumes services already running)
make test-verbose      # Run with detailed output (assumes services running)
make test-quick        # Run quick tests only (assumes services running)
make test-chat         # Run chat tests only (assumes services running)
```

### Advanced Usage

```bash
# Run from proxy directory (recommended - uses pytest.ini)
cd proxy
pytest tests/test_proxy.py::TestChatEndpoint -v
pytest tests/test_proxy.py::TestChatEndpoint::test_chat_streaming -v
pytest tests/test_proxy.py -v --timeout=300

# Or from project root with explicit config
pytest -c proxy/pytest.ini proxy/tests/test_proxy.py -v

# Run with custom proxy URL
PROXY_URL=http://spark-host:8888 pytest tests/test_proxy.py -v
```

## Test Structure

```
proxy/
├── pytest.ini               # Pytest configuration
├── main.py                  # Proxy application
├── Dockerfile
└── tests/
    ├── __init__.py          # Package marker
    ├── README.md            # Detailed test documentation
    ├── requirements.txt     # Test dependencies
    └── test_proxy.py        # Main test suite
        ├── TestHealthEndpoint
        ├── TestVersionEndpoint
        ├── TestModelsEndpoint
        ├── TestShowEndpoint
        ├── TestProcessStatusEndpoint
        ├── TestChatEndpoint
        ├── TestGenerateEndpoint
        ├── TestEmbeddingsEndpoint
        └── TestErrorHandling
```

## Configuration

### Environment Variables

```bash
# Proxy URL (default: http://localhost:8888)
export PROXY_URL=http://spark-host:8888

# Run tests
pytest tests/test_proxy.py -v
```

### Pytest Configuration

See `proxy/pytest.ini` for default configuration:
- Default timeout: 120 seconds
- Test discovery patterns
- Test markers

When running pytest directly, either:
- Run from the proxy directory: `cd proxy && pytest tests/test_proxy.py -v`
- Or specify the config: `pytest -c proxy/pytest.ini proxy/tests/test_proxy.py -v`

## Pre-flight Checks

The `scripts/run-tests.sh` script performs automatic checks:

1. ✅ Pytest installation
2. ✅ Proxy availability (waits up to 60 seconds)
3. ✅ Backend status check
4. ⚠️  Warning if no backends are running

## Continuous Integration

### GitHub Actions

An example CI/CD workflow is provided:

```
.github/workflows/test.yml.example
```

To enable:
1. Rename to `.github/workflows/test.yml`
2. Set up a self-hosted runner with:
   - Docker and Docker Compose
   - NVIDIA GPUs and Container Toolkit
   - Access to NGC container registry
3. Add `NGC_API_KEY` secret to repository

### Requirements for CI

- Self-hosted runner (requires GPU access)
- NGC API key
- Docker with NVIDIA Container Toolkit
- Sufficient GPU memory for all three NIMs

## Troubleshooting

### Tests fail with connection errors

**Problem:** Cannot connect to proxy

**Solution:**
```bash
# Check if proxy is running
curl http://localhost:8888/healthz

# Check Docker containers
make status

# View logs
make logs
```

### Tests timeout

**Problem:** Tests hang or timeout

**Solution:**
```bash
# Check backend status
curl http://localhost:8888/api/ps

# All backends should show "running"
# If "stopped", give them more time or check logs:
make logs-fast
make logs-balanced
make logs-max

# Increase timeout
pytest tests/test_proxy.py -v --timeout=300
```

### Embeddings tests fail

**Problem:** Embeddings endpoint returns 502

**Expected:** Not all NIMs support embeddings. The test accepts both success (200) and error (502/500) responses.

### Streaming tests fail

**Problem:** Streaming chat doesn't work

**Solution:**
```bash
# Test streaming manually
curl -N -X POST http://localhost:8888/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gear-fast",
    "messages": [{"role": "user", "content": "Count to 5"}],
    "stream": true
  }'

# Check proxy logs for errors
make logs-proxy
```

## Test Development

### Adding New Tests

1. Add test method to appropriate class in `test_proxy.py`
2. Follow naming convention: `test_<feature>_<scenario>`
3. Include docstring describing what is tested
4. Use appropriate assertions

Example:

```python
class TestChatEndpoint:
    def test_chat_with_system_message(self):
        """Test chat with system message."""
        response = requests.post(
            f"{PROXY_URL}/api/chat",
            json={
                "model": "gear-fast",
                "messages": [
                    {"role": "system", "content": "You are helpful"},
                    {"role": "user", "content": "Hi"}
                ],
            },
            timeout=60,
        )
        assert response.status_code == 200
        # Additional assertions...
```

### Running Tests During Development

```bash
# Run tests in watch mode (requires pytest-watch)
pip install pytest-watch
cd proxy
ptw tests/test_proxy.py

# Run specific test repeatedly
cd proxy
watch pytest tests/test_proxy.py::TestChatEndpoint::test_chat_gear_fast -v
```

## Best Practices

1. **Always start services before testing:**
   ```bash
   make up
   ```

2. **Wait for backends to be ready:**
   - Quick tests can run immediately
   - LLM tests need backends fully initialized (30-60 seconds)

3. **Use appropriate timeouts:**
   - Quick tests: 5-10 seconds
   - Chat/Generate: 60-120 seconds
   - Embeddings: 30-60 seconds

4. **Check backend status before reporting failures:**
   ```bash
   curl http://localhost:8888/api/ps
   ```

5. **Clean up between test runs if needed:**
   ```bash
   make restart
   ```

## Test Metrics

Expected test performance (approximate):

| Test Category | Count | Runtime |
|---------------|-------|---------|
| Health        | 1     | < 1s    |
| Version       | 1     | < 1s    |
| Models        | 2     | < 1s    |
| Show          | 3     | < 1s    |
| Process Status| 1     | 2-5s    |
| Chat          | 4     | 30-90s  |
| Generate      | 2     | 20-40s  |
| Embeddings    | 1     | 10-30s  |
| Error Handling| 3     | < 5s    |
| **Total**     | **18**| **2-5min** |

*Runtime varies based on backend availability and GPU queue*

## Resources

- [pytest Documentation](https://docs.pytest.org/)
- [requests Library](https://requests.readthedocs.io/)
- [Ollama API Documentation](https://github.com/ollama/ollama/blob/main/docs/api.md)
- [Test README](proxy/tests/README.md) - Detailed test documentation

