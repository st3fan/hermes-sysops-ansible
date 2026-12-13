#!/bin/sh
# Run from the repository root against an expendable VM with a verified SSH key.
# The VM will trust a new local certificate. Destroy it after testing.
set -eu
case "${1:-}" in
    atlas|boreal|cirrus) ;;
    *) echo "Usage: sh tests/setup_gateway_lab.sh atlas|boreal|cirrus observer@lab-guest" >&2; exit 1 ;;
esac
case "${2:-}" in
    observer@?*) ;;
    *) echo "Use the observer SSH account on a fresh disposable VM" >&2; exit 1 ;;
esac
ssh "$2" 'test ! -e /usr/local/share/ca-certificates/sysops-fixture.crt &&
    test "$(systemctl show -p UnitFileState --value hermes-sysops)" = disabled &&
    test "$(systemctl show -p ActiveState --value hermes-sysops)" = inactive'
ssh "$2" 'cat > fleet_model.py' < tests/fleet_model.py
ssh "$2" 'cat > gateway_fixture.py' < tests/gateway_fixture.py
ssh "$2" 'sudo install -m 0644 /dev/stdin /etc/hermes-sysops/probe.py' < tests/service_diagnostics.py
ssh "$2" "sh -se -- $1" <<'LAB'
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y python3-aiohttp
openssl req -x509 -nodes -newkey rsa:2048 -keyout fixture.key -out fixture.crt \
    -days 2 -subj /CN=localhost -addext subjectAltName=IP:127.0.0.1
sudo install -m 0644 fixture.crt /usr/local/share/ca-certificates/sysops-fixture.crt
sudo update-ca-certificates
sudo mkdir -p /etc/systemd/system/hermes-sysops.service.d
sudo tee /etc/systemd/system/hermes-sysops.service.d/lab.conf >/dev/null <<'DROPIN'
[Service]
IPAddressDeny=any
IPAddressAllow=localhost
Environment=SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ExecStartPre=/usr/bin/python3 -I /etc/hermes-sysops/probe.py
DROPIN
sudo tee /etc/systemd/system/sysops-fixture.service >/dev/null <<UNIT
[Unit]
Before=hermes-sysops.service
[Service]
User=observer
WorkingDirectory=/home/observer
ExecStart=/usr/bin/python3 /home/observer/gateway_fixture.py $1
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now sysops-fixture
sleep 1
LAB
ssh "$2" 'SYSOPS_TEST_BASE=https://127.0.0.1:18443/v1 SYSOPS_TEST_MODEL=example-model python3 -' < tests/litellm_errors.py
ssh "$2" 'python3 -' <<'PY'
import json
import urllib.error
import urllib.request
for source, status in (("proxy", 502), ("upstream", 503)):
    url = "https://127.0.0.1:18443/failure/" + source
    try:
        urllib.request.urlopen(urllib.request.Request(
            url, headers={"Authorization": "Bearer synthetic-test"}), timeout=5)
        raise RuntimeError("Expected an error response")
    except urllib.error.HTTPError as error:
        assert error.code == status
        assert json.load(error) == {"error": {"message": "Service unavailable"}}
        print(source, "fixture passed")
PY
