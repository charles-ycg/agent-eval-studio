FROM python:3.13-slim

WORKDIR /app
RUN mkdir -p /data/studio && chown 10001:10001 /data/studio
COPY agent_eval/*.py agent_eval/demo.json agent_eval/order.json agent_eval/swarm.json ./agent_eval/
COPY agent_eval/adapters/*.py ./agent_eval/adapters/
COPY agent_eval/ui/index.html agent_eval/ui/style.css agent_eval/ui/app.js agent_eval/ui/logo.svg ./agent_eval/ui/
USER 10001:10001
STOPSIGNAL SIGINT
ENTRYPOINT ["python", "-B", "-m", "agent_eval"]
CMD ["serve", "--db", "/data/studio/history.sqlite3"]
