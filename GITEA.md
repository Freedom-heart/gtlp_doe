# 把 v1.0.0 迁移到实验室 Gitea

目标地址为 `ssh://git@gitea.ffolab.top:2223/DiffOptics/doe-gtlp.git`。数据来自私有仓库，请保持目标仓库私有。提前确认有组织建库或仓库写入权限。

## 方式一　Gitea 直接从 GitHub 拉取

适用条件为目标名称尚未被占用、实验室 Gitea 服务器能连接 GitHub、管理员允许迁移。GitHub 的 Transfer ownership 只用于 GitHub 内部转移。跨平台导入要从 Gitea 发起。

1. 在实验室打开 Gitea，点击右上角「+」→「迁移外部仓库」→「GitHub」。如没有 GitHub 选项，也可以尝试普通 Git 迁移。
2. 填入 `https://github.com/Freedom-heart/gtlp_doe.git`。在 GitHub 为该私有仓库生成短期只读访问令牌，在 Gitea 对应的认证栏填入。仅迁移代码时只授权此仓库内容读取。不要把令牌放入 URL、脚本、聊天或仓库。
3. 所有者选 `DiffOptics`，名称填 `doe-gtlp`，勾选私有。一次性迁移无需开启镜像。分卷、示例和说明都在 Git 中，可跳过 Release 附件。
4. 完成后切换到分支 `release/gtlp-1.0` 或标签 `v1.0.0`，确认根目录有 `run_examples.py` 和 `data/0920/parts/` 下的 5 个文件。需要时将发布分支设为默认分支。原 GitHub 的 main 未更新到此版本。完成后撤销临时令牌。

若同名仓库已经创建（包括空仓库），请保留它，使用下面的方法。Gitea 的迁移入口与认证选项取决于[安装版本及服务端设置](https://github.com/go-gitea/gitea/blob/main/routers/web/repo/migrate.go)。

## 方式二　下载一次，在实验室上传

此方法只导入 v1.0.0 文件快照，适合 Gitea 无外网或目标仓库已存在的情况。不需要 GitHub 令牌、Python 或额外的 GT 附件。

1. 在有 GitHub 访问权限的电脑上下载 [v1.0.0 完整 ZIP](https://github.com/Freedom-heart/gtlp_doe/archive/refs/tags/v1.0.0.zip)，复制到实验室电脑后完整解压。不要只复制脚本。上传前不要修改包内文件。
2. 确认 Gitea 中存在私有仓库 `DiffOptics/doe-gtlp`，电脑已接入内网并配置有写权限的 SSH 密钥。首次连接时向管理员核对 SSH 主机指纹。
3. Windows 安装 Git for Windows，双击根目录的 `upload.cmd`。也可以在 Git Bash 或 Linux 进入根目录运行 `bash upload.sh`。需 Git 2.25+、Bash 和 GNU coreutils。macOS 请先使 GNU sha256sum 在 PATH 中可用。
4. 等待显示「上传成功，远端提交已核对」或提示文件完全一致。在 Gitea 检查以下分支。运行及复算方法见 [README](README.md)。

| 目标仓库状态 | 脚本行为 |
|---|---|
| 空仓库 | 在 main 根目录写入发布文件 |
| 已有默认分支 | 保留原分支和文件，基于默认分支新建 import/gtlp-1.0，将发布包放到 doe-gtlp-1.0/，复核后可在 Gitea 发起合并 |
| 内容已相同 | 提示已存在并退出 |
| 同名导入分支或目录内容不同 | 停止，不覆盖 |

脚本核对 `MANIFEST.sha256`，只上传发布清单和其中列出的文件。不会提交还原后的大 CSV、虚拟环境或新输出。分卷可在目标仓库用 `python restore_gt.py` 还原。若校验失败，请在新目录重新解压 ZIP。若推送受保护分支、服务器大小限制或 SSH 权限阻止，请联系管理员核对设置。不要强制推送。

## 方式三　内网电脑能同时访问两个站点并希望保留提交历史

在空目录执行以下命令。适用于已有的空 Gitea 仓库。已有代码时，请把最后一行的目标改成未占用的分支，例如 `HEAD:refs/heads/import/gtlp-history`，并先确认合并方式。

```bash
git clone --single-branch --branch release/gtlp-1.0 https://github.com/Freedom-heart/gtlp_doe.git
cd gtlp_doe
git remote add lab ssh://git@gitea.ffolab.top:2223/DiffOptics/doe-gtlp.git
git push lab HEAD:refs/heads/main
```
