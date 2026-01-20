#!/bin/bash

cd "$(dirname "$0")"

if [[ "$1" == "--show" ]]; then
  python3 union_ticket_monitor.py --headful --url "$2"
else
  python3 union_ticket_monitor.py --url "$1"
fi
