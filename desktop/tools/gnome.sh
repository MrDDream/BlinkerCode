# Dans le conteneur de tools/essai_gnome.py : installe le paquet, puis ouvre une session GNOME sans écran.
# systemd tourne pour de vrai, réduit au nécessaire : sans logind, polkit ne sait pas à qui demander le mot de passe.
U=$(id -un 1000)
dpkg -i /b.deb >/dev/null || exit 1
echo "$U:essai" | chpasswd
[ "$1" = trousseau ] && touch /ferme
cat > /s.sh <<'E'
# Avant tout programme : un portail lancé hors d'une session graphique se fige 25 s
systemctl --user start essai-session.target
dbus-update-activation-environment --systemd XDG_CURRENT_DESKTOP XDG_SESSION_TYPE LIBGL_ALWAYS_SOFTWARE GSK_RENDERER
# Trousseau ouvert, comme après une connexion au mot de passe ; refermé pour voir sa question, comme après une connexion automatique
printf essai | gnome-keyring-daemon --unlock --components=secrets >/dev/null 2>&1
[ -f /ferme ] && gdbus call --session -d org.freedesktop.secrets -o /org/freedesktop/secrets -m org.freedesktop.Secret.Service.Lock "['/org/freedesktop/secrets/collection/login']"
cd; pipewire & wireplumber &
gsettings set org.gnome.shell welcome-dialog-last-shown-version 99; gsettings set org.gnome.desktop.interface enable-animations false; gsettings set org.gnome.desktop.interface enable-hot-corners false
gnome-shell --headless --virtual-monitor 1400x900 --unsafe-mode &
for i in $(seq 80); do [ -S $XDG_RUNTIME_DIR/wayland-0 ] && gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.gnome.Shell.Eval 1 >/dev/null 2>&1 && break; sleep .25; done
export WAYLAND_DISPLAY=wayland-0; unset DISPLAY
dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_RUNTIME_DIR
exec python3 /g/gnome_main.py /out
E
printf '[Unit]\nBindsTo=graphical-session.target\nBefore=graphical-session.target\n' > /etc/systemd/user/essai-session.target
cat > /etc/systemd/system/essai.service <<E
[Unit]
Requires=dbus.socket systemd-logind.service
After=dbus.socket systemd-logind.service
[Service]
User=$U
PAMName=login
Environment=XDG_SEAT=seat0 XDG_SESSION_TYPE=wayland XDG_SESSION_CLASS=user XDG_CURRENT_DESKTOP=ubuntu:GNOME LIBGL_ALWAYS_SOFTWARE=1 GSK_RENDERER=cairo LANG=C.UTF-8
ExecStart=bash /s.sh
StandardOutput=append:/out/session.log
StandardError=inherit
E
cat > /etc/systemd/system/essai.target <<E
[Unit]
Requires=essai.service polkit-agent-helper.socket
AllowIsolate=yes
E
# Les protections de ces services demandent des droits que le conteneur n'a pas ; le reste ne sert pas ici
for s in polkit.service polkit-agent-helper@.service accounts-daemon.service; do
  [ -f /usr/lib/systemd/system/$s ] && grep -vE '^(Protect|Private|Restrict|Capability|Ambient|SystemCall|Lock|Memory|NoNew|Device|ReadWrite|ReadOnly|Inaccessible|Bind|Temporary|RemoveIPC|ProcSubset|IPAddress|StateDirectory|Limit)' /usr/lib/systemd/system/$s > /etc/systemd/system/$s
done
systemctl mask tmp.mount udisks2.service geoclue.service >/dev/null 2>&1
exec /sbin/init --unit=essai.target
