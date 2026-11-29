import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowUp, BarChart3, Bot, Check, CheckCircle2, ChevronRight, CircleDollarSign,
  Clock3, FileSpreadsheet, FileText, Languages, Loader2, Paperclip, Play, Search,
  Sparkles, UploadCloud, X, Zap,
} from 'lucide-react'
import clsx from 'clsx'
import toast from 'react-hot-toast'
import { marketplaceApi, type MarketplaceAgent, type MarketplaceRun } from '../services/api'

const accent: Record<string, { bg: string; text: string; border: string }> = {
  violet: { bg: '#f1ecff', text: '#6842b8', border: '#ddd1fb' },
  burgundy: { bg: '#f9e9ed', text: '#8b1730', border: '#edcbd4' },
  rose: { bg: '#fff0f3', text: '#b6385a', border: '#f3d0da' },
  blue: { bg: '#eaf3ff', text: '#2764a5', border: '#cfdef1' },
  green: { bg: '#e8f6ef', text: '#17724b', border: '#cae8d9' },
}

const capabilityIcon: Record<string, React.ElementType> = {
  extract_pdf: FileText,
  summarize: Sparkles,
  translate: Languages,
  analyze_csv: BarChart3,
}

const examples = [
  'Extract this paper, summarize the key findings, then translate the summary to French.',
  'Analyze this CSV and flag data quality issues and strong correlations.',
  'Summarize this research note into a concise executive brief.',
]

function AgentGlyph({ agent, size = 'md' }: { agent: MarketplaceAgent | { accent?: string; name: string }; size?: 'sm' | 'md' }) {
  const colors = accent[agent.accent || 'burgundy'] || accent.burgundy
  return (
    <div
      className={clsx('flex shrink-0 items-center justify-center rounded-xl border font-display font-bold', size === 'sm' ? 'h-9 w-9 text-[13px]' : 'h-11 w-11 text-[15px]')}
      style={{ background: colors.bg, color: colors.text, borderColor: colors.border }}
    >
      {agent.name.split(/\s+/).map((part) => part[0]).join('').slice(0, 2)}
    </div>
  )
}

function ResultPanel({ run }: { run: MarketplaceRun }) {
  const artifact = run.result?.final_artifact
  if (!artifact) return null
  const findings = artifact.key_findings as string[] | undefined
  const analysis = artifact.type === 'data_analysis'

  return (
    <section className="overflow-hidden rounded-[20px] border border-[#e6d8dc] bg-white shadow-[0_22px_55px_-38px_rgba(75,24,41,.6)]">
      <div className="flex items-center justify-between border-b border-[#f0e7e9] bg-[linear-gradient(110deg,#fff,#fff8fa)] px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#e8f6ef] text-[#17724b]"><CheckCircle2 size={18} /></div>
          <div><h2 className="text-[15px] font-bold text-[#241b1f]">Combined result</h2><p className="text-[11px] text-slate-500">Built from {run.steps.length} connected agent output{run.steps.length === 1 ? '' : 's'}</p></div>
        </div>
        <span className="rounded-full border border-[#cbe7da] bg-[#edf8f3] px-2.5 py-1 text-[10px] font-bold uppercase tracking-[.08em] text-[#17724b]">Complete</span>
      </div>
      <div className="p-5">
        {artifact.translation && <p className="whitespace-pre-wrap text-[14px] leading-7 text-[#344054]">{String(artifact.translation)}</p>}
        {artifact.summary && <p className="text-[14px] leading-7 text-[#344054]">{String(artifact.summary)}</p>}
        {findings && findings.length > 1 && (
          <div className="mt-5 grid gap-2.5">
            {findings.slice(0, 5).map((finding, index) => (
              <div key={index} className="flex gap-3 rounded-xl border border-[#eee6e8] bg-[#fcfafb] px-3.5 py-3 text-[12px] leading-5 text-slate-600">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#f4e7eb] text-[9px] font-bold text-[#8b1730]">{index + 1}</span>{finding}
              </div>
            ))}
          </div>
        )}
        {analysis && (
          <div>
            <div className="grid grid-cols-3 gap-3">
              {[['Rows', artifact.rows], ['Columns', artifact.columns], ['Quality', `${artifact.quality_score}%`]].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-[#e8e1e3] bg-[#fcfafb] p-3"><p className="text-[10px] font-bold uppercase tracking-[.08em] text-slate-400">{label}</p><p className="mt-1 text-xl font-bold text-[#2a2024]">{String(value)}</p></div>
              ))}
            </div>
            <p className="mt-4 text-[12px] text-slate-600"><strong>Columns:</strong> {(artifact.column_names as string[]).join(', ')}</p>
            {Object.keys((artifact.missing_values as object) || {}).length > 0 && <p className="mt-2 text-[12px] text-amber-700"><strong>Missing values:</strong> {JSON.stringify(artifact.missing_values)}</p>}
          </div>
        )}
        {artifact.type === 'document_text' && (
          <div><h3 className="font-display text-xl text-[#2a2024]">{String(artifact.title)}</h3><p className="mt-2 text-[12px] text-slate-500">{String(artifact.pages)} pages · {Number(artifact.characters).toLocaleString()} characters · {String(artifact.sections?.length || 0)} sections detected</p><p className="mt-4 line-clamp-6 whitespace-pre-wrap text-[13px] leading-6 text-slate-600">{String(artifact.abstract || artifact.text)}</p></div>
        )}
      </div>
    </section>
  )
}

