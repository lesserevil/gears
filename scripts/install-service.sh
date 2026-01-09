#!/bin/bash
# Script to install Gears systemd service

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
SERVICE_FILE="$PROJECT_DIR/gears-proxy.service"
SYSTEMD_DIR="/etc/systemd/system"
INSTALLED_SERVICE="$SYSTEMD_DIR/gears-proxy.service"

echo "Installing Gears systemd service..."

# Check if running with sudo
if [ "$EUID" -ne 0 ]; then
    echo "Error: This script must be run with sudo"
    echo "Usage: sudo ./scripts/install-service.sh"
    exit 1
fi

# Check if service file exists
if [ ! -f "$SERVICE_FILE" ]; then
    echo "Error: Service file not found at $SERVICE_FILE"
    exit 1
fi

# Detect the real user (not root when using sudo)
REAL_USER="${SUDO_USER:-$(whoami)}"
REAL_GROUP=$(id -gn "$REAL_USER")

# Get the absolute project directory
ABS_PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd)"

echo "Configuration:"
echo "  Working Directory: $ABS_PROJECT_DIR"
echo "  User: $REAL_USER"
echo "  Group: $REAL_GROUP"
echo ""

# Copy and substitute placeholders in service file
echo "Creating service file at $INSTALLED_SERVICE..."
sed -e "s|{{WORKING_DIRECTORY}}|$ABS_PROJECT_DIR|g" \
    -e "s|{{USER}}|$REAL_USER|g" \
    -e "s|{{GROUP}}|$REAL_GROUP|g" \
    "$SERVICE_FILE" > "$INSTALLED_SERVICE"

# Reload systemd daemon
echo "Reloading systemd daemon..."
systemctl daemon-reload

# Enable the service
echo "Enabling Gears Proxy service..."
systemctl enable gears-proxy.service

echo ""
echo "✓ Service installed successfully!"
echo ""
echo "Next steps:"
echo "  1. Add your NGC_API_KEY (if needed):"
echo "     sudo systemctl edit gears-proxy"
echo ""
echo "     Add these lines in the editor:"
echo "     [Service]"
echo "     Environment=\"NGC_API_KEY=your_key_here\""
echo ""
echo "  2. Start the service:"
echo "     sudo systemctl start gears-proxy"
echo ""
echo "  3. Check status:"
echo "     sudo systemctl status gears-proxy"
echo ""
echo "  4. View logs:"
echo "     sudo journalctl -u gears-proxy -f"
echo ""

