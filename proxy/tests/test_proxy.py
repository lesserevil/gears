"""
Tests for the DGX Spark 3-Gears Proxy API endpoints.

Run with: pytest tests/test_proxy.py -v
Or use: make test
"""

import json
import os

import pytest
import requests

# Get proxy URL from environment or use default
PROXY_URL = os.getenv("PROXY_URL", "http://localhost:8888")


class TestHealthEndpoint:
    """Tests for the health check endpoint."""

    def test_healthz(self):
        """Test the /healthz endpoint."""
        response = requests.get(f"{PROXY_URL}/healthz")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"


class TestVersionEndpoint:
    """Tests for the version endpoint."""

    def test_version(self):
        """Test the /api/version endpoint."""
        response = requests.get(f"{PROXY_URL}/api/version")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert "proxy_name" in data
        assert "capabilities" in data
        assert data["proxy_name"] == "DGX Spark 3-Gears Proxy"
        # Check that expected capabilities are present
        expected_capabilities = [
            "chat",
            "generate",
            "embeddings",
            "streaming",
            "models",
            "show",
            "ps",
        ]
        for cap in expected_capabilities:
            assert cap in data["capabilities"]


class TestModelsEndpoint:
    """Tests for the models listing endpoint."""

    def test_api_models(self):
        """Test the /api/models endpoint."""
        response = requests.get(f"{PROXY_URL}/api/models")
        assert response.status_code == 200
        data = response.json()
        assert "models" in data
        assert len(data["models"]) > 0

        # Check that gears are present
        model_names = [model["name"] for model in data["models"]]
        # Ensure at least one gear is returned
        assert len(model_names) > 0

        # Validate model structure
        for model in data["models"]:
            assert "name" in model
            assert "model" in model
            assert "modified_at" in model
            assert "details" in model

    def test_api_tags(self):
        """Test the /api/tags endpoint (alias for /api/models)."""
        response = requests.get(f"{PROXY_URL}/api/tags")
        assert response.status_code == 200
        data = response.json()
        assert "models" in data
        assert len(data["models"]) > 0



# Helper to get the first available gear for generic tests
def get_first_gear():
    response = requests.get(f"{PROXY_URL}/api/models")
    if response.status_code == 200:
        data = response.json()
        if data.get("models"):
            return data["models"][0]["name"]
    return "gear-fast" # Fallback if fetch fails, though check usually happens before

class TestShowEndpoint:
    """Tests for the model details endpoint."""

    def test_show_generic(self):
        """Test the /api/show endpoint for dynamically found gears."""
        # Fetch available gears first
        response = requests.get(f"{PROXY_URL}/api/models")
        assert response.status_code == 200
        data = response.json()
        assert len(data["models"]) > 0
        gears = [m["name"] for m in data["models"]]

        for gear in gears:
            response = requests.post(
                f"{PROXY_URL}/api/show", json={"name": gear}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["model_info"]["gear"] == gear


class TestProcessStatusEndpoint:
    """Tests for the process status endpoint."""

    def test_api_ps(self):
        """Test the /api/ps endpoint."""
        response = requests.get(f"{PROXY_URL}/api/ps")
        assert response.status_code == 200
        data = response.json()
        assert "models" in data
        assert len(data["models"]) >= 1

        # Check that returned models match what api/models says
        # (Consistency check)
        models_resp = requests.get(f"{PROXY_URL}/api/models")
        expected_models = [m["name"] for m in models_resp.json()["models"]]
        
        ps_models = [m["name"] for m in data["models"]]
        for m in expected_models:
            assert m in ps_models

        # Validate process info structure
        for model in data["models"]:
            assert "name" in model
            assert "model" in model
            assert "size" in model
            assert "status" in model
            assert "base_url" in model
            assert model["status"] in ["running", "stopped"]


class TestChatEndpoint:
    """Tests for the chat completion endpoint."""

    def test_chat_generic_gear(self):
        """Test the /api/chat endpoint with a valid gear."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/api/chat",
            json={
                "model": gear,
                "messages": [{"role": "user", "content": "Say 'test' and nothing else"}],
                "stream": False,
            },
            timeout=60,
        )
        assert response.status_code == 200
        data = response.json()
        assert "model" in data
        assert "message" in data
        assert "role" in data["message"]
        assert "content" in data["message"]
        assert data["message"]["role"] == "assistant"
        assert len(data["message"]["content"]) > 0
        assert "done" in data
        assert data["done"] is True

    def test_chat_with_options(self):
        """Test the /api/chat endpoint with custom options."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/api/chat",
            json={
                "model": gear,
                "messages": [{"role": "user", "content": "Hi"}],
                "stream": False,
                "options": {"temperature": 0.5, "top_p": 0.9, "max_tokens": 50},
            },
            timeout=60,
        )
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert len(data["message"]["content"]) > 0

    def test_chat_streaming(self):
        """Test the /api/chat endpoint with streaming enabled."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/api/chat",
            json={
                "model": gear,
                "messages": [{"role": "user", "content": "Count to 3"}],
                "stream": True,
            },
            timeout=60,
            stream=True,
        )
        assert response.status_code == 200

        # Parse streaming response
        chunks = []
        for line in response.iter_lines():
            if line:
                try:
                    chunk = json.loads(line.decode("utf-8"))
                    chunks.append(chunk)
                    # Validate chunk structure
                    assert "model" in chunk
                    assert "message" in chunk
                    assert "done" in chunk
                except json.JSONDecodeError:
                    pass  # Skip non-JSON lines

        # Should have received multiple chunks
        assert len(chunks) > 0
        # Last chunk should be done
        if chunks:
            assert chunks[-1]["done"] is True

    def test_chat_multiple_gears(self):
        """Test that available gears can handle chat requests."""
        # Dynamically fetch available models
        ps_response = requests.get(f"{PROXY_URL}/api/ps")
        assert ps_response.status_code == 200
        models_data = ps_response.json()
        
        gears = [m["name"] for m in models_data["models"]]
        
        for gear in gears:
            response = requests.post(
                f"{PROXY_URL}/api/chat",
                json={
                    "model": gear,
                    "messages": [{"role": "user", "content": "Hi"}],
                    "stream": False,
                },
                timeout=60,
            )
            assert response.status_code == 200, f"Failed for {gear}"
            data = response.json()
            assert "message" in data
            assert len(data["message"]["content"]) > 0


class TestGenerateEndpoint:
    """Tests for the text generation endpoint."""

    def test_generate_generic_gear(self):
        """Test the /api/generate endpoint with a valid gear."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/api/generate",
            json={"model": gear, "prompt": "Once upon a time", "stream": False},
            timeout=60,
        )
        assert response.status_code == 200
        data = response.json()
        assert "model" in data
        assert "response" in data
        assert len(data["response"]) > 0
        assert "done" in data
        assert data["done"] is True

    def test_generate_with_options(self):
        """Test the /api/generate endpoint with custom options."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/api/generate",
            json={
                "model": gear,
                "prompt": "Hello",
                "stream": False,
                "options": {"temperature": 0.7, "max_tokens": 50},
            },
            timeout=60,
        )
        assert response.status_code == 200
        data = response.json()
        assert "response" in data
        assert len(data["response"]) > 0


class TestEmbeddingsEndpoint:
    """Tests for the embeddings endpoint."""

    def test_embeddings_generic_gear(self):
        """Test the /api/embeddings endpoint with a valid gear."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/api/embeddings",
            json={"model": gear, "prompt": "Hello world"},
            timeout=60,
        )
        # Embeddings may not be supported by all NIMs
        # We accept either success or a 502/specific error
        if response.status_code == 200:
            data = response.json()
            assert "embedding" in data
            assert isinstance(data["embedding"], list)
            assert len(data["embedding"]) > 0
            # Embeddings should be floats
            assert all(isinstance(x, (int, float)) for x in data["embedding"])
        else:
            # If not supported, should get appropriate error
            assert response.status_code in [502, 500, 404]


