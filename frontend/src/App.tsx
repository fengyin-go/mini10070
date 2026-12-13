import { NavLink, Route, Routes } from 'react-router-dom'

import Overview from './views/Overview'
import TriageView from './views/TriageView'
import WorkbenchRoute from './views/WorkbenchRoute'

const navItems = [{ label: "运营概览", path: "/" }, { label: "条款分拣", path: "/triage" }, { label: "合同登记", path: "/contract" }, { label: "条款抽取", path: "/clause" }, { label: "条款模板", path: "/template" }, { label: "风险标注", path: "/risk" }, { label: "相似条款", path: "/similar" }, { label: "法务复核", path: "/review" }, { label: "法务意见", path: "/opinion" }, { label: "版本比对", path: "/version" }, { label: "模型版本", path: "/model" }, { label: "标注样本", path: "/labelsample" }, { label: "审查规则", path: "/rule" }, { label: "签署提醒", path: "/signremind" }, { label: "签约方", path: "/party" }, { label: "履行期限", path: "/term" }, { label: "义务清单", path: "/obligation" }, { label: "变更记录", path: "/changerec" }, { label: "争议条款", path: "/dispute" }, { label: "合同归档", path: "/archive" }, { label: "审阅日志", path: "/auditlog" }, { label: "审阅指标", path: "/metric" }]

export default function App() {

  return (
    <div className="app-shell">
      <aside className="app-side">
        <h1 className="app-title">合同条款审阅台</h1>
        <nav className="nav-list">
          {navItems.map((item) => (
            <NavLink end key={item.path} to={item.path} className="nav-item">
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="app-main">
        <header className="app-head">
          <span className="head-desc">法务围绕合同条款做风险标注与相似条款比对，低置信度条款转人工复核，复核结论会回到下一次抽取。</span>
        </header>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/triage" element={<TriageView />} />
          <Route path="/:moduleKey" element={<WorkbenchRoute />} />
        </Routes>
      </main>
    </div>
  )
}
