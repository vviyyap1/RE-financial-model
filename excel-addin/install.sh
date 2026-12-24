#!/bin/sh
# Adds the RE Financial Model add-in to Excel on this Mac. Run it again at any time.
#   ./excel-addin/install.sh            install
#   ./excel-addin/install.sh --remove   take it out again
set -e
cd "$(dirname "$0")/.."

certs=data/certs
cert=$certs/localhost.crt
wef="$HOME/Library/Containers/com.microsoft.Excel/Data/Documents/wef"
manifest="$wef/re-financial-model.xml"

if [ "$1" = "--remove" ]; then
  rm -f "$manifest"
  [ -f "$cert" ] && security remove-trusted-cert "$cert" || true
  rm -rf "$certs"
  echo "Removed. Quit and reopen Excel."
  exit 0
fi

if [ ! -d "$HOME/Library/Containers/com.microsoft.Excel" ]; then
  echo "Open Excel once on this Mac, then run this again." >&2
  exit 1
fi

echo "1/3 Building the panel"
(cd web && npm install --silent && npm run build >/dev/null)

echo "2/3 Checking the certificate"
# Excel only loads add-ins over HTTPS, so this Mac has to trust a certificate for localhost.
# It covers this computer only, can't sign other certificates, and its key stays in data/certs.
if ! openssl x509 -in "$cert" -noout -checkend 2592000 >/dev/null 2>&1; then
  [ -f "$cert" ] && security remove-trusted-cert "$cert" 2>/dev/null || true
  mkdir -p "$certs"
  chmod 700 "$certs"
  cat > "$certs/openssl.cnf" <<CONF
[req]
distinguished_name = name
x509_extensions = ext
prompt = no
[name]
CN = RE Financial Model (localhost)
[ext]
subjectAltName = DNS:localhost,IP:127.0.0.1
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature,keyEncipherment
extendedKeyUsage = serverAuth
CONF
  (umask 077 && openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 800 \
    -config "$certs/openssl.cnf" -keyout "$certs/localhost.key" -out "$cert" 2>/dev/null)
fi
if ! security verify-cert -c "$cert" -p ssl -s localhost >/dev/null 2>&1; then
  echo "    macOS will ask for your password, to trust this certificate."
  security add-trusted-cert -p ssl -r trustRoot -k "$HOME/Library/Keychains/login.keychain-db" "$cert"
fi

echo "3/3 Adding it to Excel"
mkdir -p "$wef"
cp excel-addin/manifest.xml "$manifest"

echo
echo "Done. Now:"
echo "  1. Restart the app: press Ctrl+C where it runs, then: uv run python main.py"
echo "  2. Save your work, then quit Excel (Cmd+Q) and open your deal's workbook."
echo "  3. On the Home tab, choose Deal chat. If it isn't there: Home > Add-ins > RE Financial Model."
echo "  4. Type the code it shows into the deal's chat in the browser, under Connect Excel."
