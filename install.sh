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
if [ -z "${WASAL_BENCH:-}" ]; then
	bench_dir=$(ask "Bench folder" "${bench_dir:-$HOME/frappe-bench}")
fi
[ -f "$bench_dir/sites/apps.txt" ] && [ -d "$bench_dir/apps/frappe" ] || fail "$bench_dir is not a Frappe bench."
cd "$bench_dir"

# Chrome makes the PDFs. Without it WAsal falls back to wkhtmltopdf, which breaks Arabic and modern layouts.
chrome=$(command -v google-chrome google-chrome-stable chromium chromium-browser 2>/dev/null | head -1 || true)
if [ -n "$chrome" ]; then
	echo "Chrome found ($chrome), so PDFs are made with Chrome."
elif [ -z "${WASAL_SKIP_CHROME:-}" ]; then
	say "Google Chrome is not installed"
	echo "WAsal makes PDFs with Chrome. Without it, PDFs come from wkhtmltopdf and Arabic text or layouts can look broken."
	if [ "$(dpkg --print-architecture 2>/dev/null)" != amd64 ] || ! command -v apt-get >/dev/null; then
		echo "Install Chrome or Chromium yourself on this system; this installer only does it on Debian or Ubuntu (amd64)."
	elif confirm "Install Google Chrome now?" y; then
		sudo_cmd=""
		[ "$(id -u)" = 0 ] || sudo_cmd="sudo"
		deb=$(mktemp /tmp/google-chrome.XXXXXX.deb)
		curl -fsSL https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb -o "$deb"
		chmod 644 "$deb"
		$sudo_cmd apt-get install -y -q "$deb" || fail "Chrome could not be installed. Install it yourself and run this again."
		rm -f "$deb"
		echo "Chrome installed."
	fi
	export WASAL_SKIP_CHROME=1
fi

owner=$(stat -c '%U' "$bench_dir")
if [ "$(id -un)" != "$owner" ]; then
	if [ "$(id -u)" = 0 ]; then
		say "The bench belongs to $owner. Running the installer as $owner."
		script=$(mktemp /tmp/wasal-install.XXXXXX.sh)
		curl -fsSL "https://raw.githubusercontent.com/UsmanSanawar/wasal_erpnext_whatsapp/version-15/install.sh" -o "$script"
		chmod 755 "$script"
		exec sudo -u "$owner" -H env WASAL_BENCH="$bench_dir" WASAL_SKIP_CHROME=1 bash "$script" </dev/tty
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

update_app=y
if [ -d "apps/$APP" ]; then
	current=$(git -C "apps/$APP" rev-parse --short HEAD 2>/dev/null || echo unknown)
	latest=$(git ls-remote "$REPO" "refs/heads/$branch" 2>/dev/null | cut -c1-7)
	say "WAsal is already on this bench (version $current)"
	if [ -n "$latest" ] && [ "$latest" = "$current" ]; then
		echo "It is up to date."
		update_app=n
	else
		echo "A newer version is available${latest:+ ($latest)}."
		if confirm "Update WAsal to the latest version? Answer n to keep the current version and only add it to more sites" y; then
			update_app=y
		else
			update_app=n
		fi
	fi
fi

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
if [ ! -d "apps/$APP" ]; then
	echo "  - Get the app from $REPO ($branch)"
elif [ "$update_app" = y ]; then
	echo "  - Update the app in apps/$APP to the latest $branch"
else
	echo "  - Keep the current version of the app"
fi
declare -A installed=()
for site in "${selected[@]}"; do
	if bench --site "$site" list-apps 2>/dev/null | grep -q "^$APP"; then
		installed[$site]=1
		if [ "$update_app" = y ]; then
			echo "  - Update $site"
		else
			echo "  - $site already has this version, nothing to do"
		fi
	else
		echo "  - Install on $site"
	fi
done
echo "  - Restart the bench if anything changed"
confirm "Go ahead?" y || fail "Stopped. Nothing was changed."

# 4. Get or update the app
if [ -d "apps/$APP" ] && [ "$update_app" = y ]; then
	say "Updating the app"
	git -C "apps/$APP" fetch --quiet --depth 1 "$REPO" "$branch"
	git -C "apps/$APP" checkout --quiet -B "$branch" FETCH_HEAD
	./env/bin/pip install --quiet -e "apps/$APP"
elif [ ! -d "apps/$APP" ]; then
	say "Getting the app"
	bench get-app --branch "$branch" "$REPO"
fi

# 5. Install on the sites
changed=n
for site in "${selected[@]}"; do
	if [ -n "${installed[$site]:-}" ]; then
		[ "$update_app" = y ] || continue
		say "Updating $site"
		bench --site "$site" migrate
		changed=y
	else
		changed=y
		say "Installing on $site"
		bench --site "$site" install-app "$APP"
	fi
done

# 6. Restart
if [ "$changed" = y ] || [ "$update_app" = y ]; then
	say "Restarting"
	if ! bench restart; then
		echo "bench restart did not work for this user. Restart the bench yourself, for example: sudo supervisorctl restart all"
	fi
fi

site_url() {
	./env/bin/python - "$1" <<'PY'
import json, sys
site = sys.argv[1]
config = {}
for path in ("sites/common_site_config.json", f"sites/{site}/site_config.json"):
	try:
		config.update(json.load(open(path)))
	except Exception:
		pass
host = (config.get("host_name") or "").rstrip("/")
if not host:
	domains = [d.get("domain") if isinstance(d, dict) else d for d in config.get("domains") or []]
	host = next((d for d in domains if d), site)
print(host if "://" in host else f"https://{host}")
PY
}

say "Done"
echo "Get your free API key from the WAsal service: https://wasal.codexters.io"
echo
for site in "${selected[@]}"; do
	echo "$site"
	echo "  WAsal Settings: $(site_url "$site")/app/wasal-settings"
done
cat <<EOF

On each site:
  1. Open WAsal Settings (link above) and paste your API key.
  2. Click Connect WhatsApp and scan the QR code from WhatsApp > Linked devices.
  3. Reload the browser with Ctrl+Shift+R.
EOF