class TestErrorHandling:
    """Tests for error handling and edge cases."""

    def test_invalid_model_chat(self):
        """Test chat with an invalid model name."""
        # Should still work due to fallback routing
        response = requests.post(
            f"{PROXY_URL}/api/chat",
            json={
                "model": "invalid-model",
                "messages": [{"role": "user", "content": "Hi"}],
                "stream": False,
            },
            timeout=60,
        )
        # Due to heuristic routing, this should route to a default gear
        # and might succeed or fail depending on backend availability
        # 404 is also valid if backend rejects the unknown model name
        assert response.status_code in [200, 500, 502, 404]

    def test_missing_required_fields_chat(self):
        """Test chat endpoint with missing required fields."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/api/chat",
            json={"model": gear},
            timeout=10,
        )
        # Should return 422 for validation error
        assert response.status_code == 422

    def test_missing_required_fields_show(self):
        """Test show endpoint with missing required fields."""
        response = requests.post(f"{PROXY_URL}/api/show", json={}, timeout=10)
        # Should return 422 for validation error
        assert response.status_code == 422

# ... existing code ...

class TestOpenAIEndpoints:
    """Tests for OpenAI-compatible endpoints."""

    def test_v1_models(self):
        """Test the /v1/models endpoint."""
        response = requests.get(f"{PROXY_URL}/v1/models")
        assert response.status_code == 200
        data = response.json()
        assert data["object"] == "list"
        assert len(data["data"]) > 0
        
        # We don't check for specific IDs since it's dynamic
        ids = [m["id"] for m in data["data"]]
        assert len(ids) > 0

    def test_v1_chat_completions(self):
        """Test the /v1/chat/completions endpoint."""
        gear = get_first_gear()
        response = requests.post(
            f"{PROXY_URL}/v1/chat/completions",
            json={
                "model": gear,
                "messages": [{"role": "user", "content": "Hello"}],
                "stream": False
            },
            timeout=60
        )
        assert response.status_code == 200
        data = response.json()
        assert "choices" in data or "id" in data # Simple check for OpenAI-like response structure

    def test_v1_embeddings(self):
        """Test the /v1/embeddings endpoint."""
        gear = get_first_gear()
        # Depending on if local NIMs support it. 
        # If not, we expect 502/500, but structured error.
        response = requests.post(
            f"{PROXY_URL}/v1/embeddings",
            json={
                "model": gear,
                "input": "test embedding"
            },
            timeout=60
        )
        # Accept success or graceful failure
        assert response.status_code in [200, 502, 500, 404]
        if response.status_code == 200:
             data = response.json()
             assert "data" in data
             assert len(data["data"]) > 0

if __name__ == "__main__":
    # Allow running tests directly
    pytest.main([__file__, "-v"])

