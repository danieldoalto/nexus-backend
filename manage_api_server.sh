#!/usr/bin/env bash

set -u

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

config_get() {
    local path="$1"
    (cd "$PROJECT_ROOT" && uv run python -m app.config get "$path")
}

resolve_project_path() {
    local value="$1"
    if [[ "$value" = /* ]]; then
        printf '%s\n' "$value"
        return 0
    fi

    printf '%s\n' "$PROJECT_ROOT/$value"
}

SERVER_MODULE="$(config_get manage_api.server_module)"
RUNTIME_DIR="$(resolve_project_path "$(config_get runtime.directory)")"
DEFAULT_PORT="$(config_get manage_api.default_port)"
DEFAULT_LOCAL_HOST="$(config_get manage_api.default_local_host)"
DEFAULT_NETWORK_HOST="$(config_get manage_api.default_network_host)"
SERVER_STARTUP_WAIT_SECONDS="$(config_get runtime.server_startup_wait_seconds)"

ensure_runtime_dir() {
    mkdir -p "$RUNTIME_DIR"
}

cmdline_for_pid() {
    local pid="$1"

    [[ -r "/proc/$pid/cmdline" ]] || return 1
    tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null
}

cwd_for_pid() {
    local pid="$1"
    readlink -f "/proc/$pid/cwd" 2>/dev/null || true
}

is_project_server_pid() {
    local pid="$1"
    local cmdline cwd

    cmdline="$(cmdline_for_pid "$pid")" || return 1
    cwd="$(cwd_for_pid "$pid")"

    [[ "$cmdline" == *"-m $SERVER_MODULE"* || "$cmdline" == *"$SERVER_MODULE"* ]] || return 1

    if [[ "$cwd" == "$PROJECT_ROOT" || "$cmdline" == *"$PROJECT_ROOT"* ]]; then
        return 0
    fi

    return 1
}

get_matching_pids() {
    local pid

    while IFS= read -r pid; do
        [[ -n "$pid" ]] || continue
        is_project_server_pid "$pid" || continue
        printf '%s\n' "$pid"
    done < <(pgrep -f "$SERVER_MODULE" 2>/dev/null || true) | sort -u
}

extract_host() {
    local local_addr="$1"
    printf '%s\n' "${local_addr%:*}"
}

extract_port() {
    local local_addr="$1"
    printf '%s\n' "${local_addr##*:}"
}

host_to_mode() {
    local host="$1"

    case "$host" in
        127.0.0.1|localhost)
            printf 'local\n'
            ;;
        *)
            printf 'rede\n'
            ;;
    esac
}

collect_servers() {
    local pid line local_addr host port mode key
    declare -A seen=()

    while IFS= read -r pid; do
        [[ -n "$pid" ]] || continue

        while IFS= read -r line; do
            [[ -n "$line" ]] || continue

            local_addr="$(awk '{print $4}' <<<"$line")"
            host="$(extract_host "$local_addr")"
            port="$(extract_port "$local_addr")"
            key="${host}|${port}"

            [[ -n "$host" && -n "$port" ]] || continue

            if [[ -n "${seen[$key]:-}" ]]; then
                continue
            fi

            seen[$key]=1
            mode="$(host_to_mode "$host")"
            printf '%s|%s|%s|%s\n' "$pid" "$host" "$port" "$mode"
        done < <(ss -ltnpH 2>/dev/null | grep -F "pid=$pid," || true)
    done < <(get_matching_pids)
}

list_servers() {
    local index=1 row pid host port mode
    local rows=()

    mapfile -t rows < <(collect_servers)

    if ((${#rows[@]} == 0)); then
        echo
        echo "Nenhum servidor deste app esta rodando no momento."
        return 1
    fi

    echo
    echo "Servidores detectados:"
    for row in "${rows[@]}"; do
        IFS='|' read -r pid host port mode <<<"$row"
        printf '  %d) PID %s - %s:%s [%s]\n' "$index" "$pid" "$host" "$port" "$mode"
        ((index++))
    done

    return 0
}

is_port_available() {
    local port="$1"

    if ss -ltnH 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]${port}$"; then
        return 1
    fi

    return 0
}

suggest_port() {
    local port="${1:-$DEFAULT_PORT}"

    while ! is_port_available "$port"; do
        ((port++))
    done

    printf '%s\n' "$port"
}

prompt_for_port() {
    local suggested="$1"
    local chosen

    while true; do
        read -r -p "Porta [$suggested]: " chosen
        chosen="${chosen:-$suggested}"

        if [[ ! "$chosen" =~ ^[0-9]+$ ]]; then
            echo "Porta invalida. Use apenas numeros."
            continue
        fi

        if ((chosen < 1 || chosen > 65535)); then
            echo "Porta fora da faixa valida."
            continue
        fi

        if ! is_port_available "$chosen"; then
            echo "A porta $chosen ja esta em uso."
            suggested="$(suggest_port "$DEFAULT_PORT")"
            continue
        fi

        printf '%s\n' "$chosen"
        return 0
    done
}

show_access_hint() {
    local host="$1"
    local port="$2"
    local ip

    echo
    if [[ "$host" == "127.0.0.1" ]]; then
        echo "Acesso local:"
        echo "  http://127.0.0.1:$port"
        echo "  http://127.0.0.1:$port/docs"
        return 0
    fi

    echo "Acesso em rede:"
    for ip in $(hostname -I 2>/dev/null); do
        [[ -n "$ip" ]] || continue
        echo "  http://$ip:$port"
        echo "  http://$ip:$port/docs"
    done
}

start_server() {
    local mode="$1"
    local host="$2"
    local suggested port log_file launch_command
    local rows=()

    ensure_runtime_dir
    suggested="$(suggest_port "$DEFAULT_PORT")"
    port="$(prompt_for_port "$suggested")"
    log_file="$RUNTIME_DIR/server_${host//./_}_${port}.log"

    printf -v launch_command 'cd %q && exec uv run python -m %q --host %q --port %q' \
        "$PROJECT_ROOT" "$SERVER_MODULE" "$host" "$port"

    nohup bash -lc "$launch_command" >"$log_file" 2>&1 &
    sleep "$SERVER_STARTUP_WAIT_SECONDS"

    mapfile -t rows < <(collect_servers)
    if printf '%s\n' "${rows[@]}" | grep -Fq "|$host|$port|"; then
        echo
        echo "Servidor iniciado com sucesso em modo $mode."
        echo "Log: $log_file"
        show_access_hint "$host" "$port"
        return 0
    fi

    echo
    echo "Falha ao iniciar o servidor. Ultimas linhas do log:"
    tail -n 20 "$log_file" 2>/dev/null || true
    return 1
}

get_server_process_pids_for() {
    local host="$1"
    local port="$2"
    local pid cmdline

    while IFS= read -r pid; do
        [[ -n "$pid" ]] || continue
        cmdline="$(cmdline_for_pid "$pid")" || continue

        [[ "$cmdline" == *"--port $port"* ]] || continue
        if [[ "$host" != "*" && "$cmdline" != *"--host $host"* ]]; then
            continue
        fi

        printf '%s\n' "$pid"
    done < <(get_matching_pids) | sort -u
}

stop_pid_list() {
    local pid
    local pids=("$@")
    local alive=()

    ((${#pids[@]} > 0)) || return 1

    kill "${pids[@]}" 2>/dev/null || true
    sleep 1

    for pid in "${pids[@]}"; do
        if kill -0 "$pid" 2>/dev/null; then
            alive+=("$pid")
        fi
    done

    if ((${#alive[@]} > 0)); then
        kill -9 "${alive[@]}" 2>/dev/null || true
    fi

    return 0
}

stop_one_server() {
    local choice row pid host port mode
    local rows=()
    local pids=()

    mapfile -t rows < <(collect_servers)
    if ((${#rows[@]} == 0)); then
        echo
        echo "Nenhum servidor para encerrar."
        return 1
    fi

    list_servers || return 1
    echo
    read -r -p "Escolha o numero do servidor para matar: " choice

    if [[ ! "$choice" =~ ^[0-9]+$ ]] || ((choice < 1 || choice > ${#rows[@]})); then
        echo "Opcao invalida."
        return 1
    fi

    row="${rows[$((choice - 1))]}"
    IFS='|' read -r pid host port mode <<<"$row"
    mapfile -t pids < <(get_server_process_pids_for "$host" "$port")

    if ((${#pids[@]} == 0)); then
        pids=("$pid")
    fi

    stop_pid_list "${pids[@]}" || true
    echo
    echo "Servidor em $host:$port encerrado."
}

stop_all_servers() {
    local pids=()

    mapfile -t pids < <(get_matching_pids)
    if ((${#pids[@]} == 0)); then
        echo
        echo "Nenhum servidor deste app esta rodando."
        return 1
    fi

    stop_pid_list "${pids[@]}" || true
    echo
    echo "Todos os servidores deste app foram encerrados."
}

restart_mode() {
    local mode="$1"
    local host="$2"

    stop_all_servers >/dev/null 2>&1 || true
    start_server "$mode" "$host"
}

print_menu() {
    echo
    echo "==== Gerenciador do servidor da API ===="
    echo "1) Listar servidores rodando"
    echo "2) Start local (127.0.0.1)"
    echo "3) Start em rede (0.0.0.0)"
    echo "4) Restart local"
    echo "5) Restart em rede"
    echo "6) Matar um servidor"
    echo "7) Matar todos os servidores"
    echo "8) Sair"
    echo
}

main() {
    local option

    while true; do
        print_menu
        read -r -p "Escolha uma opcao: " option

        case "$option" in
            1)
                list_servers || true
                ;;
            2)
                start_server "local" "$DEFAULT_LOCAL_HOST"
                ;;
            3)
                start_server "rede" "$DEFAULT_NETWORK_HOST"
                ;;
            4)
                restart_mode "local" "$DEFAULT_LOCAL_HOST"
                ;;
            5)
                restart_mode "rede" "$DEFAULT_NETWORK_HOST"
                ;;
            6)
                stop_one_server
                ;;
            7)
                stop_all_servers
                ;;
            8)
                echo "Saindo."
                break
                ;;
            *)
                echo "Opcao invalida."
                ;;
        esac
    done
}

main "$@"
