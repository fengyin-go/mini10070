import { useCallback, useEffect, useState } from 'react'

import { request } from '@/api/client'

type Neighbour = { score: number; label: string; sample: string }

type Prediction = {
  id: number
  text: string
  suggested: string | null
  score: number
  example: string | null
  needs_review: boolean
  neighbours: Neighbour[]
  corpus_size: number
  review_ticket: string | null
  reviewed: string | null
}

type RecentPayload = {
  labels: string[]
  corpus_size: number
  feedback_samples: number
  items: Prediction[]
}

export default function TriageView() {
  const [text, setText] = useState('')
  const [clauseNumber, setClauseNumber] = useState('')
  const [labels, setLabels] = useState<string[]>([])
  const [corpusSize, setCorpusSize] = useState(0)
  const [feedbackSamples, setFeedbackSamples] = useState(0)
  const [items, setItems] = useState<Prediction[]>([])
  const [latest, setLatest] = useState<Prediction | null>(null)
  const [message, setMessage] = useState('')
  const [errorMessage, setErrorMessage] = useState('')

  const reload = useCallback(async () => {
    try {
      const response = await request('/api/triage/recent')
      if (!response.ok) throw new Error('分拣记录读取失败')
      const payload: RecentPayload = await response.json()
      setLabels(payload.labels)
      setCorpusSize(payload.corpus_size)
      setFeedbackSamples(payload.feedback_samples)
      setItems(payload.items)
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '分拣记录读取失败')
    }
  }, [])

  useEffect(() => {
    void reload()
  }, [reload])

  async function predict(event: React.FormEvent) {
    event.preventDefault()
    setErrorMessage('')
    setMessage('')
    try {
      const response = await request('/api/triage/predict', {
        method: 'POST',
        body: JSON.stringify({ text, clause_number: clauseNumber || null }),
      })
      if (!response.ok) throw new Error('条款分拣请求失败')
      const payload: Prediction = await response.json()
      setLatest(payload)
      setMessage(payload.needs_review ? '置信度不足，已转人工复核' : '已给出条款类型建议')
      await reload()
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '条款分拣请求失败')
    }
  }

  async function review(item: Prediction, label: string) {
    setErrorMessage('')
    setMessage('')
    try {
      const response = await request(`/api/triage/${item.id}/review`, {
        method: 'POST',
        body: JSON.stringify({ label }),
      })
      if (!response.ok) throw new Error('复核结论提交失败')
      const payload: { sample_number: string } = await response.json()
      setMessage(`复核结论已回流为标注样本 ${payload.sample_number}`)
      await reload()
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '复核结论提交失败')
    }
  }

  return (
    <section className="page" data-module="triage">
      <header className="page-head">
        <div>
          <h2>条款分拣</h2>
          <p className="page-desc">
            本机按带标签样本检索相近条款并给出类型建议，置信度不足时转人工复核，复核结论会回到下一次抽取。
          </p>
        </div>
      </header>

      <div className="stat-row">
        <article className="stat-card">
          <span className="stat-label">检索语料条数</span>
          <strong className="stat-value">{corpusSize}</strong>
        </article>
        <article className="stat-card">
          <span className="stat-label">已回流样本</span>
          <strong className="stat-value">{feedbackSamples}</strong>
        </article>
        <article className="stat-card">
          <span className="stat-label">可判定的条款类型</span>
          <strong className="stat-value">{labels.length}</strong>
        </article>
      </div>

      <form className="filter-bar" onSubmit={(event) => void predict(event)}>
        <label className="filter-item">
          <span>条款原文</span>
          <input
            data-testid="triage-text"
            value={text}
            placeholder="粘贴一条条款原文"
            onChange={(event) => setText(event.target.value)}
            required
          />
        </label>
        <label className="filter-item">
          <span>关联条款编号</span>
          <input
            data-testid="triage-clause"
            value={clauseNumber}
            placeholder="可留空"
            onChange={(event) => setClauseNumber(event.target.value)}
          />
        </label>
        <button className="btn primary" data-testid="triage-submit" type="submit">给出类型建议</button>
      </form>

      {latest && (
        <div className="triage-result" data-testid="triage-result">
          <p>
            建议类型：<strong>{latest.suggested ?? '待人工判定'}</strong>
            ，置信度 {latest.score}
            {latest.review_ticket ? `，已生成复核单 ${latest.review_ticket}` : ''}
          </p>
          <ul>
            {latest.neighbours.map((item) => (
              <li key={item.sample}>
                {item.label}（相似度 {item.score}）：{item.sample}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="table-scroll"><table className="data-table">
        <thead>
          <tr>
            <th>条款原文</th>
            <th>建议类型</th>
            <th>置信度</th>
            <th>复核结论</th>
            <th>人工复核</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id} data-testid={`triage-row-${item.id}`}>
              <td>{item.text}</td>
              <td>{item.suggested ?? '待人工判定'}</td>
              <td>{item.score}</td>
              <td>{item.reviewed ?? '—'}</td>
              <td className="row-actions">
                {labels.map((label) => (
                  <button
                    key={label}
                    className="link"
                    type="button"
                    data-testid={`triage-review-${item.id}-${label}`}
                    onClick={() => void review(item, label)}
                  >
                    判为{label}
                  </button>
                ))}
              </td>
            </tr>
          ))}
          {!items.length && (
            <tr>
              <td className="empty-state" colSpan={5}>还没有分拣记录，先粘贴一条条款原文</td>
            </tr>
          )}
        </tbody>
      </table></div>

      <footer className="page-foot">
        <span>共 {items.length} 条分拣记录</span>
        {message && <span className="notice-text">{message}</span>}
        {errorMessage && <span className="error-text">{errorMessage}</span>}
      </footer>
    </section>
  )
}
