FROM mcr.microsoft.com/devcontainers/base:ubuntu

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv \
    && rm -rf /var/lib/apt/lists/*

# Install Claude Code with the native installer at image-build time.
# Run as the non-root "vscode" user so the binary lands in /home/vscode/.local/bin.
# Pre-create Kasblik's folders so the named volumes mounted there are owned by vscode.
USER vscode
RUN curl -fsSL https://claude.ai/install.sh | bash \
    && mkdir -p -m 700 /home/vscode/.config/kasblik /home/vscode/.local/share/kasblik

# Make the natively-installed claude binary available on the PATH.
ENV PATH="/home/vscode/.local/bin:${PATH}"

USER root
