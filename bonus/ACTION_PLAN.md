# IoT Bonus — Bash 转 Python 分工计划

## 1. 现在什么情况？

- **已经完成 (~80%)**：`confs/` 下的 YAML 配置齐全，`scripts/deploy.sh` 已经能跑完大部分安装流程，Python 骨架（`scripts/iot_deploy/`）也开了个好头。
- **还差什么 (~20%)**：GitLab 自动创建 `iot/gitops` 项目、初始化 `gitlab-api-token`、以及对接 ArgoCD（`confs/application.yaml`）。
- **顺手要修的 3 个小坑**：
  1. `deploy.sh` 里定义了 `ensure_object_storage_secret`，但**忘了调用**；另外创建 bucket 重复跑了两遍。
  2. `tests/test_commands.py` 第 32 行 `import` 缩进写错了，会导致后面的测试报错。
  3. `commands.py` 里的 `run_command` 报错时没打印错误信息，后面不好排错。

---

## 2. 怎么分工？（互不改同一个文件，不会冲突）

> 原则：只用 Python 自带的标准库（不装额外包）；`kubectl` / `helm` / `git` 照样用命令调用，只把难维护的逻辑（解析、循环、API 请求、密码管理）换成 Python。

| 角色 | 负责内容 | 要写的文件 |
| --- | --- | --- |
| **A（偏基础设施 / Python 新手友好）** | K8s 常用操作封装、PostgreSQL、Valkey、GitLab Helm 部署 | `k8s.py`<br>`infra.py`<br>`gitlab_deploy.py` |
| **B（偏解析与接口 / Python 较熟）** | Garage 对象存储、GitLab API（补完建项目）、ArgoCD 对接 | `garage.py`<br>`gitlab_api.py`<br>`argocd.py` |

---

## 3. 三步走计划

### 第一步：先一起花 30 分钟把公共部分定好（合进 `main`）

- [ ] 修好 `tests/test_commands.py` 的缩进问题，把 garage 的测试单独拆成 `tests/test_garage.py`。
- [ ] 改一下 `commands.py`：让 `run_command` 失败时把报错信息打出来，并支持管道输入（后面建 Secret 要用）。
- [ ] 把版本号、namespace、bucket 列表这些写死的配置统一放到 `config.py`。
- [ ] 确认 `gitlab-api-token` 是脚本自动生成，还是手动提前建好。
- [ ] **A 先把 `k8s.py` 的几个常用小函数写完合并**（建 namespace、查/建 Secret、apply YAML、等 Pod 就绪、进容器执行命令），这样 B 后面就能直接调用。

---

### 第二步：各自开分支，并行开发

#### A 的任务清单
- [ ] **`k8s.py`**：封装上面约定的几个 `kubectl` 常用操作（密码用 `secrets` 模块生成，不改已有的 Secret）。
- [ ] **`infra.py`**：部署并检查 PostgreSQL（跑 `SELECT 1`）和 Valkey（跑 `PING` 返回 `PONG`）。
- [ ] **`gitlab_deploy.py`**：拉取并安装 GitLab Helm Chart，检查 5 个核心服务都启动成功。
- [ ] 给自己写的模块补上基础单元测试。

#### B 的任务清单
- [ ] **`garage.py`**：接着已有的 4 个函数往下写，补完部署 Garage、建 bucket、建 key、授权、以及创建 `gitlab-object-storage` Secret。
- [ ] **`gitlab_api.py`**：用 Python 自带的 `urllib.request` 替代 `curl`，实现查/建 `iot` 组，并补完自动创建 `iot/gitops` 项目。
- [ ] **`argocd.py`**：把 `confs/application.yaml` 部署到 ArgoCD 并检查状态。
- [ ] 给 `garage.py` 和 `gitlab_api.py` 补上单元测试。

---

### 第三步：合并到总入口 & 实测验收

两个人的代码都写完后，一起在 `scripts/deploy.py` 里按顺序串起来：

> 检查工具 → 检查集群 → 建 Namespace 和密码 → 装 PG & Valkey → 装 Garage → 装 GitLab → 建 GitLab 组和项目 → 配 ArgoCD

**验收通过标准（3 条全打勾就算完工）：**
- [ ] 所有单元测试通过。
- [ ] **全新集群**跑一遍 `python3 scripts/deploy.py`，一路绿灯跑到 ArgoCD 同步成功。
- [ ] **再重跑一遍** `python3 scripts/deploy.py`，不报错、不覆盖已有密码（幂等）。

---

## 4. 给 Python 新手的 4 条防踩坑提醒

1. **缩进统一用 4 个空格**，千万别混 Tab（之前修过一次 `garage.py` 的 Tab 问题）。
2. **像写 TypeScript 一样写类型标注**（比如 `def deploy(name: str) -> None:`），编辑器会自动提示，不容易写错。
3. **临时目录用 `with tempfile.TemporaryDirectory() as tmp:`**，代码块结束会自动删掉，不用写 Bash 的 `trap`。
4. **调命令传列表，别拼字符串**：写成 `["kubectl", "get", "pods"]`，不要写成一整段字符串。
