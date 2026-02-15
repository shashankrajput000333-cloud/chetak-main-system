#!/usr/bin/env bash
# Chetak Trading Platform - Telegram Notification Script
#
# Send notifications to Telegram from CI/CD or local scripts.
#
# Usage:
#   ./scripts/notify-telegram.sh "Your message here"
#   ./scripts/notify-telegram.sh --file /path/to/message.txt
#   ./scripts/notify-telegram.sh --type success "Build completed"
#   ./scripts/notify-telegram.sh --type error "Build failed"
#   ./scripts/notify-telegram.sh --type warning "Low disk space"
#
# Environment Variables:
#   TELEGRAM_BOT_TOKEN - Bot token from @BotFather (required)
#   TELEGRAM_CHAT_ID   - Chat/Group ID to send to (required)
#
# To get your chat ID:
#   1. Add your bot to a group or start a chat
#   2. Send a message to the bot
#   3. Visit: https://api.telegram.org/bot<TOKEN>/getUpdates
#   4. Find "chat":{"id": YOUR_CHAT_ID}

set -euo pipefail

# Colors for local output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Check required environment variables
check_env() {
    if [ -z "${TELEGRAM_BOT_TOKEN:-}" ]; then
        echo -e "${RED}Error: TELEGRAM_BOT_TOKEN not set${NC}"
        echo "Set it in your environment or .env file"
        exit 1
    fi

    if [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
        echo -e "${RED}Error: TELEGRAM_CHAT_ID not set${NC}"
        echo "Set it in your environment or .env file"
        exit 1
    fi
}

# Load .env file if it exists
load_env() {
    local script_dir
    script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    local env_file="${script_dir}/../.env"

    if [ -f "$env_file" ]; then
        set -a
        # shellcheck source=/dev/null
        source "$env_file"
        set +a
    fi
}

# Send message to Telegram
send_message() {
    local message="$1"
    local parse_mode="${2:-Markdown}"

    local response
    response=$(curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
        -H "Content-Type: application/json" \
        -d @- << EOF
{
    "chat_id": "${TELEGRAM_CHAT_ID}",
    "text": $(echo "$message" | jq -Rs .),
    "parse_mode": "${parse_mode}",
    "disable_web_page_preview": true
}
EOF
)

    # Check if successful
    local ok
    ok=$(echo "$response" | jq -r '.ok')

    if [ "$ok" = "true" ]; then
        echo -e "${GREEN}Message sent successfully${NC}"
        return 0
    else
        local error
        error=$(echo "$response" | jq -r '.description // "Unknown error"')
        echo -e "${RED}Failed to send message: $error${NC}"
        return 1
    fi
}

# Format message based on type
format_message() {
    local msg_type="$1"
    local message="$2"

    case "$msg_type" in
        success)
            echo "✅ *Success*
$message"
            ;;
        error)
            echo "❌ *Error*
$message"
            ;;
        warning)
            echo "⚠️ *Warning*
$message"
            ;;
        info)
            echo "ℹ️ *Info*
$message"
            ;;
        alert)
            echo "🚨 *ALERT*
$message"
            ;;
        deploy)
            echo "🚀 *Deployment*
$message"
            ;;
        test)
            echo "🧪 *Test Results*
$message"
            ;;
        *)
            echo "$message"
            ;;
    esac
}

# Show usage
usage() {
    cat << EOF
Usage: $(basename "$0") [OPTIONS] MESSAGE

Send notifications to Telegram.

Options:
    -t, --type TYPE     Message type: success, error, warning, info, alert, deploy, test
    -f, --file FILE     Read message from file
    -p, --parse MODE    Parse mode: Markdown (default), HTML, MarkdownV2
    -h, --help          Show this help message

Examples:
    $(basename "$0") "Hello from Chetak!"
    $(basename "$0") --type success "Build completed successfully"
    $(basename "$0") --type error "Pipeline failed at stage: test"
    $(basename "$0") --file /tmp/report.txt

Environment:
    TELEGRAM_BOT_TOKEN  Bot token from @BotFather
    TELEGRAM_CHAT_ID    Chat/Group ID to send messages to
EOF
}

# Main
main() {
    local message=""
    local msg_type=""
    local parse_mode="Markdown"
    local from_file=""

    # Parse arguments
    while [[ $# -gt 0 ]]; do
        case "$1" in
            -t|--type)
                msg_type="$2"
                shift 2
                ;;
            -f|--file)
                from_file="$2"
                shift 2
                ;;
            -p|--parse)
                parse_mode="$2"
                shift 2
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                message="$1"
                shift
                ;;
        esac
    done

    # Load environment
    load_env
    check_env

    # Read from file if specified
    if [ -n "$from_file" ]; then
        if [ ! -f "$from_file" ]; then
            echo -e "${RED}Error: File not found: $from_file${NC}"
            exit 1
        fi
        message=$(cat "$from_file")
    fi

    # Check message
    if [ -z "$message" ]; then
        echo -e "${RED}Error: No message provided${NC}"
        usage
        exit 1
    fi

    # Format message if type specified
    if [ -n "$msg_type" ]; then
        message=$(format_message "$msg_type" "$message")
    fi

    # Send
    send_message "$message" "$parse_mode"
}

main "$@"
