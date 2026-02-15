#!/usr/bin/env bash
# Feed Stress Test Runner
#
# Usage:
#   ./run_feed_stress.sh              # Default: 10k ticks/sec for 60s
#   ./run_feed_stress.sh 5000 120     # 5k ticks/sec for 120s
#   ./run_feed_stress.sh 20000 60     # 20k ticks/sec for 60s

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RATE="${1:-10000}"
DURATION="${2:-60}"
KAFKA_BOOTSTRAP="${KAFKA_BOOTSTRAP:-localhost:9092}"
KAFKA_TOPIC="${KAFKA_TOPIC:-market-data.ticks}"

echo "========================================"
echo "Chetak Feed Stress Test"
echo "========================================"
echo ""
echo "Configuration:"
echo "  Rate: ${RATE} ticks/sec"
echo "  Duration: ${DURATION}s"
echo "  Kafka: ${KAFKA_BOOTSTRAP}"
echo "  Topic: ${KAFKA_TOPIC}"
echo ""

# Check for Python dependencies
if ! python3 -c "import aiokafka" 2>/dev/null; then
    echo "Warning: aiokafka not installed. Running in simulation mode."
    echo "Install with: pip install aiokafka"
    echo ""
    SIMULATE="--simulate"
else
    SIMULATE=""
fi

# Start lag monitor in background
echo "Starting lag monitor..."
python3 "${SCRIPT_DIR}/consumer_lag_monitor.py" \
    --kafka "${KAFKA_BOOTSTRAP}" \
    --topic "${KAFKA_TOPIC}" \
    --group feed-processor \
    --duration "${DURATION}" \
    ${SIMULATE} &
MONITOR_PID=$!

# Wait a moment for monitor to start
sleep 2

# Run tick producer
echo ""
echo "Starting tick producer..."
echo ""
python3 "${SCRIPT_DIR}/tick_producer.py" \
    --kafka "${KAFKA_BOOTSTRAP}" \
    --topic "${KAFKA_TOPIC}" \
    --rate "${RATE}" \
    --duration "${DURATION}" \
    ${SIMULATE}

# Wait for monitor to complete
wait $MONITOR_PID 2>/dev/null || true

echo ""
echo "========================================"
echo "Stress Test Complete"
echo "========================================"
