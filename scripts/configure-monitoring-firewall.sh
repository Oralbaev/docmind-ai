#!/usr/bin/env bash
set -euo pipefail

subnet=172.30.12.0/24
gateway=172.30.12.1

network_ids=$(sudo docker network ls --filter driver=bridge --quiet)
if [[ -z $network_ids ]]; then
    echo "No Docker bridge networks found." >&2
    exit 1
fi
mapfile -t networks <<< "$network_ids"

format='{{range .IPAM.Config}}{{println .Subnet .Gateway (or (and $.Options (index $.Options "com.docker.network.bridge.name")) (printf "br-%.12s" $.Id))}}{{end}}'
bridge=$(sudo docker network inspect --format "$format" "${networks[@]}" |
    awk -v subnet="$subnet" -v gateway="$gateway" '$1 == subnet && $2 == gateway {print $3}')
if [[ ! $bridge =~ ^[a-zA-Z0-9_.-]{1,15}$ ]]; then
    echo "Expected one Docker bridge for $subnet with gateway $gateway." >&2
    exit 1
fi

sudo ufw allow in on "$bridge" from "$subnet" to "$gateway" port 9100 proto tcp \
    comment 'Lab12 Node Exporter monitoring'
