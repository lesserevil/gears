# Systemd Service for spark4omoc

This document explains how to set up and use the systemd service for automatic startup of the DGX Spark 3-Gears LLM Proxy.

## Installation

### 1. Install the Service

Run the installation script with sudo:

```bash
sudo ./scripts/install-service.sh
```

This will:
- Detect the current user and project directory
- Create the service file at `/etc/systemd/system/` with proper paths and ownership
- Reload the systemd daemon
- Enable the service to start at boot

**Note:** The script automatically configures:
- `WorkingDirectory` - Set to the absolute path of the project directory
- `User` - Set to the user who ran sudo (not root)
- `Group` - Set to the primary group of that user

### 2. Configure Environment Variables

#### Add NGC API Key (if needed)

If your NIM containers require an NGC API key:

```bash
sudo systemctl edit spark4omoc
```

This opens an editor. Add the following lines:

```ini
[Service]
Environment="NGC_API_KEY=your_actual_api_key_here"
```

#### Use Podman Instead of Docker (optional)

To use Podman instead of Docker:

```bash
sudo systemctl edit spark4omoc
```

Add:

```ini
[Service]
Environment="CONTAINER_RUNTIME=podman"
```

**Note:** The service defaults to `docker`. Both Docker and Podman are supported.

Save and exit the editor.

### 3. Start the Service

```bash
sudo systemctl start spark4omoc
```

## Service Management

### Check Service Status

```bash
sudo systemctl status spark4omoc
```

### View Logs

```bash
# Follow logs in real-time
sudo journalctl -u spark4omoc -f

# View last 100 lines
sudo journalctl -u spark4omoc -n 100

# View logs since boot
sudo journalctl -u spark4omoc -b
```

### Stop the Service

```bash
sudo systemctl stop spark4omoc
```

### Restart the Service

```bash
sudo systemctl restart spark4omoc
```

### Disable Auto-start at Boot

```bash
sudo systemctl disable spark4omoc
```

### Re-enable Auto-start at Boot

```bash
sudo systemctl enable spark4omoc
```

## Uninstallation

To remove the service:

```bash
# Stop and disable the service
sudo systemctl stop spark4omoc
sudo systemctl disable spark4omoc

# Remove the service file
sudo rm /etc/systemd/system/spark4omoc.service

# Remove any custom overrides
sudo rm -rf /etc/systemd/system/spark4omoc.service.d/

# Reload systemd
sudo systemctl daemon-reload
```

## Troubleshooting

### Service fails to start

1. Check the logs:
   ```bash
   sudo journalctl -u spark4omoc -n 50
   ```

2. Verify container runtime is running:
   ```bash
   # For Docker
   sudo systemctl status docker
   
   # For Podman
   systemctl --user status podman.socket
   ```

3. Check if user has proper permissions:
   ```bash
   # For Docker
   groups shedwards | grep docker
   
   # For Podman (rootless)
   podman info
   ```

### Add user to Docker group (if using Docker)

```bash
sudo usermod -aG docker shedwards
```

Then log out and log back in for the change to take effect.

### Check Compose works manually

```bash
cd /home/shedwards/src/spark4omoc

# With Docker
docker compose up -d
docker compose ps
docker compose down

# With Podman
podman compose up -d
podman compose ps
podman compose down
```

### View Compose logs directly

```bash
cd /home/shedwards/src/spark4omoc

# With Docker
docker compose logs -f

# With Podman
podman compose logs -f
```

## Configuration

The service file is located at:
- Source (template): `spark4omoc.service` (in project root)
- Installed: `/etc/systemd/system/spark4omoc.service`
- Overrides: `/etc/systemd/system/spark4omoc.service.d/override.conf` (created by `systemctl edit`)

**Note:** The source service file contains placeholders (`{{WORKING_DIRECTORY}}`, `{{USER}}`, `{{GROUP}}`) that are automatically replaced during installation.

### Key Configuration Options

To add additional environment variables or modify settings:

```bash
sudo systemctl edit spark4omoc
```

Example customizations:

```ini
[Service]
# NGC API Key
Environment="NGC_API_KEY=nvapi-xxxxxxxxxxxxx"

# Container runtime (docker or podman)
Environment="CONTAINER_RUNTIME=podman"

# Custom Docker Compose file
Environment="COMPOSE_FILE=docker-compose.yml:docker-compose.override.yml"

# Increase startup timeout
TimeoutStartSec=300

# Custom restart behavior
RestartSec=30s
```

## Service Details

- **Service Name**: `spark4omoc`
- **Type**: `oneshot` with `RemainAfterExit=yes`
- **User**: Auto-detected from `$SUDO_USER` during installation
- **Working Directory**: Auto-detected from project location during installation
- **Container Runtime**: Configurable via `CONTAINER_RUNTIME` (defaults to `docker`)
- **Dependencies**: `docker.service` or `podman.service`, `network-online.target`
- **Ports**: 8888 (proxy)

## Container Runtime Support

The service supports both Docker and Podman:

### Docker (default)

```bash
# Service uses docker by default
sudo systemctl start spark4omoc
```

Requirements:
- Docker Engine installed
- User in `docker` group: `sudo usermod -aG docker shedwards`
- NVIDIA Container Toolkit configured

### Podman

```bash
# Configure to use Podman
sudo systemctl edit spark4omoc
# Add: Environment="CONTAINER_RUNTIME=podman"

sudo systemctl start spark4omoc
```

Requirements:
- Podman installed with compose support
- NVIDIA Container Toolkit with CDI support
- For rootless: `podman machine` or proper subuid/subgid configuration

**Note:** Podman 4.0+ includes native `podman compose` support. For older versions, install `podman-compose`.

## Notes

- The service uses `docker compose` or `podman compose` (Compose V2 format). If you have the older `docker-compose` (V1), you may need to edit the service file.
- The service will automatically restart on failure with a 10-second delay.
- All containers use `restart: unless-stopped` policy in docker-compose.yml, so they'll survive daemon restarts.
- GPU resources are managed by the container runtime and NVIDIA Container Toolkit.
- The service waits for the container runtime to be ready before starting (via `${CONTAINER_RUNTIME} info` check).

