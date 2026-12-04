# Replica of the GitHub runner setup used by the Tiny Tapeout workflows
FROM --platform=linux/amd64 ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl wget xz-utils git make jq pandoc iverilog sudo \
    && rm -rf /var/lib/apt/lists/*
# actions/setup-python 3.11 equivalent: one venv per job, like separate CI jobs
RUN curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh \
    && uv python install 3.11
COPY req_test.txt req_tt.txt req_pre.txt /tmp/
RUN for v in test tt pre; do uv venv -q -p 3.11 /opt/py_$v && uv pip install -q --python /opt/py_$v/bin/python pip -r /tmp/req_$v.txt; done
# typst 0.13.1 (docs job) and TinyTapeout's iverilog 13 package (gl_test job)
RUN wget -q https://github.com/typst/typst/releases/download/v0.13.1/typst-x86_64-unknown-linux-musl.tar.xz \
    && tar xf typst-*.tar.xz && mv typst-*/typst /usr/local/bin/ && rm -rf typst-* \
    && wget -q -O /opt/iverilog13.deb https://github.com/TinyTapeout/iverilog/releases/download/v13.0/iverilog_13.0-1_amd64.deb
# Nix with the precheck's pinned KLayout + Magic (tt/precheck/default.nix)
RUN mkdir -p /etc/nix && printf 'build-users-group =\nsandbox = false\nfilter-syscalls = false\nexperimental-features = nix-command\n' > /etc/nix/nix.conf \
    && mkdir -m 0755 /nix && curl -L https://nixos.org/nix/install | USER=root sh -s -- --no-daemon
ENV PATH=/root/.nix-profile/bin:$PATH USER=root
COPY default.nix /opt/precheck/default.nix
RUN cd /opt/precheck && nix-build && nix-shell --run "klayout -v; magic -dnull -noconsole --version"
