#!/bin/sh
cd "$(dirname "$0")" || exit 1
echo "finance-forecast on macOS is in beta and untested. Please report anything that doesn't work."
exec ./start
