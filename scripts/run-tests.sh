#!/bin/bash
# Script to run proxy tests with pre-flight checks

set -e

PROXY_URL="${PROXY_URL:-http://localhost:8888}"
MAX_RETRIES=30
RETRY_DELAY=2

echo "Proxy Test Runner"
echo "================="
echo ""

# Check if we're in the venv or if pytest is available
if [ -f ".venv/bin/pytest" ]; then
    PYTEST=".venv/bin/pytest"
elif command -v pytest &> /dev/null; then
    PYTEST="pytest"
else
    echo "Error: pytest not found."
    echo "Install test dependencies with:"
    echo "  make test-install"
    exit 1
fi

# Check if proxy is responding
echo "Checking proxy availability at $PROXY_URL..."
RETRIES=0
while [ $RETRIES -lt $MAX_RETRIES ]; do
    if curl -sf "$PROXY_URL/healthz" > /dev/null 2>&1; then
        echo "✓ Proxy is responding"
        break
    fi
    RETRIES=$((RETRIES + 1))
    if [ $RETRIES -eq $MAX_RETRIES ]; then
        echo "✗ Proxy not responding after $MAX_RETRIES attempts"
        echo ""
        echo "Please ensure the proxy is running:"
        echo "  make up"
        echo ""
        echo "Check status:"
        echo "  make status"
        exit 1
    fi
    echo "  Waiting for proxy... (attempt $RETRIES/$MAX_RETRIES)"
    sleep $RETRY_DELAY
done

# Check backend status
echo ""
echo "Checking backend NIM status..."
if curl -sf "$PROXY_URL/api/ps" > /dev/null 2>&1; then
    echo "✓ Backend status endpoint responding"
    
    # Show which backends are running
    RUNNING=$(curl -s "$PROXY_URL/api/ps" | grep -o '"status":"running"' | wc -l)
    TOTAL=$(curl -s "$PROXY_URL/api/ps" | grep -o '"status":"' | wc -l)
    echo "  Backends running: $RUNNING/$TOTAL"
    
    if [ "$RUNNING" -eq 0 ]; then
        echo ""
        echo "⚠ Warning: No backends are running"
        echo "  LLM inference tests will likely fail"
        echo "  Give the backends more time to start, or check logs:"
        echo "    make logs"
        echo ""
    fi
else
    echo "✗ Could not check backend status"
fi

echo ""
echo "Running tests..."
echo ""

# Determine which directory we're in
if [ -d "tests" ]; then
    # Already in proxy directory
    TEST_PATH="tests/test_proxy.py"
elif [ -d "proxy/tests" ]; then
    # In project root, need to cd to proxy
    cd proxy
    TEST_PATH="tests/test_proxy.py"
else
    echo "Error: Could not find tests directory"
    exit 1
fi

# Re-check for pytest in case we changed directories
if [ -f ".venv/bin/pytest" ]; then
    PYTEST=".venv/bin/pytest"
elif command -v pytest &> /dev/null; then
    PYTEST="pytest"
else
    echo "Error: pytest not found."
    echo "Install test dependencies with:"
    echo "  make test-install"
    exit 1
fi

# Run pytest with any provided arguments
$PYTEST "$TEST_PATH" "$@"

echo ""
echo "✓ Tests complete!"

