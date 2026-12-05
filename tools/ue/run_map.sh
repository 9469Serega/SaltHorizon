#!/bin/sh
# usage: run_map.sh <map> <script.py> <logname>
echo "$1" > /c/SaltHorizon/Saved/run_map.txt
echo "C:/SaltHorizon/tools/ue/$2" > /c/SaltHorizon/Saved/run_script.txt
exec /c/SaltHorizon/tools/ue/run_editor.sh run_on_map.py "$3"
