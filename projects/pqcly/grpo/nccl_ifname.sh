# Detect the pod's default-route interface and pin NCCL to it.
# Multi-homed pods make NCCL pick a non-routable NIC for its socket transport,
# which kills the cross-container weight-transfer rendezvous.
IF=$(python3 - <<'PY'
try:
    for line in open('/proc/net/route').read().splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == '00000000':  # default route
            print(parts[0]); break
except Exception:
    pass
PY
)
if [ -n "$IF" ]; then
  export NCCL_SOCKET_IFNAME="$IF"
  echo "[nccl] NCCL_SOCKET_IFNAME=$IF" >&2
else
  echo "[nccl] could not detect default-route interface" >&2
fi
export NCCL_DEBUG=INFO
