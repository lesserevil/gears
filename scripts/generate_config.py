#!/usr/bin/env python3
import yaml
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
GEARS_FILE = os.path.join(REPO_ROOT, "gears.yml")
COMPOSE_FILE = os.path.join(REPO_ROOT, "docker-compose.yml")

def main():
    if not os.path.exists(GEARS_FILE):
        print(f"Error: {GEARS_FILE} not found.")
        exit(1)

    with open(GEARS_FILE, 'r') as f:
        config = yaml.safe_load(f)

    gears = config.get("gears", [])

    services = {}
    proxy_env = {}
    proxy_depends_on = []
    volumes = {}
    
    # Common environment configuration
    # Note: We are embedding these into the generated file, but they will still read from shell env at runtime
    
    for gear in gears:
        if "image" not in gear:
            continue

        gear_name = gear["name"]
        service_name = f"{gear_name}-nim" # Naming convention: {name}-nim, e.g. fast-nim. Or stick to old names?
        # The old names were irregular: fast-llama3-8b, balanced-nemotron-nano9b, max-qwen3-32b
        # To make this truly data driven, we should probably standardize the service names.
        # Let's use {name}-{sanitized_model_suffix} or just {name}-nim. 
        # For backward compatibility with "logs-fast" make targets etc, the user might expect specific names,
        # but the makefile logs targets are hardcoded too. I will be updating the makefile so I can standardize names now.
        # Let's use a clean name: gear-{name} or just {name}-service.
        # However, to avoid conflict with "gear-fast" which is the ALIAS in the proxy, let's use:
        # service name: {name}-nim
        
        # Actually, looking at the old file:
        # fast-llama3-8b
        # balanced-nemotron-nano9b
        # max-qwen3-32b
        
        # For least surprise, let's just use "{name}-nim" as the service name.
        service_name = f"{gear['name']}-nim"
        
        # Derive cache path from model_id
        model_id = gear["model_id"]
        # Use the model_id as the cache key, but sanitize slightly if needed.
        # However, typically simple mapping to directory structure is fine.
        # e.g. meta/llama-3.1-8b -> meta/llama-3.1-8b
        # We need to make sure the target directory exists on host.
        
        # Determine host cache root
        # We'll use .nim-cache relative to repo root by default, or env var if we could (but script runs at build time)
        # We'll assume typical usage.
        
        nim_cache_root = os.path.join(REPO_ROOT, ".nim-cache")
        cache_subdir = model_id # Use full model ID (including org) as subdir
        host_cache_path = os.path.join(nim_cache_root, cache_subdir)
        
        # Create directory with permissions
        try:
            os.makedirs(host_cache_path, exist_ok=True)
            # We try to set permissions to 777 to avoid docker mapping issues, 
            # mirroring what the Makefile did.
            os.chmod(host_cache_path, 0o777)
            
            # Use os.walk to fix subdirectories key permissions if they exist?
            # For now just the leaf dir is probably enough as a starting point,
            # but usually we want the whole tree from root.
            # Let's simple ensure the leaf dir is 777.
        except Exception as e:
            print(f"Warning: Could not create/chmod cache directory {host_cache_path}: {e}")

        # Build the service definition
        service_def = {
            "image": gear["image"],
            "restart": "unless-stopped",
            "deploy": {
                "resources": {
                    "reservations": {
                        "devices": [
                            {"capabilities": ["gpu"]}
                        ]
                    }
                }
            },
            "environment": {
                "NGC_API_KEY": "${NGC_API_KEY}",
                "NIM_MAX_MODEL_LEN": "${NIM_MAX_MODEL_LEN:-16384}" # Default fallback
            },
            "volumes": [
                 # IMPORTANT: We use the constructed path. 
                 # In docker-compose, we can use the environment variable for the root, 
                 # but we must append the model_id.
                 f"${{NIM_CACHE_DIR:-./.nim-cache}}/{model_id}:/opt/nim/.cache"
            ],
            "networks": [
                "ai-gears-net"
            ]
        }
        
        # Add custom env vars
        if "env" in gear:
            for k, v in gear["env"].items():
                service_def["environment"][k] = v

        services[service_name] = service_def
        
        # Update proxy dependencies
        proxy_depends_on.append(service_name)
        
        # Update proxy environment
        # The proxy expects: 
        # {GEAR_UPPER}_BASE_URL
        # {GEAR_UPPER}_MODEL_ID
        # This seems hardcoded to specific gears in main.py.
        # Wait, I am also refactoring main.py.
        # So I don't need to generate these specific env vars if main.py reads gears.yml.
        # BUT, main.py needs to know where the services are (hostnames).
        # If main.py reads gears.yml, it can derive the hostname IF we follow a convention.
        # Convention: The hostname is the service name.
        # So if gears.yml says name="fast", usage in docker-compose service name is "fast-nim".
        # Then main.py can construct "http://fast-nim:8000".
        # 
        # So, I need to make sure main.py has access to gears.yml.
        # I will mount gears.yml into the proxy.
        pass

    # Proxy Service
    services["proxy"] = {
        "build": {
            "context": "./proxy"
        },
        "restart": "unless-stopped",
        "ports": [
            f"{os.getenv('PROXY_HOST', '') + ':' if os.getenv('PROXY_HOST') else ''}8888:8000"
        ],
        "depends_on": proxy_depends_on,
        "networks": [
            "ai-gears-net"
        ],
        "volumes": [
             "./gears.yml:/app/gears.yml:ro" # Mount the config
        ]
    }

    compose_config = {
        "version": "3.9",
        "services": services,
        "networks": {
            "ai-gears-net": {
                "driver": "bridge"
            }
        }
    }

    with open(COMPOSE_FILE, 'w') as f:
        # Add a warning comment at the top
        f.write("# This file is auto-generated by scripts/generate_config.py\n")
        f.write("# Do not edit this file directly. Edit gears.yml instead.\n")
        yaml.dump(compose_config, f, sort_keys=False)

    print(f"Successfully generated {COMPOSE_FILE}")

if __name__ == "__main__":
    main()
