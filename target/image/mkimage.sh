#!/usr/bin/env bash
# Builds a Backing Event QNX 8.0 QEMU image with mkqnximage (run inside the QNX host, with
# qnxsdp-env.sh sourced).
#   mkimage.sh <camera-first|app-last> <x86_64|aarch64le> <work-dir> [chain file]
# The chain file (default common/be_chain.sh) is the list of start-up lines for the camera
# chain; it is the "build file" the merge gate compares between main and a change.
# camera-first: the camera chain runs from the IFS start-up script, before startup.sh mounts
#               the disks and starts the rest of the system.
# app-last:     the same chain runs from post_startup.sh, after everything else (where
#               mkqnximage puts your own programs by default). This is the baseline.
# Writes <work-dir>/out/{ifs.bin,disk-qemu,disk-qemu.vmdk}.
set -euo pipefail
variant=$1; arch=$2; work=$3
here=$(cd "$(dirname "$0")" && pwd)
chainfile=${4:-$here/common/be_chain.sh}
bin=$(cd "$here/../build/$arch" && pwd)
case $arch in
  x86_64)    gear_devc="devc-ser8250 -u2 -e 2f8,3" ;;
  aarch64le) gear_devc="devc-serpl011 -u2 -e -F 0x9040000,40" ;;
  *) echo "unknown arch $arch"; exit 2 ;;
esac
mkdir -p "$work/local/snippets"
cd "$work"
sn=local/snippets
rm -f $sn/*.custom
cp "$here/common/definitions.custom" "$sn/definitions.~99.custom"
sed -e "s#__BE_BIN__#$bin#g" -e "s#__BE_IMAGE__#$here#g" "$here/common/ifs_files.custom" > $sn/ifs_files.custom
chain=$(sed -e "s#__BE_GEAR_DEVC__#$gear_devc#" "$chainfile")
case $variant in
  camera-first) printf '%s\n' "$chain" > $sn/ifs_start.custom ;;
  app-last)     printf '%s\n' "$chain" | sed -e 's/display_msg "\(.*\)"/echo "\1"/' > $sn/post_start.custom ;;
  *) echo "unknown variant $variant"; exit 2 ;;
esac
if [ -f "$work/output/options" ]; then
  mkqnximage --noprompt --build > mk.log 2>&1 || { tail -20 mk.log; exit 1; }
else
  mkqnximage --type=qemu --arch="$arch" --noprompt --ip=dhcp --force > mk.log 2>&1 || { tail -20 mk.log; exit 1; }
fi
mkdir -p out
cp output/ifs.bin output/disk-qemu output/disk-qemu.vmdk out/
echo "built $variant $arch in $work/out"
