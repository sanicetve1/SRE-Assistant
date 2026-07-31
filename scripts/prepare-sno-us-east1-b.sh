#!/usr/bin/env bash
# Prepare (but do not provision) a fresh OpenShift SNO installation on GCP.
# Target: us-east1-b, n2-standard-8
#
# Run this script inside WSL. It intentionally stops before `create cluster`,
# because that command creates billable GCP resources.

set -euo pipefail

OCP_HOME="${HOME}/ocp-sno"
SOURCE_CONFIG="${OCP_HOME}/install-config.sno.final.yaml"
INSTALL_DIR="${OCP_HOME}/sno-install-us-east1-b"
INSTALLER_BIN="${OCP_HOME}/bin/openshift-install"
GCP_CREDENTIALS="${OCP_HOME}/credentials/ocp-installer.json"

for required_file in "$SOURCE_CONFIG" "$INSTALLER_BIN" "$GCP_CREDENTIALS"; do
  if [[ ! -f "$required_file" ]]; then
    echo "Required file not found: $required_file" >&2
    exit 1
  fi
done

if [[ -e "$INSTALL_DIR" ]]; then
  echo "Refusing to overwrite existing directory: $INSTALL_DIR" >&2
  echo "Choose a new directory or review/remove it manually first." >&2
  exit 1
fi

mkdir -m 700 "$INSTALL_DIR"
cp "$SOURCE_CONFIG" "$INSTALL_DIR/install-config.yaml"
chmod 600 "$INSTALL_DIR/install-config.yaml"

# The saved source config is the previously reviewed SNO configuration.
# Change only the target region and add an explicit control-plane zone.
sed -i 's/^    region: us-central1$/    region: us-east1/' "$INSTALL_DIR/install-config.yaml"
awk '
  /^      type: n2-standard-8$/ {
    print
    print "      zones:"
    print "      - us-east1-b"
    next
  }
  { print }
' "$INSTALL_DIR/install-config.yaml" > "$INSTALL_DIR/install-config.yaml.tmp"
mv "$INSTALL_DIR/install-config.yaml.tmp" "$INSTALL_DIR/install-config.yaml"
chmod 600 "$INSTALL_DIR/install-config.yaml"

if ! grep -q '^    region: us-east1$' "$INSTALL_DIR/install-config.yaml" || \
   ! grep -A 8 '^controlPlane:' "$INSTALL_DIR/install-config.yaml" | grep -q '^      - us-east1-b$'; then
  echo "The expected region or zone change was not made. Nothing has been provisioned." >&2
  exit 1
fi

export PATH="${OCP_HOME}/bin:${PATH}"
export GOOGLE_APPLICATION_CREDENTIALS="$GCP_CREDENTIALS"

cd "$INSTALL_DIR"
openshift-install create manifests --dir=.

echo
echo "Prepared SNO assets in: $INSTALL_DIR"
grep -n 'mastersSchedulable' manifests/cluster-scheduler-02-config.yml
echo
echo "Review complete. To begin the billable GCP installation, run:"
echo "  cd $INSTALL_DIR && openshift-install create cluster --dir=. --log-level=info"
