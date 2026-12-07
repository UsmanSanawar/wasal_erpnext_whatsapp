#!/usr/bin/env bash
# WAsal for ERPNext installer.
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/UsmanSanawar/wasal_erpnext_whatsapp/version-15/install.sh)
#
# Finds your bench, picks the branch that matches your Frappe version, gets (or updates) the app,
# asks which sites to install it on, installs it there and restarts the bench. Nothing is changed
# before you confirm.
set -euo pipefail

REPO="https://github.com/UsmanSanawar/wasal_erpnext_whatsapp"
APP="wasal_erpnext"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m%s\033[0m\n' "$*" >&2; exit 1; }
ask() {
	local prompt=$1 default=${2:-} answer
	if [ -n "$default" ]; then prompt="$prompt [$default]"; fi
	read -r -u 3 -p "$prompt: " answer || true
	printf '%s' "${answer:-$default}"
}
confirm() {
	local answer
	answer=$(ask "$1 (y/n)" "${2:-y}")
	[[ "$answer" =~ ^[Yy] ]]
}

exec 3<"${WASAL_TTY:-/dev/tty}" || fail "This installer asks questions, so run it in a terminal."

say "WAsal for ERPNext installer"

# 1. Bench
bench_dir=${WASAL_BENCH:-}
for candidate in ${bench_dir:+"$bench_dir"} "$PWD" "$HOME/frappe-bench" /home/frappe/frappe-bench; do
	if [ -f "$candidate/sites/apps.txt" ] && [ -d "$candidate/apps/frappe" ]; then
		bench_dir=$candidate
		break
	fi
	bench_dir=""
done
bench_dir=$(ask "Bench folder" "${bench_dir:-$HOME/frappe-bench}")
[ -f "$bench_dir/sites/apps.txt" ] && [ -d "$bench_dir/apps/frappe" ] || fail "$bench_dir is not a Frappe bench."
cd "$bench_dir"

owner=$(stat -c '%U' "$bench_dir")
if [ "$(id -un)" != "$owner" ]; then
	if [ "$(id -u)" = 0 ]; then
		say "The bench belongs to $owner. Running the installer as $owner."
		script=$(mktemp /tmp/wasal-install.XXXXXX.sh)
		curl -fsSL "https://raw.githubusercontent.com/UsmanSanawar/wasal_erpnext_whatsapp/version-15/install.sh" -o "$script"
		chmod 755 "$script"
		exec sudo -u "$owner" -H env WASAL_BENCH="$bench_dir" bash "$script" </dev/tty
	fi
	fail "Run this as $owner, the user that owns the bench."
fi
command -v bench >/dev/null || fail "The bench command was not found. Run this as the user that runs bench."

# 2. Version
frappe_version=$(sed -n 's/^__version__ = "\([^"]*\)".*/\1/p' apps/frappe/frappe/__init__.py | head -1)
major=${frappe_version%%.*}
case "$major" in
	14 | 15 | 16) branch="version-$major" ;;
	*) fail "Frappe $frappe_version is not supported. WAsal works with v14, v15 and v16." ;;
esac
[ -d apps/erpnext ] || fail "ERPNext is not on this bench. WAsal needs ERPNext."
echo "Frappe $frappe_version found, so the app comes from branch $branch."

# 3. Sites
mapfile -t sites < <(for f in sites/*/site_config.json; do basename "$(dirname "$f")"; done | sort)
[ "${#sites[@]}" -gt 0 ] || fail "No sites found in $bench_dir/sites."
say "Sites on this bench"
for i in "${!sites[@]}"; do
	site=${sites[$i]}
	note=""
	if bench --site "$site" list-apps 2>/dev/null | grep -q "^$APP"; then note=" (WAsal already installed)"; fi
	printf '  %d) %s%s\n' "$((i + 1))" "$site" "$note"
done
choice=$(ask "Install on which sites? Numbers separated by commas, or 'all'" "")
[ -n "$choice" ] || fail "No site chosen. Nothing was changed."
selected=()
if [ "$choice" = all ]; then
	selected=("${sites[@]}")
else
	IFS=', ' read -r -a picks <<<"$choice"
	for n in "${picks[@]}"; do
		[[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 1 ] && [ "$n" -le "${#sites[@]}" ] || fail "'$n' is not in the list."
		selected+=("${sites[$((n - 1))]}")
	done
fi

say "Plan"
if [ -d "apps/$APP" ]; then
	echo "  - Update the app in apps/$APP to the latest $branch"
else
	echo "  - Get the app from $REPO ($branch)"
fi
for site in "${selected[@]}"; do echo "  - Install on (or update) $site"; done
echo "  - Restart the bench"
confirm "Go ahead?" y || fail "Stopped. Nothing was changed."

# 4. Get or update the app
if [ -d "apps/$APP" ]; then
	say "Updating the app"
	git -C "apps/$APP" fetch --quiet origin "$branch"
	git -C "apps/$APP" checkout --quiet "$branch"
	git -C "apps/$APP" merge --quiet --ff-only "origin/$branch"
	./env/bin/pip install --quiet -e "apps/$APP"
else
	say "Getting the app"
	bench get-app --branch "$branch" "$REPO"
fi

# 5. Install on the sites
for site in "${selected[@]}"; do
	if bench --site "$site" list-apps 2>/dev/null | grep -q "^$APP"; then
		say "Updating $site"
		bench --site "$site" migrate
	else
		say "Installing on $site"
		bench --site "$site" install-app "$APP"
	fi
done

# 6. Restart
say "Restarting"
if ! bench restart; then
	echo "bench restart did not work for this user. Restart the bench yourself, for example: sudo supervisorctl restart all"
fi

say "Done"
cat <<EOF
Next, on each site:
  1. Get your free API key from the WAsal service: https://wasal.codexters.io
     Then open WAsal Settings and paste it.
  2. Click Connect WhatsApp and scan the QR code from WhatsApp > Linked devices.
  3. Reload the browser with Ctrl+Shift+R.
EOF
