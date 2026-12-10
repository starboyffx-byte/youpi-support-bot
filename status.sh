#!/data/user/0/ai.antigem/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1
if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo "RUNNING pid $(cat bot.pid)"
else
  echo "STOPPED"
fi
echo "--- last log lines ---"
tail -n 20 logs/bot.log 2>/dev/null
