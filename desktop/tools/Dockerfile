# Fabrication du client de bureau (Windows depuis Linux) et essais de la version Linux.
FROM rust:1-slim-trixie
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      clang lld llvm nsis nodejs npm python3 python3-pip pkg-config curl ca-certificates file xz-utils \
      libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev libxdo-dev libssl-dev \
      xvfb xauth dbus-x11 imagemagick x11-apps xdotool openbox \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --break-system-packages --no-cache-dir cargo-xwin \
 && npm install -g --no-audit --no-fund @tauri-apps/cli@2 \
 && rustup target add x86_64-pc-windows-msvc && rustup component add clippy rustfmt
ENV CARGO_HOME=/cache/cargo XWIN_CACHE_DIR=/cache/xwin HOME=/cache/home
WORKDIR /work
