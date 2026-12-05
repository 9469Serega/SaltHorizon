#!/bin/sh
# usage: run_editor.sh <script.py> <logname> [map]
MAP=${3:-/Game/SaltHorizon/Maps/L_IslandSlice}
"/c/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor.exe" "C:\SaltHorizon\SaltHorizon.uproject" "$MAP" -ExecCmds="py C:/SaltHorizon/tools/ue/$1" -RenderOffScreen -nosplash -unattended -nop4 -NoSound -ResX=1920 -ResY=1080 -AbsLog="C:/SaltHorizon/logs/$2.log" $SH_EXTRA_ARGS
echo EXIT $?