export default function Marketplace() {
  const [agents, setAgents] = useState<MarketplaceAgent[]>([])
  const [request, setRequest] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [run, setRun] = useState<MarketplaceRun | null>(null)
  const [planning, setPlanning] = useState(false)
  const [approving, setApproving] = useState(false)
  const [agentQuery, setAgentQuery] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => { marketplaceApi.agents().then(setAgents).catch(() => toast.error('Could not load the agent registry')) }, [])

  useEffect(() => {
    if (!run || !['queued', 'running'].includes(run.status)) return
    const timer = window.setInterval(async () => {
      try {
        const next = await marketplaceApi.run(run.id)
        setRun(next)
        if (next.status === 'completed' || next.status === 'failed') window.clearInterval(timer)
      } catch { window.clearInterval(timer) }
    }, 450)
    return () => window.clearInterval(timer)
  }, [run?.id, run?.status])

  const visibleAgents = useMemo(() => {
    const query = agentQuery.trim().toLowerCase()
    return agents.filter((agent) => !query || `${agent.name} ${agent.description} ${agent.capabilities.join(' ')}`.toLowerCase().includes(query))
  }, [agents, agentQuery])

  const makePlan = async () => {
    if (!request.trim()) return toast.error('Describe the outcome you want')
    setPlanning(true)
    setRun(null)
    try { setRun(await marketplaceApi.plan(request, files)) }
    catch (error: any) { toast.error(error.response?.data?.detail || 'Could not build the plan') }
    finally { setPlanning(false) }
  }

  const approve = async () => {
    if (!run) return
    setApproving(true)
    try { setRun(await marketplaceApi.approve(run.id)) }
    catch (error: any) { toast.error(error.response?.data?.detail || 'Could not start this run') }
    finally { setApproving(false) }
  }

  const reset = () => { setRun(null); setRequest(''); setFiles([]) }

  return (
    <div className="space-y-6 pb-12">
      <section className="relative overflow-hidden rounded-[26px] border border-[#eadde1] bg-[linear-gradient(120deg,#fff_0%,#fff8fa_58%,#faedf1_100%)] px-6 py-7 shadow-[0_24px_70px_-52px_rgba(87,26,45,.65)] lg:px-8">
        <div className="pointer-events-none absolute -right-12 -top-20 h-64 w-64 rounded-full border border-[#e7ccd4] opacity-45" />
        <div className="pointer-events-none absolute right-24 top-5 h-28 w-28 rounded-full bg-[#f7e8ec] opacity-70 blur-2xl" />
        <div className="relative flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="mb-3 flex items-center gap-2 text-[10px] font-bold uppercase tracking-[.14em] text-[#9a5365]"><Zap size={12} fill="currentColor" /> PROMPTLY orchestrator</div>
            <h1 className="font-display text-[34px] font-semibold leading-tight tracking-[-.025em] text-[#241b1f]">One request. The right agents.</h1>
            <p className="mt-2 max-w-2xl text-[13px] leading-6 text-slate-600">Describe the outcome, attach your research, and review a transparent plan before any credits are used.</p>
          </div>
          <div className="flex gap-3">
            <div className="rounded-xl border border-white/80 bg-white/70 px-4 py-2.5 shadow-sm backdrop-blur"><p className="text-[9px] font-bold uppercase tracking-[.1em] text-slate-400">Live agents</p><p className="mt-0.5 text-lg font-bold text-[#8b1730]">{agents.length}</p></div>
            <div className="rounded-xl border border-white/80 bg-white/70 px-4 py-2.5 shadow-sm backdrop-blur"><p className="text-[9px] font-bold uppercase tracking-[.1em] text-slate-400">Registry</p><p className="mt-1 text-[12px] font-bold text-[#2d2528]">Capability matched</p></div>
          </div>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.65fr)_minmax(280px,.75fr)]">
        <div className="space-y-6">
          <section className="rounded-[22px] border border-[#e8dce0] bg-white p-5 shadow-[0_20px_55px_-42px_rgba(68,23,38,.62)] lg:p-6">
            <div className="mb-4 flex items-center justify-between"><div><h2 className="text-[15px] font-bold text-[#271e22]">What should PROMPTLY do?</h2><p className="mt-1 text-[11px] text-slate-500">Natural language is enough. The orchestrator handles the routing.</p></div>{run && <button onClick={reset} className="flex items-center gap-1.5 text-[11px] font-semibold text-[#8b1730]"><X size={12} /> New request</button>}</div>
            <div className="overflow-hidden rounded-[17px] border border-[#ddcdd2] bg-[#fffdfd] transition focus-within:border-[#b97787] focus-within:shadow-[0_0_0_3px_rgba(139,23,48,.08)]">
              <textarea
                value={request}
                onChange={(event) => setRequest(event.target.value)}
                disabled={Boolean(run)}
                placeholder="e.g. Extract the attached paper, summarize its key findings, then translate the summary to French."
                className="min-h-[126px] w-full resize-none bg-transparent px-4 py-4 text-[14px] leading-6 text-[#2d2528] outline-none placeholder:text-slate-400 disabled:opacity-70"
              />
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#f0e8ea] bg-[#fcfafb] px-3 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <input ref={inputRef} type="file" multiple accept=".pdf,.csv,application/pdf,text/csv" className="hidden" onChange={(event) => setFiles(Array.from(event.target.files || []))} />
                  <button disabled={Boolean(run)} onClick={() => inputRef.current?.click()} className="flex items-center gap-2 rounded-lg border border-[#e6dce0] bg-white px-3 py-2 text-[11px] font-semibold text-slate-600 transition hover:border-[#cfaeb7] hover:text-[#8b1730] disabled:opacity-50"><Paperclip size={13} /> Attach PDF or CSV</button>
                  {files.map((file) => <span key={file.name} className="flex max-w-[220px] items-center gap-1.5 rounded-lg bg-[#f5e9ec] px-2.5 py-2 text-[10px] font-semibold text-[#7e2b40]"><FileText size={11} /><span className="truncate">{file.name}</span></span>)}
                </div>
                <button disabled={planning || Boolean(run) || !request.trim()} onClick={makePlan} className="flex items-center gap-2 rounded-xl bg-[#8b1730] px-4 py-2.5 text-[11px] font-bold text-white shadow-[0_12px_24px_-16px_rgba(122,27,46,.9)] transition hover:bg-[#741326] disabled:cursor-not-allowed disabled:opacity-45">{planning ? <Loader2 size={13} className="animate-spin" /> : <ArrowUp size={13} />} Build plan</button>
              </div>
            </div>
            {!run && <div className="mt-4 flex flex-wrap gap-2">{examples.map((example) => <button key={example} onClick={() => setRequest(example)} className="rounded-full border border-[#eee4e7] bg-[#fcfafb] px-3 py-1.5 text-[10px] text-slate-500 transition hover:border-[#d7bac2] hover:text-[#8b1730]">{example}</button>)}</div>}
          </section>

          {run && (
            <section className="rounded-[22px] border border-[#e8dce0] bg-white p-5 shadow-[0_20px_55px_-42px_rgba(68,23,38,.62)] lg:p-6">
              <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div><div className="flex items-center gap-2"><h2 className="text-[15px] font-bold text-[#271e22]">Execution plan</h2><span className={clsx('rounded-full px-2.5 py-1 text-[9px] font-bold uppercase tracking-[.08em]', run.status === 'awaiting_approval' ? 'bg-[#fff4dd] text-[#8c5b08]' : run.status === 'completed' ? 'bg-[#e8f6ef] text-[#17724b]' : run.status === 'failed' ? 'bg-red-50 text-red-600' : 'bg-[#edf2ff] text-[#315a9b]')}>{run.status.replace('_', ' ')}</span></div><p className="mt-1 text-[11px] text-slate-500">Selected by capability, input compatibility, and cost.</p></div>
                <div className="flex items-center gap-3 rounded-xl border border-[#eadde1] bg-[#fffafb] px-3.5 py-2"><CircleDollarSign size={16} className="text-[#8b1730]" /><div><p className="text-[9px] uppercase tracking-[.08em] text-slate-400">Credit quote</p><p className="text-[14px] font-bold text-[#2d2528]">{run.credits.toFixed(1)} credits</p></div></div>
              </div>
              <div className="space-y-2.5">
                {run.steps.map((step, index) => {
                  const Icon = capabilityIcon[step.capability] || Bot
                  const matchedAgent = agents.find((agent) => agent.id === step.agent_id) || { name: step.agent_name, accent: 'burgundy' }
                  return (
                    <div key={step.id} className={clsx('relative rounded-[16px] border p-4 transition', step.status === 'running' ? 'border-[#c8b1ef] bg-[#fbf9ff]' : step.status === 'completed' ? 'border-[#cde6da] bg-[#fbfefc]' : 'border-[#ebe2e5] bg-[#fefdfd]')}>
                      <div className="flex gap-3.5">
                        <div className="relative"><AgentGlyph agent={matchedAgent} size="sm" />{step.status === 'completed' && <span className="absolute -bottom-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-[#1f8a5c] text-white ring-2 ring-white"><Check size={9} /></span>}{step.status === 'running' && <span className="absolute -bottom-1 -right-1 h-4 w-4 animate-spin rounded-full border-2 border-[#6946ac] border-t-transparent bg-white ring-2 ring-white" />}</div>
                        <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center justify-between gap-2"><div className="flex items-center gap-2"><span className="text-[9px] font-bold uppercase tracking-[.1em] text-slate-400">Step {index + 1}</span><ChevronRight size={10} className="text-slate-300" /><span className="text-[10px] font-semibold text-[#8b1730]">{step.agent_name}</span></div><span className="text-[10px] font-semibold text-slate-500">{step.credits} credits</span></div><h3 className="mt-1 text-[13px] font-bold text-[#2d2528]">{step.title}</h3><p className="mt-1.5 text-[10.5px] leading-4 text-slate-500">{step.selection_reason}</p><div className="mt-2.5 flex items-center gap-2 text-[9.5px] text-slate-400"><span className="rounded bg-white px-1.5 py-0.5 ring-1 ring-[#eee4e7]">{step.input_type}</span><ChevronRight size={10} /><span className="rounded bg-white px-1.5 py-0.5 ring-1 ring-[#eee4e7]">{step.output_type}</span>{step.depends_on.length > 0 && <span className="ml-1 font-semibold text-[#7b5aa8]">uses previous output</span>}</div></div>
                      </div>
                    </div>
                  )
                })}
              </div>
              {run.status === 'awaiting_approval' && <div className="mt-5 flex flex-col gap-3 rounded-[16px] border border-[#eadde1] bg-[linear-gradient(100deg,#fffafa,#fff4f6)] p-4 sm:flex-row sm:items-center sm:justify-between"><div><p className="text-[12px] font-bold text-[#34262b]">Ready for your approval</p><p className="mt-0.5 text-[10.5px] text-slate-500">No credits are used until you start the run.</p></div><button onClick={approve} disabled={approving} className="flex items-center justify-center gap-2 rounded-xl bg-[#8b1730] px-5 py-2.5 text-[11px] font-bold text-white shadow-sm transition hover:bg-[#741326] disabled:opacity-50">{approving ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} fill="currentColor" />} Approve & run · {run.credits.toFixed(1)}</button></div>}
              {run.status === 'failed' && <div className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-[11px] text-red-700">{run.error}</div>}
            </section>
          )}
          {run?.status === 'completed' && <ResultPanel run={run} />}
        </div>

        <aside className="space-y-4">
          <section className="rounded-[22px] border border-[#e8dce0] bg-white p-4 shadow-[0_20px_55px_-42px_rgba(68,23,38,.62)]">
            <div className="flex items-center justify-between px-1"><div><h2 className="text-[14px] font-bold text-[#271e22]">Agent registry</h2><p className="mt-0.5 text-[10px] text-slate-500">Shared, typed, and cost-aware</p></div><span className="flex items-center gap-1.5 text-[9px] font-bold uppercase tracking-[.08em] text-[#17724b]"><span className="h-1.5 w-1.5 rounded-full bg-[#27a66f]" /> Live</span></div>
            <label className="mt-4 flex items-center gap-2 rounded-xl border border-[#e9e0e3] bg-[#fcfafb] px-3 py-2.5"><Search size={13} className="text-slate-400" /><input value={agentQuery} onChange={(event) => setAgentQuery(event.target.value)} placeholder="Find a capability..." className="min-w-0 flex-1 bg-transparent text-[11px] outline-none placeholder:text-slate-400" /></label>
            <div className="mt-3 space-y-2.5">
              {visibleAgents.map((agent) => (
                <div key={agent.id} className="group rounded-[15px] border border-[#eee5e8] bg-[#fffefe] p-3 transition hover:-translate-y-0.5 hover:border-[#dcc5cb] hover:shadow-[0_12px_25px_-20px_rgba(75,24,41,.55)]">
                  <div className="flex gap-3"><AgentGlyph agent={agent} size="sm" /><div className="min-w-0 flex-1"><div className="flex items-center justify-between gap-2"><h3 className="truncate text-[12px] font-bold text-[#2d2528]">{agent.name}</h3><span className="shrink-0 text-[9.5px] font-semibold text-[#8b1730]">{agent.credit_cost} cr</span></div><p className="mt-1 line-clamp-2 text-[9.5px] leading-4 text-slate-500">{agent.description}</p></div></div>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">{agent.capabilities.slice(0, 2).map((item) => <span key={item} className="rounded-md bg-[#f7f3f4] px-1.5 py-1 text-[8.5px] font-semibold text-[#79646b]">{item.replace(/_/g, ' ')}</span>)}<span className="ml-auto flex items-center gap-1 text-[8.5px] text-slate-400"><Clock3 size={9} /> {agent.latency}</span></div>
                </div>
              ))}
            </div>
          </section>
          <section className="rounded-[18px] border border-dashed border-[#d9c5cb] bg-[#fff9fa] p-4"><div className="flex gap-3"><UploadCloud size={18} className="mt-0.5 shrink-0 text-[#9c4056]" /><div><p className="text-[11px] font-bold text-[#4a343b]">Real file handoffs</p><p className="mt-1 text-[9.5px] leading-4 text-slate-500">PDF text and CSV analysis are produced on the backend. Dependent agents receive the exact prior artifact.</p></div></div></section>
        </aside>
      </div>
    </div>
  )
}
