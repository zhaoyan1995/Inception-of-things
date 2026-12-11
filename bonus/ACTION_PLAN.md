# IoT Bonus — Bash → Python 迁移与两人并行开发 Action Plan

> 目标：将 `scripts/deploy.sh` 中易错、难维护的逻辑迁移为模块化的 Python 代码（零第三方依赖，仅使用 Python 3.12 标准库），同时把剩余 ~20%（GitLab 项目创建 + ArgoCD 对接）补齐；两人按文件隔离并行推进，最后在 `scripts/deploy.py` 合并。

---

## 一、现状盘点与现存问题

### 已有基础
- **配置层 (`confs/`) 已对齐**：`postgresql.yaml`、`valkey.yaml`、`garage-values.yaml`、`gitlab-values.yaml`、`application.yaml`。
- **Bash 主流程 (`scripts/deploy.sh`, 653 行)**：已跑通约 80%（预检 → Namespace/Secret → PostgreSQL & Valkey → Garage → GitLab Helm 部署 → GitLab Group）。
- **Python 骨架已成型**：
  - `scripts/iot_deploy/config.py`（路径与工具清单）
  - `scripts/iot_deploy/commands.py`（`run_command`、`check_tools`）
  - `scripts/iot_deploy/garage.py`（4 个纯函数解析/拼接逻辑）
  - `scripts/deploy.py`（主入口骨架）

### 动手前需注意的 4 个现存问题
1. **`scripts/deploy.sh` 漏调关键函数且有冗余循环**：
   - `ensure_object_storage_secret`（L327–442）只定义了，**从未被调用**，直接进入了 GitLab 部署。
   - L219–232 与 L309–324 重复执行了两次 `ensure_bucket`。
2. **剩余 ~20% 功能缺口**：
   - `gitlab-api-token` Secret 的创建/初始化方式尚未纳入脚本（需确认自动生成还是前置条件）。
   - `ensure_gitlab_project`（L618–647）的 `404` 创建项目分支未实现。
   - 向 `iot/gitops` 推送初始清单及部署 `confs/application.yaml` 到 ArgoCD 未接入脚本。
3. **`tests/test_commands.py` 缩进错误（L32–37）**：
   - `from iot_deploy.garage import ...` 被误缩进进 `test_check_tools_missing()` 函数体内，导致下方 5 个 garage 测试报 `NameError`。
4. **`scripts/iot_deploy/commands.py` 基础能力待补齐**：
   - `run_command` 失败时未附带 `stderr`，不便于排查 `kubectl` / `helm` 错误。
   - 暂不支持 `stdin`（`input`）传参，后续 `kubectl apply -f -` 和安全传递 Secret 会用到。

---

## 二、重构边界：什么用 Python，什么保留 CLI

| 分类 | 处理方式 | 说明 |
| --- | --- | --- |
| 文本解析与配置拼接 | **迁到 Python** | 替代 `awk`、`jq`、`base64`、`openssl` |
| 幂等 Secret 管理 | **迁到 Python** | `secrets.token_hex(24)` + `json` + `stdin`，避免密码暴露在命令行参数 |
| GitLab REST API | **迁到 Python** | 标准库 `urllib.request` + `json`，替代 `curl --config -` |
| 临时目录与异常处理 | **迁到 Python** | `tempfile.TemporaryDirectory()` 替代 `trap rm -rf`，`try/except` 统一报错 |
| `kubectl` / `helm` / `git` | **继续通过 `run_command` 调用 CLI** | 不引入笨重的 `kubernetes` Python SDK |
| 外部调用入口 | **可选保留极薄 `deploy.sh`** | 最终可精简为 `exec python3 "$SCRIPT_DIR/deploy.py" "$@"` 兼容旧用法 |

> **依赖约束**：`scripts/iot_deploy/` 内**只使用 Python 标准库**，保证在任意评估环境直接 `python3 scripts/deploy.py` 即可运行。

---

## 三、两人并行架构与分工（文件隔离，零冲突）

```text
               [Phase 0: 共同锁定公共底座]
          config.py + commands.py + k8s.py 签名
                            │
        ┌───────────────────┴───────────────────┐
        ▼                                       ▼
   Track A（底座与核心工作负载）          Track B（对象存储 + API + ArgoCD）
   - scripts/iot_deploy/k8s.py            - scripts/iot_deploy/garage.py
   - scripts/iot_deploy/infra.py          - scripts/iot_deploy/gitlab_api.py
   - scripts/iot_deploy/gitlab_deploy.py  - scripts/iot_deploy/argocd.py
   - tests/test_k8s.py                    - tests/test_garage.py
   - tests/test_infra.py                  - tests/test_gitlab_api.py
        └───────────────────┬───────────────────┘
                            ▼
             [Phase 2: scripts/deploy.py 总入口合并]
```

