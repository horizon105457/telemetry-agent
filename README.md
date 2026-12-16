# Linux telemetry Agent 与 Receiver

同一源码构建两个可独立安装的 deb。使用 dpkg-buildpackage -us -uc -b。
采集设备安装 telemetry-agent，开发机按需安装 telemetry-receiver。包配置服务以便开机启动；
本次会话可用 systemctl start 启动对应服务。前台入口 telemetry-agent、telemetry-receiver
均支持 --help；两者读取进程环境，systemd 单元通过 EnvironmentFile 加载配置。

Agent 的 /etc/telemetry-agent/telemetry-agent.conf 默认只提供本地 JSON API。
设置 TELEMETRY_HUB_URL=http://192.0.2.10:9100/telemetry 启用上报（替换示例地址）。
两台设备分别设置 TELEMETRY_HOST_ALIAS=robot-a 和 robot-b，否则使用主机名。别名只用于设备索引，原始样本的 device_info.hostname 仍可能包含实际主机名。
TELEMETRY_INTERVAL 默认为 5 秒，TELEMETRY_LOCAL_BIND_HOST/PORT 默认为 127.0.0.1/9101。
先发布本地快照，再交给后台发送线程；发送忙时只保留最新待发快照。
GET /health 返回服务状态；GET /metrics 返回最新原始快照，尚未采样时返回 503。

Receiver 配置在 /etc/telemetry-receiver/telemetry-receiver.conf。
TELEMETRY_BIND_HOST 和 TELEMETRY_BIND_PORT 默认 127.0.0.1 和 9100。跨设备使用时
选择开发机的可信局域网地址并重启对应服务。HTTP API 本身不认证，host 是设备标识；
需要认证和 TLS 时使用受控入口。示例查询：

    curl http://192.0.2.10:9100/api/devices
    curl http://192.0.2.10:9100/api/raw/robot-b

POST /telemetry 接受最多 64 KiB 的 1.5 JSON，支持扩展指标。成功 200，格式错误 400，
版本不支持 422，超限 413。GET /health 返回进程状态；未知设备或路径返回 JSON 404。
列表按 host 排序，含 connection_state、last_seen（UTC）、age_seconds 和 sample_status。
详情含相同的接收状态及完整 sample。最近一次有效上报距今达到 TELEMETRY_OFFLINE_AFTER
（默认 20 秒）即 offline，仍可查询最后样本；同名再上报即恢复。
达到 TELEMETRY_FORGET_AFTER（默认 86400 秒）移除。非法上报不刷新时间。
记录仅在内存中，重启后等设备重新登记。两阈值使用接收端单调钟，独立于设备时间。

## 升级和双设备测试

从早于 0.1+r4 的旧版升级时，Debian 会把 /etc/rkrobot/telemetry-agent.conf 迁移到当前组件配置目录。

从 [Releases](https://github.com/horizon105457/telemetry-agent/releases) 下载两个 deb 和 SHA256SUMS，
在同一目录运行 `sha256sum -c SHA256SUMS`。采集端只需安装 agent，接收端按需安装 receiver。
两个包均为 Architecture: all。默认仅监听回环地址。

在仓库根目录运行以下命令，测试包内容、服务安装钩子、双设备上报、离线及恢复。
测试使用临时回环端口，无需启动系统服务。

```sh
dpkg-buildpackage -us -uc -b
sh tests/packages.sh ..
```

推送 main、提交 PR 和手动触发均执行构建与测试。发布标签应与 debian/changelog
版本一致，例如 v0.2.0。Ubuntu 24.04 amd64 与 arm64 原生运行器验证同一批文件后，
标签推送才会创建 Release 并上传这两个包和 SHA256SUMS。

## 来源与许可

agent/ 源自 hexbot-auto-deploy 提交 4809defece530653b8684ff8e47fe56255d55308 的
modules/03-telemetry/agent；本地修改了配置、快照发布和发送调度。Receiver 为此组件
实现的 1.5 接收端。两个包均保留 MIT License 和 Copyright (c) 2026 CM5 Robot Team。
