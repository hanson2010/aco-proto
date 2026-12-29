#!/usr/bin/env bash
# Runs ACO in the background on this computer: ./aco.sh start|stop|restart|status|log
# Options after start or restart go to `aco serve`, such as --port 8081.
# Settings of this computer come from ~/.config/aco/aco.env (or the file in ACO_ENV): ACO_VENV, the Python environment
# (default .venv in this folder), and the ACO_LLM_ variables, see docs/llm.md.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

env_file="${ACO_ENV:-${ACO_HOME:-$HOME/.config/aco}/aco.env}"
pid_file=data/serve.pid
log=data/serve.log

fail() { echo "$*" >&2; exit 1; }

running() {  # sets pid; a number that another program has taken since does not count
    [[ -s $pid_file ]] || return 1
    pid=$(<"$pid_file")
    [[ $pid =~ ^[0-9]+$ ]] && tr '\0' ' ' 2>/dev/null <"/proc/$pid/cmdline" | grep -q -- '-m aco serve'
}

load_env() {
    if [[ ! -e $env_file ]]; then
        mkdir -p "$(dirname "$env_file")"
        (umask 077; cat >"$env_file" <<'END'
# Settings of ACO on this computer: remove the # of those you need.
# Python environment, if not .venv in the folder of ACO:
# ACO_VENV=~/path/to/environment
# An LLM, see docs/llm.md:
# ACO_LLM_FORMAT=claude
# ACO_LLM_BASE_URL=https://api.anthropic.com
# ACO_LLM_MODEL=claude-opus-5-5
# ACO_LLM_API_KEY=
END
        )
        echo "Created $env_file: set the Python environment and the LLM there"
    fi
    set -a
    # shellcheck disable=SC1090
    . "$env_file"
    set +a
    if [[ -n ${ACO_LLM_BASE_URL:-} ]]; then
        echo "LLM: ${ACO_LLM_MODEL:-model from catalogue} at $ACO_LLM_BASE_URL$([[ -n ${ACO_LLM_API_KEY:-} ]] || echo ', without a key')"
    else
        echo "LLM: not set in the environment"
    fi
}

start() {
    if running; then fail "ACO is already running (process $pid)"; fi
    load_env
    local python="${ACO_VENV:-$PWD/.venv}/bin/python"
    [[ -x $python ]] || fail "No Python at $python: set ACO_VENV in $env_file to an environment with Python 3.14"
    "$python" -c 'import sqlite3, sys; sys.exit(sys.version_info < (3, 14) or sqlite3.sqlite_version_info < (3, 37))' ||
        fail "$python is too old: ACO needs Python 3.14 with SQLite 3.37"
    mkdir -p data
    [[ ! -e $log ]] || mv "$log" "$log.old"
    # A session of its own: closing the terminal does not end ACO, and stop reaches the server that --watch starts too.
    setsid "$python" -m aco serve "$@" >"$log" 2>&1 </dev/null &
    pid=$!
    echo "$pid" >"$pid_file"
    for _ in {1..150}; do
        if ! kill -0 "$pid" 2>/dev/null; then
            rm -f "$pid_file"
            cat "$log" >&2
            fail "ACO did not start"
        fi
        if grep -q 'https\?://' "$log"; then
            cat "$log"
            return
        fi
        sleep 0.2
    done
    fail "ACO has not answered after 30 s (process $pid): see $log"
}

stop() {
    if ! running; then
        rm -f "$pid_file"
        echo "ACO is not running"
        return
    fi
    kill -TERM -- "-$pid"
    for _ in {1..300}; do  # as long as the service may take, see deploy/aco.service
        if ! kill -0 -- "-$pid" 2>/dev/null; then
            rm -f "$pid_file"
            echo "ACO stopped"
            return
        fi
        sleep 0.2
    done
    fail "ACO has not stopped after 60 s (process $pid)"
}

command=${1:-}
shift || true
case $command in
    start) start "$@" ;;
    stop) stop ;;
    restart) stop; start "$@" ;;
    status) if running; then echo "ACO is running (process $pid)"; else echo "ACO is not running"; exit 3; fi ;;
    log) tail -n 50 -F "$log" ;;
    *) fail "Usage: ./aco.sh start|stop|restart [OPTIONS OF serve] | status | log" ;;
esac
