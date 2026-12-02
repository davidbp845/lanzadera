#!/usr/bin/env bash
# Reinicia el servicio home-streamlit (deploy/home-streamlit.service) y espera a que el panel
# responda. systemd para con él todo su grupo de control, incluidos los proyectos que se
# arrancaron desde el panel: si hay alguno, los lista y pide confirmación antes.
#
#   ./reiniciar.sh [--si]
#
#   --si   reinicia sin preguntar aunque haya proyectos arrancados desde el panel
set -u

servicio=home-streamlit
url=http://127.0.0.1:8501

si=0
for a in "$@"; do
	case "$a" in
	--si) si=1 ;;
	*) sed -n '5,9s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
	esac
done

if ! systemctl --user cat "$servicio" >/dev/null 2>&1; then
	echo "No hay servicio de usuario $servicio en esta máquina (se instala desde deploy/)." >&2
	exit 1
fi

# Procesos del grupo de control salvo el propio Streamlit, agrupados por su carpeta de trabajo,
# que es la del proyecto que los arrancó.
principal=$(systemctl --user show -p MainPID --value "$servicio")
grupo=$(systemctl --user show -p ControlGroup --value "$servicio")
carpetas=()
if [ -n "$grupo" ] && [ -d "/sys/fs/cgroup$grupo" ]; then
	while IFS= read -r pid; do
		[ "$pid" = "$principal" ] && continue
		c=$(readlink "/proc/$pid/cwd" 2>/dev/null) || continue
		carpetas+=("$c")
	done < <(find "/sys/fs/cgroup$grupo" -name cgroup.procs -exec cat {} + 2>/dev/null)
fi

if [ ${#carpetas[@]} -gt 0 ]; then
	echo "Reiniciar $servicio para también lo arrancado desde el panel en:"
	printf '%s\n' "${carpetas[@]}" | sort | uniq -c | sed 's/^ *\([0-9]*\) \(.*\)/  \2 (\1 procesos)/'
	if [ "$si" = 0 ]; then
		[ -t 0 ] || { echo "Sin terminal para confirmar: repite con --si." >&2; exit 1; }
		read -r -p "¿Reiniciar igualmente? [s/N] " r
		case "$r" in s | S | si | sí) ;; *) echo "No se reinicia."; exit 1 ;; esac
	fi
fi

systemctl --user restart "$servicio" || exit 1

for _ in $(seq 30); do
	if curl -fs -o /dev/null "$url"; then
		echo "$servicio reiniciado; el panel responde en $url."
		exit 0
	fi
	sleep 0.5
done
echo "$servicio reiniciado, pero el panel no responde en $url tras 15 s:" >&2
journalctl --user -u "$servicio" -n 15 --no-pager >&2
exit 1
