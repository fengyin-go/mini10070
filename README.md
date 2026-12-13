# 合同条款审阅台

法务围绕合同条款做风险标注与相似条款比对，低置信度条款转人工复核，复核结论会回到下一次抽取。

界面使用 React + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 React + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8070/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5243/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8070`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 合同登记 | `contract` | 合同 | 合同编号、合同名称、签约方 |
| 条款抽取 | `clause` | 条款 | 条款编号、合同编号、条款类型 |
| 条款模板 | `template` | 条款模板 | 模板编号、模板名称、条款类型 |
| 风险标注 | `risk` | 风险标注 | 标注编号、条款编号、风险等级 |
| 相似条款 | `similar` | 相似条款 | 相似编号、条款编号、对比条款 |
| 法务复核 | `review` | 复核单 | 复核单号、条款编号、复核人 |
| 法务意见 | `opinion` | 意见单 | 意见编号、合同编号、意见类型 |
| 版本比对 | `version` | 版本 | 版本编号、合同编号、版本号 |
| 模型版本 | `model` | 模型版本 | 版本编号、模型名称、样本数量 |
| 标注样本 | `labelsample` | 标注样本 | 样本编号、条款类型、样本原文 |
| 审查规则 | `rule` | 审查规则 | 规则编号、规则名称、触发条件 |
| 签署提醒 | `signremind` | 签署提醒 | 提醒编号、合同编号、提醒对象 |
| 签约方 | `party` | 签约方 | 签约方编号、单位名称、统一代码 |
| 履行期限 | `term` | 履行期限 | 期限编号、合同编号、履行事项 |
| 义务清单 | `obligation` | 义务 | 义务编号、合同编号、义务内容 |
| 变更记录 | `changerec` | 变更记录 | 变更编号、合同编号、变更条款 |
| 争议条款 | `dispute` | 争议条款 | 争议编号、合同编号、争议类型 |
| 合同归档 | `archive` | 归档单 | 归档单号、合同编号、归档内容 |
| 审阅日志 | `auditlog` | 审阅日志 | 日志编号、合同编号、审阅动作 |
| 审阅指标 | `metric` | 审阅指标 | 指标编号、统计周期、自动通过率 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 工作台使用

分类器在本机用带标签的反馈样本构建 TF-IDF 向量，按余弦相似度寻找邻近样本。样本不足或类别分数接近时转人工复核，复核记录会进入后续预测。无需模型密钥。
