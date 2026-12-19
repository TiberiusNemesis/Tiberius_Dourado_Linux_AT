FROM python:3.12-slim AS base
WORKDIR /app
COPY monte_carlo.py .

FROM base AS monte-carlo
ENTRYPOINT ["python", "-u", "monte_carlo.py", "--mode", "parallel", "--log-file", "/logs/progress.log"]
CMD ["--workers", "4", "--n-tasks", "80", "--chunk-size", "1000000"]

FROM base AS lab
# Os índices do APT ficam disponíveis para simular instalações no laboratório.
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash file less lsof procps psmisc ripgrep util-linux
CMD ["/bin/bash"]
