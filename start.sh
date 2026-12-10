#!/data/user/0/ai.antigem/files/usr/bin/bash
# Start the YouPI Telegram support bot in the background.
cd "$(dirname "$0")" || exit 1
mkdir -p logs data
if [ -f bot.pid ] && kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo "already running (pid $(cat bot.pid))"
  exit 0
fi
command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock
nohup setsid python3 bot.py >> logs/bot.log 2>&1 &
echo $! > bot.pid
sleep 2
if kill -0 "$(cat bot.pid)" 2>/dev/null; then
  echo "started (pid $(cat bot.pid))"
  tail -n 5 logs/bot.log
else
  echo "FAILED to start — log:"
  tail -n 30 logs/bot.log
  exit 1
fi