- **Track A（偏 C/C++/TS 风格：规则清晰、命令编排为主）**：负责 `k8s.py`、`infra.py`（PostgreSQL + Valkey）、`gitlab_deploy.py`（GitLab Helm 部署与 5 个 workload 校验）。
- **Track B（偏 Python 进阶：解析、HTTP 客户端与收尾联调）**：负责补齐 `garage.py` 执行层、新增 `gitlab_api.py`（含 `404` 自动建项目）、新增 `argocd.py`。

---

## 四、分阶段 Action Plan

### Phase 0：共同对齐底座与接口契约（约 30–60 分钟，合并到 `main`）

- [ ] **修测试与约定测试命令**：修复 `tests/test_commands.py` 缩进 bug，将 garage 相关测试拆出到 `tests/test_garage.py`；约定统一的测试运行方式（标准库 `python3 -m unittest discover -s tests` 或团队共用 `.venv` + `pytest`）。
- [ ] **增强 `scripts/iot_deploy/commands.py`**：
  - `run_command(args, timeout=60, input_text=None, redact_stderr=False)`：支持 `stdin` 输入；非零退出时在异常中附带 `stderr`（敏感操作开启 `redact_stderr=True`）。
- [ ] **集中常量到 `scripts/iot_deploy/config.py`**：
  - 命名空间：`GITLAB_NAMESPACE = "gitlab"`、`DEV_NAMESPACE = "bonus-dev"`
  - Garage：`GARAGE_GIT_URL`、`GARAGE_GIT_TAG = "v2.4.1"`、`GARAGE_CHART_VERSION = "0.10.2"`、`GARAGE_BUCKETS`、`GARAGE_KEY_NAME = "gitlab-storage"`、`OBJECT_STORAGE_SECRET = "gitlab-object-storage"`
  - GitLab：`GITLAB_CHART_VERSION = "10.6.3"`、`GITLAB_API_URL = "http://127.0.0.1:8180/api/v4"`、`GITLAB_WORKLOADS = [...]`
  - 精简 `REQUIRED_TOOLS`（迁移完成后可移除 `awk`、`jq`、`curl`、`base64`、`openssl`）。
- [ ] **锁定 `scripts/iot_deploy/k8s.py` 公共函数签名**（双方调用契约）：
  ```python
  def check_cluster() -> None: ...
  def ensure_namespace(namespace: str) -> None: ...
  def secret_exists(name: str, namespace: str) -> bool: ...
  def get_secret_field(name: str, namespace: str, field: str) -> str: ...
  def create_secret_from_data(name: str, namespace: str, data: dict[str, str]) -> None: ...
  def ensure_password_secret(name: str, namespace: str) -> None: ...
  def apply_manifest(path: Path) -> None: ...
  def wait_rollout(resource: str, namespace: str, timeout_seconds: int = 300) -> None: ...
  def exec_in_pod(
      namespace: str,
      pod: str,
      cmd: list[str],
      container: str | None = None,
      timeout: int = 60,
  ) -> str: ...
  ```
- [ ] **确认未决事项**：确认 `gitlab-api-token` Secret 的来源（是脚本里通过 `gitlab-rails runner` 自动创建，还是由外部提前创建）。

---

### Phase 1：两条支线并行开发

#### Track A 任务清单（分支如 `feat/k8s-infra`）
- [ ] **实现 `scripts/iot_deploy/k8s.py`**（建议作为第一个 PR 优先合入 `main`，直接给 Track B 用）：
  - `check_cluster()`：`kubectl cluster-info`
  - `ensure_namespace()`：`kubectl create namespace ... --dry-run=client -o yaml` → `kubectl apply -f -`
  - `secret_exists()` / `get_secret_field()` / `create_secret_from_data()`（通过 `stdin` 传 JSON/YAML，不泄露敏感值）
  - `ensure_password_secret()`：用 `secrets.token_hex(24)` 幂等创建并校验 `password` 字段非空
  - `apply_manifest()` / `wait_rollout()` / `exec_in_pod()`
- [ ] **实现 `scripts/iot_deploy/infra.py`**：
  - `deploy_postgresql()`：apply `confs/postgresql.yaml` → rollout `statefulset/gitlab-postgresql` → `psql -U gitlab -d gitlabhq_production -c "SELECT 1;"` 验证
  - `deploy_valkey()`：apply `confs/valkey.yaml` → rollout `statefulset/gitlab-valkey` → `redis-cli PING` 校验返回 `"PONG"`
