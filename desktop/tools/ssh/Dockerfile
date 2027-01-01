# Serveur SSH jetable et PC qui s'y connecte, pour tools/essai_ssh.py. Écoute seulement ce poste.
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server openssh-client ca-certificates && rm -rf /var/lib/apt/lists/* /etc/ssh/ssh_host_* && mkdir -p /run/sshd \
 && useradd -m -s /bin/sh alex && echo 'alex:ssh-alex' | chpasswd
ARG UID=1000
RUN id -un $UID 2>/dev/null | grep -q alex && usermod -u 4000 alex && chown -R 4000 /home/alex; useradd -m -u $UID pc
