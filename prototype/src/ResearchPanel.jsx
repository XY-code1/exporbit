import {useState} from 'react'
import {Check, CircleNotch, MagnifyingGlass, Plus, Warning, X, ShieldCheck} from '@phosphor-icons/react'

const RUN_STATUS_LABEL = {
  SUCCESS: '全部来源成功',
  PARTIAL_SUCCESS: '部分来源失败',
  FAILED: '本次研究失败',
  RUNNING: '进行中',
}
const RUN_STATUS_TONE = {SUCCESS: 'green', PARTIAL_SUCCESS: 'amber', FAILED: 'red', RUNNING: 'blue'}

/**
 * 研究面板。
 *
 * 视觉上必须让人分清两件事：
 * - 待确认候选（candidate）还不是证据，需要人做决定；
 * - 只有接受之后才进入证据链。
 */
export function ResearchPanel({state, toast, providerCodes, stage = 'all'}) {
  const {questions, runs, candidates, loading, researching, error, reload, addQuestion, removeQuestion, research, decide} = state
  const [newQuestion, setNewQuestion] = useState('')
  const [busy, setBusy] = useState('')

  const submitQuestion = async () => {
    const text = newQuestion.trim()
    if (!text) return
    try {
      await addQuestion(text)
      setNewQuestion('')
    } catch (e) {
      toast?.(e.message)
    }
  }

  const runResearch = async questionId => {
    setBusy('research')
    const run = await research({question_id: questionId, provider_codes: providerCodes || []})
    if (run) {
      if (run.status === 'SUCCESS') toast?.(`研究完成，产生 ${run.candidates.length} 条待确认候选`)
      else if (run.status === 'PARTIAL_SUCCESS') toast?.(`部分来源失败：成功 ${run.succeeded_count} 个、失败 ${run.failed_count} 个`)
      else toast?.('本次研究未取得结果，来源均不可用')
    }
    setBusy('')
  }

  const decideCandidate = async (candidateId, nextState) => {
    setBusy(candidateId)
    try {
      await decide(candidateId, nextState)
      toast?.(nextState === 'ACCEPTED' ? '已采纳为证据' : '已拒绝该候选')
    } catch (e) {
      toast?.(e.message)
    } finally {
      setBusy('')
    }
  }

  return <>
    {error && <div className="formerror" role="alert"><Warning/>{error}
      <button className="textbutton" onClick={reload}>重试</button>
    </div>}

    {(stage === 'questions' || stage === 'all') && <><div className="block"><h3>业务问题 · {questions.length} 条</h3></div>
    {questions.length === 0
      ? <div className="empty"><MagnifyingGlass/><h3>尚无业务问题</h3><p>先记录一个具体的业务问题，研究才有明确目标。</p></div>
      : <div className="questions">{questions.map((question, index) => <div className="question" key={question.id}>
          <span>{index + 1}</span>
          <b>{question.text}</b>
          <i className="pill gray">{question.status}</i>
          <button
            className="secondary"
            disabled={busy === 'research'}
            onClick={() => runResearch(question.id)}
          >研究</button>
          <button onClick={() => removeQuestion(question.id)} aria-label={`删除问题 ${index + 1}`}><X/></button>
        </div>)}</div>}

    <div className="qadd">
      <input
        value={newQuestion}
        onChange={event => setNewQuestion(event.target.value)}
        placeholder="添加业务问题"
      />
      <button className="secondary" onClick={submitQuestion}><Plus/>添加</button>
    </div></>}

    {(stage === 'discovery' || stage === 'all') && <><div className="block">
      <h3>待确认候选 · {candidates.length} 条</h3>
      <small>候选还不是证据。接受后才会写入证据链，并保留来源与快照哈希。</small>
    </div>
    {loading && !candidates.length
      ? <div className="empty"><CircleNotch className="spin"/><h3>正在读取候选</h3></div>
      : candidates.length === 0
        ? <div className="empty"><ShieldCheck/><h3>没有待确认候选</h3><p>运行研究后会在这里出现候选，由你决定是否采纳。</p></div>
        : <div className="results">{candidates.map(item => <article key={item.id}>
            <small>
              {item.source_category}
              <i className={`pill ${item.is_demo ? 'amber' : 'gray'}`}>{item.provider_mode}</i>
              {item.is_demo && <i className="pill amber">DEMO</i>}
              <i className="pill blue">待确认</i>
            </small>
            <div className="candidate-meta">
              {item.meta?.content_type && <span>{item.meta.content_type}</span>}
              {item.meta?.author && <span>{item.meta.author}</span>}
              {typeof item.meta?.voteup === 'number' && <span>高赞 {item.meta.voteup}</span>}
              {typeof item.meta?.comments === 'number' && <span>评论 {item.meta.comments}</span>}
              {item.meta?.authority && <span>权威等级 {item.meta.authority}</span>}
              {item.meta?.model && <span>{item.meta.model}</span>}
            </div>
            <h3>{item.title}</h3>
            <p>{item.captured_text.slice(0, 220)}{item.captured_text.length > 220 ? '…' : ''}</p>
            <footer>
              <span>哈希 {item.content_hash.slice(0, 8)}</span>
              {item.canonical_url && <a href={item.canonical_url} target="_blank" rel="noreferrer">知乎原文</a>}
              <span className="candidateactions">
                <button className="primary" disabled={busy === item.id} onClick={() => decideCandidate(item.id, 'ACCEPTED')}>
                  {busy === item.id ? <CircleNotch className="spin"/> : <Check/>}采纳为证据
                </button>
                <button className="secondary" disabled={busy === item.id} onClick={() => decideCandidate(item.id, 'REJECTED')}>
                  <X/>拒绝
                </button>
              </span>
            </footer>
          </article>)}</div>}</>}

    {(stage === 'plan' || stage === 'all') && (runs.length > 0 ? <>
      <div className="block"><h3>研究记录 · {runs.length} 次</h3></div>
      <div className="runs">{runs.map(run => <article key={run.id}>
        <div className="riskhead">
          <i className={`pill ${RUN_STATUS_TONE[run.status] || 'gray'}`}>{RUN_STATUS_LABEL[run.status] || run.status}</i>
          <b>{run.query}</b>
        </div>
        <small>
          来源 {run.provider_count} 个 · 成功 {run.succeeded_count} · 失败 {run.failed_count}
          {run.finished_at ? ` · ${new Date(run.finished_at).toLocaleString()}` : ''}
        </small>
        {run.provider_results.length > 0 && <ul className="provideroutcomes">
          {run.provider_results.map(outcome => <li key={outcome.provider_code}>
            <b>{outcome.provider_code}</b>
            <i className={`pill ${outcome.status === 'SUCCEEDED' ? 'green' : outcome.status === 'SKIPPED' ? 'gray' : 'red'}`}>
              {outcome.status}
            </i>
            {outcome.is_demo && <i className="pill amber">DEMO</i>}
            {outcome.error_code && <small>{outcome.error_code}</small>}
          </li>)}
        </ul>}
      </article>)}</div>
    </> : <div className="empty"><MagnifyingGlass/><h3>尚无研究记录</h3><p>先选择一个业务问题并运行研究，系统会按真实 Provider 状态记录执行结果。</p></div>)}
  </>
}
