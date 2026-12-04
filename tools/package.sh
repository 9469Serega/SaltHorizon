#!/bin/bash
# usage: package.sh NEW_VER OLD_VER
set -e
cd /home/user/salt_horizon
export PATH=/opt/tools:$PATH
godot --headless --path . --import 2>&1 | grep -E "SCRIPT ERROR" && exit 1
rm -rf build && mkdir -p build/windows
godot --headless --path . --export-release "Windows" build/windows/SaltHorizon.exe > /tmp/claude-0/export.log 2>&1
OUT=/mnt/project-files/salt_horizon
rm -rf /tmp/claude-0/pkg && mkdir -p /tmp/claude-0/pkg/SaltHorizon
cp build/windows/SaltHorizon*.exe README_RU.md start_server.bat /tmp/claude-0/pkg/SaltHorizon/
rm -f $OUT/SaltHorizon_v$1_*.zip
(cd /tmp/claude-0/pkg && zip -qr $OUT/SaltHorizon_v$1_windows.zip SaltHorizon)
zip -qr $OUT/SaltHorizon_v$1_source.zip . -x ".godot/*" "build/*" ".git/*"
mkdir -p build/linux
godot --headless --path . --export-release "Linux" build/linux/SaltHorizon.x86_64 >> /tmp/claude-0/export.log 2>&1
rm -rf /tmp/claude-0/pkgl && mkdir -p /tmp/claude-0/pkgl/SaltHorizonServer
cp build/linux/SaltHorizon.x86_64 start_server.sh README_RU.md /tmp/claude-0/pkgl/SaltHorizonServer/
(cd /tmp/claude-0/pkgl && zip -qr $OUT/SaltHorizon_v$1_linux_server.zip SaltHorizonServer)
rm -f $OUT/SaltHorizon_v$2_*.zip
ls -la $OUT | grep zip
