FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

WORKDIR /app
COPY LICENSE NOTICE ./
RUN mkdir -p /data/studio && chown 10001:10001 /data/studio
COPY agent_eval/*.py agent_eval/demo.json agent_eval/order.json agent_eval/swarm.json agent_eval/team.json agent_eval/model_demo.json agent_eval/language_demo.json ./agent_eval/
COPY agent_eval/adapters/*.py ./agent_eval/adapters/
COPY agent_eval/datasets/cli-regression.json agent_eval/datasets/creative-prompts.json ./agent_eval/datasets/
COPY agent_eval/ui/index.html agent_eval/ui/style.css agent_eval/ui/app.js agent_eval/ui/history.js agent_eval/ui/logo.svg \
     agent_eval/ui/replay.js agent_eval/ui/replay.css agent_eval/ui/models.html agent_eval/ui/models.css agent_eval/ui/models.js \
     agent_eval/ui/shell.js agent_eval/ui/home.js agent_eval/ui/shell.css agent_eval/ui/lab.js agent_eval/ui/lab.css \
     agent_eval/ui/annotation.js agent_eval/ui/annotation.css agent_eval/ui/catalog.js agent_eval/ui/catalog.css ./agent_eval/ui/
USER 10001:10001
STOPSIGNAL SIGINT
ENTRYPOINT ["python", "-B", "-m", "agent_eval"]
CMD ["serve", "--db", "/data/studio/history.sqlite3"]