- [ ] **实现 `scripts/iot_deploy/gitlab_deploy.py`**：
  - `deploy_gitlab()`：使用 `tempfile.TemporaryDirectory()` 拉取并解压 GitLab Chart `10.6.3` → `helm lint` → `helm upgrade --install --wait --timeout 15m` → 校验 5 个 workload rollout（`webservice-default`、`sidekiq-all-in-1-v2`、`gitlab-shell`、`kas`、`gitaly`）
- [ ] **补全单元测试**：`tests/test_k8s.py`、`tests/test_infra.py`（用 `unittest.mock.patch` mock 掉 `run_command`）。

#### Track B 任务清单（分支如 `feat/garage-gitlab-api`）
- [ ] **补全 `scripts/iot_deploy/garage.py` 执行层**（对外暴露 `deploy_and_configure_garage()`）：
  - `deploy_garage()`：`tempfile.TemporaryDirectory()` 中 `git clone --depth 1 --branch v2.4.1` → 校验 Chart 版本 `0.10.2` → `helm lint` → `helm upgrade --install` → rollout `statefulset/garage`
  - `ensure_bucket()` / `ensure_access_key()` / `ensure_bucket_permission()`（复用已有纯函数，消除原 bash 里的重复循环）
  - `ensure_object_storage_secret()`：调用 `parse_garage_credentials()` + `build_s3_config()` + `k8s.create_secret_from_data()`，并在主流程中确保执行
- [ ] **新增 `scripts/iot_deploy/gitlab_api.py`**（对外暴露 `setup_gitlab_repo()`）：
  - 基于标准库 `urllib.request` + `json` 封装轻量 `GitLabClient`（支持 GET/POST 与状态码处理）
  - 读取/校验 `gitlab-api-token` Secret（如确定自动生成则一并实现）
  - 迁移 `ensure_gitlab_group("iot")`
  - **补全 `ensure_gitlab_project("iot", "gitops")`** 的 `404` 创建逻辑（获取 group id 后调用 `POST /api/v4/projects`）
- [ ] **新增 `scripts/iot_deploy/argocd.py`**（对外暴露 `deploy_argocd_app()`）：
  - 初始化/推送 `iot/gitops` 仓库内容（按项目要求）
  - 应用 `confs/application.yaml` 并校验 ArgoCD Application 状态
- [ ] **补全单元测试**：`tests/test_garage.py`、`tests/test_gitlab_api.py`（覆盖 200 / 201 / 404 / 401 / 403 分支）。

---

### Phase 2：主入口合并与端到端验收

- [ ] **在 `scripts/deploy.py` 串联完整流程**：
  ```python
  def main() -> None:
      check_tools(REQUIRED_TOOLS)
      check_cluster()

      for ns in (GITLAB_NAMESPACE, DEV_NAMESPACE):
          ensure_namespace(ns)

      ensure_password_secret("gitlab-postgresql-password", GITLAB_NAMESPACE)
      ensure_password_secret("gitlab-valkey-password", GITLAB_NAMESPACE)

      deploy_postgresql()
      deploy_valkey()
      deploy_and_configure_garage()
      deploy_gitlab()
      setup_gitlab_repo()
      deploy_argocd_app()
  ```
- [ ] （可选）支持命令行参数（如 `--from-step` / `--only`），便于联调后半段时跳过耗时的 Helm 部署。
- [ ] （可选）把 `scripts/deploy.sh` 改为薄封装或归档，避免出现两份代码不同步。
- [ ] **验收检查**：
  - [ ] 所有单元测试离线秒级通过
  - [ ] 全新集群冷启动完整跑通至 ArgoCD 同步
  - [ ] 已部署集群热复跑一次 `deploy.py`，验证幂等性（不覆盖 Secret、不报错）

---

## 五、附：C / C++ / TypeScript → Python 极简对照

- **类型标注 ≈ TypeScript**：照着 TS 写 `def wait_rollout(resource: str, timeout: int = 300) -> None:`，补全和排错体验更好。
- **`with ... as ...` ≈ C++ RAII**：`with tempfile.TemporaryDirectory() as tmp:` 离开缩进块自动清理临时目录，哪怕中间抛异常也会执行。
- **异常 ≈ TS `try/catch`**：不要像 C 那样靠返回 `-1` / `1` 表达错误，直接 `raise RuntimeError("...")`，统一在 `main()` 捕获并退出。
- **缩进铁律**：统一 **4 个空格**，不要混用 Tab（建议在编辑器中开启“Tab 转 4 空格”）。
- **路径与命令参数**：路径统一用 `pathlib.Path` 的 `/` 拼接（`CONFS_DIR / "valkey.yaml"`）；命令统一传 `list[str]`（`["kubectl", "apply", "-f", str(path)]`），不拼 shell 字符串。
