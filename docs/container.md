# 在本机用容器运行工作台

在仓库根目录执行以下命令。需要本机 Docker Engine 和 Compose v2。首次构建需要获取官方 Python 基础镜像。工作台可在本地评测已记录的轨迹，镜像不含推理模型、第三方 Agent 框架或用户数据库。

[Dockerfile](../Dockerfile) 固定 Python 3.13 官方镜像的多架构清单摘要。Compose 预留 10 秒启动健康检查进程，请求首页的超时仍为 2 秒。

## Compose

```sh
docker compose up -d --build --wait
docker compose exec studio python -B -m agent_eval score --example handoff --summary
docker compose exec studio python -B -m agent_eval model score --summary --lang zh
```

打开[并行取件](http://127.0.0.1:8765/?example=handoff)，在实验中复核 `HO-01` 的第 2、4 个事件。CLI 应列出 `binding (fail) #2 #4`。该案例预设了错误交接，用来确认评测规则能识别问题。

用当前源码构建后，还可打开[基模评测](http://127.0.0.1:8765/models)离线查看两组回答。模型页的导入记录仅在当前预览使用，重评请保留原始文件。下方保存数据集和任务的操作适用于 Agent 实验。

点「导入 JSON」打开自己的测试记录。要保留整组记录，打开「数据集 → 自定义」，点「保存全部用例」，再从列表里发起任务。保存后的记录和报告放在命名卷 `history` 的 `/data/studio/history.sqlite3` 中。同一时间只能有一个工作台使用这个数据库。下面的命令会移除当前 Compose 项目的容器和网络，保留命名卷。

```sh
docker compose down
```

若端口被占用，在启动前设置 `export STUDIO_PORT=8877`，然后使用 [127.0.0.1:8877](http://127.0.0.1:8877/)。浏览器、转发端口和工作台监听端口须一致。请使用数字回环地址，`localhost` 不能通过应用的 Host 检查。

## 临时运行，不保留历史

下面的示例使用单独的桥接网络，并将数据库写入容器临时文件系统。使用一个当前未占用的网络名。前台运行时按 Ctrl+C 停止，再移除自己创建的网络。

```sh
docker build -t agent-eval-studio:local .
docker network create studio-preview-net
docker run --rm --network studio-preview-net \
  --read-only --cap-drop ALL --security-opt no-new-privileges=true \
  --tmpfs /data:rw,nosuid,nodev,noexec,uid=10001,gid=10001,mode=0700 \
  -e AGENT_EVAL_CONTAINER=1 -p 127.0.0.1:8765:8765 agent-eval-studio:local
docker network rm studio-preview-net
```

## 使用边界

- 仅在可信的本机运行。容器用户为 UID 10001，容器内部开启监听以接收端口转发。原生运行保持默认回环监听，请勿在宿主环境设置 `AGENT_EVAL_CONTAINER`。
- 工作台没有用户认证。Host 和 Origin 校验不能隔离同机进程或同网络的容器。请勿共享容器网络、启用主机网络模式、允许直连容器地址或公开转发端口。标准桥接网络允许出站访问。
- 建议使用 Docker Engine 28 或更高版本。较旧的 Docker Engine 在某些环境下可能允许同一二层网络中的其他主机访问发布到回环地址的端口，详见 [Docker 端口发布说明](https://docs.docker.com/engine/network/port-publishing/)。
- 构建时只复制应用代码、界面资源、许可声明和随包示例。请用干净的源码目录构建，导入前清除敏感字段，参阅[安全说明](../SECURITY.md)。

## Local Docker quickstart

The Dockerfile pins the multi-platform image digest. Compose allows 10 seconds for the health-check process, including a 2-second HTTP timeout.

From a clean checkout, run `docker compose up -d --build --wait` and open the [parallel pickups example](http://127.0.0.1:8765/?lang=en&example=handoff). The recorded examples need no model API key. The service runs as UID 10001. A project-scoped volume retains saved datasets and task history across `docker compose down`. The temporary `docker run` example above discards its in-memory database files on exit.

Use a trusted local Docker Engine 28+ and the exact loopback address shown above. Keep the container on a dedicated bridge with no untrusted peers. The workbench has no authentication. Never enable `AGENT_EVAL_CONTAINER` on the host or use host networking.
