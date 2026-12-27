#!/usr/bin/env bash
# Scan the locally tested linux/amd64 image. Write only to a new directory.
set -euo pipefail
image=robo-cleaner:lyrical
image_id=$(docker image inspect --format '{{.Id}}' "$image")
mkdir -- "${1:?Specify a new output directory}"
cd -- "$1"

# Pin the Linux x86-64 release asset, not a mutable scanner action or image tag.
version=0.77.0
sha256=c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6
curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
    --retry 3 --max-time 180 -o trivy.tar.gz \
    "https://github.com/aquasecurity/trivy/releases/download/v$version/trivy_${version}_Linux-64bit.tar.gz"
echo "$sha256  trivy.tar.gz" | sha256sum --check
tar -xzf trivy.tar.gz trivy

scan=(./trivy image --image-src docker --disable-telemetry --skip-version-check
    --no-progress --timeout 10m)
# Findings are reported. A scanner or database error still fails the release.
"${scan[@]}" --scanners vuln --severity HIGH,CRITICAL --exit-code 0 \
    --format json --list-all-pkgs=false --output scan.json "$image"
# Exclude image history, environment and labels from the published report.
./trivy version --format json > version.json
jq --slurpfile scanner version.json \
    '{Scanner: $scanner[0], CreatedAt, ArtifactName, ImageID: .Metadata.ImageID, Results}' \
    scan.json > robo-cleaner-lyrical.trivy.json
jq -e '.Results | type == "array" and length > 0' robo-cleaner-lyrical.trivy.json >/dev/null

# CycloneDX output alone does not run a vulnerability scan.
sbom=robo-cleaner-lyrical.cdx.json
"${scan[@]}" --format cyclonedx --output "$sbom" "$image"
test "$(wc -c < "$sbom")" -le 16777216
jq -e '.bomFormat == "CycloneDX" and .specVersion and .serialNumber
    and any(.components[]; .name == "mujoco")
    and any(.components[]; .name == "ros-lyrical-robot-state-publisher")' "$sbom" >/dev/null
test "$image_id" = "$(docker image inspect --format '{{.Id}}' "$image")"
jq '.components | length' "$sbom" > component-count.txt
jq '[.Results[].Vulnerabilities[]?] | length' robo-cleaner-lyrical.trivy.json > finding-count.txt
echo "Trivy $version: $(cat finding-count.txt) HIGH/CRITICAL findings, $(cat component-count.txt) SBOM components."
