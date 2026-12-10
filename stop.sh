#!/data/user/0/ai.antigem/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1
if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  kill "$(cat bot.pid)" && echo "stopped (pid $(cat bot.pid))"
else
  echo "not running"
fi
rm -f bot.pid
