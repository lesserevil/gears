.PHONY: help login-ngc generate-config build pull up start down restart logs logs-proxy logs-fast logs-balanced logs-max status clean clean-cache clean-all install test-install test test-dirty test-verbose test-quick test-chat test-coverage health test-proxy ps

# Default target
.DEFAULT_GOAL := help

# Colors for output
BLUE := \033[0;34m
GREEN := \033[0;32m
YELLOW := \033[0;33m
NC := \033[0m # No Color

# Export PROXY_HOST so it's available to scripts
export PROXY_HOST

help: ## Show this help message
	@echo "$(BLUE)SPARK4OMOC - DGX Spark Multi-Gear LLM Proxy$(NC)"
	@echo ""
	@echo "$(GREEN)Available targets:$(NC)"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "Configuration:"
	@echo "  PROXY_HOST  Set bind IP for proxy (default: 0.0.0.0 if unset). Usage: make up PROXY_HOST=127.0.0.1"
	@echo ""

login-ngc: ## Login to NVIDIA NGC Container Registry
	@./scripts/login-ngc.sh

generate-config: ## Generate docker-compose.yml from gears.yml
	@echo "$(BLUE)Generating docker-compose.yml from gears.yml...$(NC)"
	@./scripts/generate_config.py

build: generate-config ## Build the proxy Docker image
	@echo "$(BLUE)Building proxy image...$(NC)"
	@docker compose build proxy

pull: generate-config ## Pull all NIM images from NGC
	@echo "$(BLUE)Pulling NIM images from NGC...$(NC)"
	@docker compose pull

up: generate-config ## Start all services in detached mode (rebuilds proxy if changed)
	@if [ -z "$$NGC_API_KEY" ]; then \
		echo "$(YELLOW)⚠ Warning: NGC_API_KEY not set!$(NC)"; \
		echo "  NIM containers will fail to start without it."; \
		echo "  Set it with: export NGC_API_KEY=your_key_here"; \
		echo ""; \
	fi
	@echo "$(BLUE)Preparing NIM cache directories...$(NC)"
	@# Directories are created by generate-config
	@chmod -R 777 .nim-cache 2>/dev/null || echo "$(YELLOW)Note: Could not set cache permissions (may already be owned by Docker). If NIMs fail to start, run: sudo rm -rf .nim-cache && make up$(NC)"
	@echo "$(BLUE)Starting all services...$(NC)"
	@docker compose up -d --build
	@echo "$(GREEN)DGX Spark 3 gears are starting up.$(NC)"
	@echo "Proxy will be available on http://$${PROXY_HOST:-localhost}:8888"
	@MODELS=$$(grep "alias:" gears.yml | grep -v "^[[:space:]]*#" | awk '{print $$2}' | tr '\n' ' '); \
	echo "Model names: $$MODELS"

start: generate-config ## Start all services without rebuilding
	@echo "$(BLUE)Starting all services...$(NC)"
	@docker compose up -d
	@echo "$(GREEN)DGX Spark 3 gears are starting up.$(NC)"
	@echo "Proxy will be available on http://$${PROXY_HOST:-localhost}:8888"
	@MODELS=$$(grep "alias:" gears.yml | grep -v "^[[:space:]]*#" | awk '{print $$2}' | tr '\n' ' '); \
	echo "Model names: $$MODELS"

down: ## Stop all services
	@echo "$(BLUE)Stopping all services...$(NC)"
	@docker compose down

restart: down up ## Restart all services

logs: ## Tail logs from all services
	@docker compose logs -f

logs-proxy: ## Tail logs from proxy service only
	@docker compose logs -f proxy

logs-fast: ## Tail logs from fast gear
	@docker compose logs -f fast-nim

logs-balanced: ## Tail logs from balanced gear
	@docker compose logs -f balanced-nim

logs-max: ## Tail logs from max gear
	@docker compose logs -f max-nim

status: ## Show status of all services
	@docker compose ps

clean: down ## Stop services and remove containers and networks (preserves cache)
	@echo "$(BLUE)Cleaning up containers and networks...$(NC)"
	@docker compose down
	@echo "$(GREEN)Cleanup complete.$(NC)"

clean-cache: ## Remove NIM model cache (forces model re-download)
	@echo "$(BLUE)Removing NIM model caches...$(NC)"
	@if [ -w .nim-cache ] 2>/dev/null; then \
		rm -rf .nim-cache; \
	else \
		echo "$(YELLOW)Cache is owned by root. Running with sudo...$(NC)"; \
		sudo rm -rf .nim-cache; \
	fi
	@echo "$(GREEN)Cache removed. Models will be re-downloaded on next startup.$(NC)"

clean-all: down ## Stop services and remove containers, networks, volumes, and images
	@echo "$(BLUE)Removing all containers, networks, volumes, and images...$(NC)"
	@docker compose down -v --rmi all
	@echo "$(GREEN)Full cleanup complete.$(NC)"

install: login-ngc pull build up ## Complete installation: login to NGC, pull images, build proxy, and start services
	@echo "$(GREEN)Installation complete!$(NC)"
	@echo "Proxy is available at http://localhost:8888"

dev-build: ## Rebuild proxy without cache and restart
	@echo "$(BLUE)Rebuilding proxy (no cache)...$(NC)"
	@docker compose build --no-cache proxy
	@docker compose up -d proxy

health: ## Check proxy and backend health status
	@echo "$(BLUE)Checking proxy health...$(NC)"
	@if curl -sf http://localhost:8888/healthz > /dev/null 2>&1; then \
		echo "$(GREEN)✓ Proxy: Running$(NC)"; \
		echo ""; \
		echo "$(BLUE)Checking backend NIMs...$(NC)"; \
		curl -s http://localhost:8888/api/ps | python3 -c 'import sys, json; data = json.load(sys.stdin); [print("  {:<20} {} {:<10} ({})".format(m["name"], "✓" if m["status"] == "running" else "✗", m["status"].title(), m["size"])) for m in data.get("models", [])]'; \
		echo ""; \
		RUNNING=$$(curl -s http://localhost:8888/api/ps | grep -o '"status":"running"' | wc -l); \
		TOTAL=$$(curl -s http://localhost:8888/api/ps | grep -o '"status":"' | wc -l); \
		if [ "$$RUNNING" -eq "$$TOTAL" ]; then \
			echo "$(GREEN)✓ All backends ready ($$RUNNING/$$TOTAL)$(NC)"; \
		else \
			echo "$(YELLOW)⚠ Backends ready: $$RUNNING/$$TOTAL$(NC)"; \
		fi; \
	else \
		echo "$(YELLOW)✗ Proxy: Not responding$(NC)"; \
		echo "  Start services with: make up"; \
	fi

test-proxy: ## Test proxy health endpoint
	@echo "$(BLUE)Testing proxy health endpoint...$(NC)"
	@curl -f http://localhost:8888/healthz || echo "$(YELLOW)Proxy not responding (is it running?)$(NC)"

test-install: ## Install test dependencies (using uv)
	@echo "$(BLUE)Installing test dependencies with uv...$(NC)"
	@if ! command -v uv >/dev/null 2>&1; then \
		echo "$(YELLOW)uv not found. Install it with: pip install --user uv$(NC)"; \
		exit 1; \
	fi
	@if [ ! -d proxy/.venv ]; then \
		cd proxy && uv venv; \
	fi
	@cd proxy && uv pip install --python .venv/bin/python -r tests/requirements.txt
	@echo "$(GREEN)Test dependencies installed.$(NC)"

test-dirty: test-install ## Run tests assuming services are already running
	@cd proxy && bash ../scripts/run-tests.sh -v

test: down up ## Full test: restart services, wait for readiness, then run tests
	@echo "$(BLUE)Waiting for proxy to be ready...$(NC)"
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12; do \
		if curl -sf http://localhost:8888/healthz > /dev/null 2>&1; then \
			echo "$(GREEN)✓ Proxy is ready$(NC)"; \
			break; \
		fi; \
		if [ $$i -eq 12 ]; then \
			echo "$(YELLOW)⚠ Proxy not responding after 60s$(NC)"; \
			exit 1; \
		fi; \
		echo "  Waiting for proxy... ($$i/12)"; \
		sleep 5; \
	done
	@echo "$(BLUE)Waiting for backend NIMs to be ready...$(NC)"
	@EXPECTED_GEARS=$$(grep "name:" gears.yml | grep -v "#" | wc -l); \
	echo "  Expecting $$EXPECTED_GEARS gears to be ready..."; \
	for i in $$(seq 1 60); do \
		RUNNING=$$(curl -sf http://localhost:8888/api/ps 2>/dev/null | grep -o '"status":"running"' | wc -l || echo 0); \
		echo "  Backends running: $$RUNNING/$$EXPECTED_GEARS (attempt $$i/60)"; \
		if [ "$$RUNNING" -ge "$$EXPECTED_GEARS" ]; then \
			echo "$(GREEN)✓ All backends are ready$(NC)"; \
			break; \
		fi; \
		if [ $$i -eq 60 ]; then \
			echo "$(YELLOW)⚠ Not all backends ready after 600s, running tests anyway...$(NC)"; \
			break; \
		fi; \
		sleep 10; \
	done
	@$(MAKE) test-dirty

test-verbose: test-install ## Run tests with detailed output (assumes services running)
	@echo "$(BLUE)Running proxy tests (verbose)...$(NC)"
	@cd proxy && .venv/bin/pytest tests/test_proxy.py -vv -s

test-quick: test-install ## Run quick tests (no LLM inference, assumes services running)
	@echo "$(BLUE)Running quick tests...$(NC)"
	@cd proxy && .venv/bin/pytest tests/test_proxy.py::TestHealthEndpoint -v
	@cd proxy && .venv/bin/pytest tests/test_proxy.py::TestVersionEndpoint -v
	@cd proxy && .venv/bin/pytest tests/test_proxy.py::TestModelsEndpoint -v
	@cd proxy && .venv/bin/pytest tests/test_proxy.py::TestShowEndpoint -v
	@cd proxy && .venv/bin/pytest tests/test_proxy.py::TestProcessStatusEndpoint -v
	@echo "$(GREEN)Quick tests complete.$(NC)"

test-chat: test-install ## Run chat endpoint tests only (assumes services running)
	@echo "$(BLUE)Running chat tests...$(NC)"
	@cd proxy && .venv/bin/pytest tests/test_proxy.py::TestChatEndpoint -v

test-coverage: test-install ## Run tests with coverage report (assumes services running)
	@echo "$(BLUE)Running tests with coverage...$(NC)"
	@cd proxy && .venv/bin/pytest tests/test_proxy.py --cov=. --cov-report=html --cov-report=term
	@echo "$(GREEN)Coverage report generated in proxy/htmlcov/index.html$(NC)"

ps: status ## Alias for status

