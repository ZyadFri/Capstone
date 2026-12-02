import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ArrowLeft, ArrowRight, Bot, Brain, Star, Check, CheckCircle2, Coins, FileText, FlaskConical, Gauge, Loader2, Search, ShieldCheck, Sparkles, WalletCards } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { learningApi, marketplaceApi, type AgentRun, type Discovery, type MarketplaceAgent, type Preferences } from '../services/api'
import { authError } from '../services/authErrors'
import { useWallet, walletChanged } from '../store/wallet'
import { agentPhoto } from '../services/agentPhotos'
import { UtilityOptions, Artifacts, fileAccept, hints } from '../components/UtilityOptions'
import { guidedApi, type GuidedChoice, type GuidedSummary } from '../services/guided'

const defaults: Preferences = {input_type:'auto', max_credits:10, quality_weight:50, speed_weight:30,ranking_mode:'adaptive'}
const panel = 'rounded-[22px] border border-[#e1e1e3] bg-white p-5 shadow-[0_20px_55px_-42px_rgba(68,23,38,.62)] sm:p-7'
const button = 'inline-flex items-center justify-center gap-2 rounded-xl bg-[#8b1730] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#7a1b2e] disabled:cursor-not-allowed disabled:opacity-45'
const secondary = 'inline-flex items-center justify-center gap-2 rounded-xl border border-[#e1e1e3] bg-white px-4 py-2.5 text-sm font-semibold text-[#7a1b2e] hover:bg-[#ffffff] disabled:opacity-40'
const label = 'block text-sm font-semibold text-[#25272c]'
const input = 'w-full rounded-xl border border-[#dadadc] bg-[#fffdfd] px-3 py-2.5 text-sm outline-none focus:border-[#626873]'
const credits = (n: number) => Number(n.toFixed(1)).toLocaleString()
const human = (s: string) => s.replace(/_/g, ' ')
const examples = ['Summarize a research paper and translate the summary to French.', 'Analyze a CSV and find missing values and correlations.', 'Summarize a long text into an executive brief.']

function Page({step, title, subtitle, children}: {step?: number; title: string; subtitle: string; children: ReactNode}) {
  return <div className="mx-auto max-w-[1100px] space-y-6 pb-12">
    <header className="rounded-[26px] border border-[#e1e1e3] bg-gradient-to-br from-white to-[#f6f6f8] p-6 sm:p-8">
      <p className="mb-2 flex items-center gap-2 text-[11px] font-bold uppercase tracking-[.13em] text-[#626873]"><Sparkles size={14}/> PROMPTLY marketplace</p>
      <h1 className="font-display text-3xl font-semibold tracking-tight text-[#25272c] sm:text-4xl">{title}</h1>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">{subtitle}</p>
    </header>
    {step !== undefined && <div className="grid grid-cols-4 gap-2" aria-label="Discovery progress">
      {['Request','Review','Choose agents','Run workflow'].map((name,i)=><div key={name} aria-current={i===step?'step':undefined} className={i===step?'rounded-xl border border-[#8b1730] bg-[#f6f6f8] p-3 text-[#8b1730]':'rounded-xl border border-[#e1e1e3] bg-white p-3 text-slate-500'}><div className="flex items-center gap-2 text-xs font-bold"><span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-[#eaeaec] text-[#8b1730]">{i<step?<Check size={13}/>:i+1}</span><span className="break-words">{name}</span></div></div>)}
    </div>}
    {children}
  </div>
}

function ErrorNote({message}: {message: string}) {
  return message ? <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{message}</p> : null
}
function Loading() { return <div className={panel}><Loader2 className="animate-spin text-[#8b1730]"/> <p className="mt-2 text-sm text-slate-500">Loading…</p></div> }
function Back({to, children}: {to:string; children:ReactNode}) { return <Link to={to} className="inline-flex items-center gap-2 text-sm font-semibold text-[#8b1730]"><ArrowLeft size={15}/>{children}</Link> }
function useDiscovery(id?: string) {
  const [data,setData]=useState<Discovery|null>(null)
  const [error,setError]=useState('')
  useEffect(()=>{let active=true; setData(null);setError(''); if(id) marketplaceApi.discovery(id).then(v=>{if(active)setData(v)}).catch(e=>{if(active)setError(authError(e,'Could not load request'))}); return ()=>{active=false}},[id])
  return {data,error}
}

export default function Marketplace() {
  const navigate=useNavigate()
  const [params]=useSearchParams()
  const editId=params.get('edit')
  const requestedAgent=params.get('agent')
  const [request,setRequest]=useState(params.get('request')||'')
  const [saved,setSaved]=useState<GuidedSummary[]>([])
  useEffect(()=>{guidedApi.list().then(setSaved).catch(()=>{})},[])
  const [preferences,setPreferences]=useState<Preferences>(defaults)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  useEffect(()=>{let active=true;if(editId)marketplaceApi.discovery(editId).then(d=>{if(active){setRequest(d.request);setPreferences(d.preferences)}}).catch(e=>{if(active)setError(authError(e,'Could not load previous request'))});return()=>{active=false}},[editId])
  const setPref=<K extends keyof Preferences>(key:K,value:Preferences[K])=>setPreferences(p=>({...p,[key]:value}))
  async function submit(e:FormEvent){e.preventDefault();if(busy)return;setBusy(true);setError('');try{const d=await marketplaceApi.discover(request.trim(),preferences);navigate('/marketplace/review/'+d.id)}catch(e){setError(authError(e,'Could not interpret your request'))}finally{setBusy(false)}}
  return <Page step={0} title="One request. The right agents." subtitle="Tell us what you want to accomplish and how you value price, quality and speed. Promptly will understand your request first; nothing runs yet.">
    {saved.length>0&&<section className={panel+' space-y-2'}><h2 className="font-semibold text-[#8b1730]">Your saved workflows</h2>{saved.slice(0,5).map(p=><Link key={p.id} to={'/marketplace/guided/'+p.id} className="flex items-center justify-between gap-3 rounded-lg border p-3 text-sm"><span className="min-w-0 truncate">{p.request}</span><span className="shrink-0 font-semibold text-[#8b1730]">{p.completed}/{p.total} · {p.completed===p.total?'View':'Resume'} <ArrowRight className="inline" size={14}/></span></Link>)}</section>}
    <form onSubmit={submit} className="grid gap-5 lg:grid-cols-[1.25fr_1fr]">
      <section className={panel+' space-y-4'}>
        <h2 className="text-lg font-semibold text-[#25272c]">What do you want to achieve?</h2>
        {requestedAgent&&<p className="text-xs text-[#8b1730]">Request started from {requestedAgent.replace(/-/g,' ')}. Confirm your goal to compare compatible agents before running anything.</p>}
        <label className={label} htmlFor="request">Your request</label>
        <textarea id="request" className={input+' min-h-[210px] resize-y leading-6'} value={request} onChange={e=>setRequest(e.target.value)} placeholder="Describe your task in natural language..." required minLength={3} maxLength={10000}/>
        <div className="flex flex-wrap gap-2">{examples.map(example=><button type="button" key={example} onClick={()=>setRequest(example)} className="rounded-full border border-[#e1e1e3] bg-[#fcfafb] px-3 py-2 text-xs text-slate-600 hover:border-[#626873]">{example}</button>)}</div>
        <label className={label} htmlFor="source">Expected input</label>
        <select id="source" className={input} value={preferences.input_type} onChange={e=>setPref('input_type',e.target.value as Preferences['input_type'])}><option value="auto">Detect automatically</option><option value="text">Text</option><option value="pdf">PDF document</option><option value="csv">CSV dataset</option><option value="table">CSV, Excel or JSON</option><option value="image">Image</option><option value="audio">Audio recording</option><option value="zip">ZIP archive</option><option value="file">Any file</option></select>
        <p className="text-xs text-slate-500">Select every agent first, then provide the initial inputs once.</p>
      </section>
      <section className={panel+' space-y-6'}>
        <div><h2 className="text-lg font-semibold text-[#25272c]">Your preferences</h2><p className="mt-1 text-sm text-slate-500">Control how agents are ranked.</p></div>
        <div><label className={label} htmlFor="budget">Maximum price per run (credits)</label><div className="mt-2 flex items-center gap-2"><Coins size={18} className="text-[#8b1730]"/><input id="budget" className={input} type="number" min=".1" max="200" step=".1" required value={preferences.max_credits || ''} onChange={e=>setPref('max_credits',Number(e.target.value))}/></div><p className="mt-2 text-xs text-slate-500">Agents above this limit are excluded, even if they have higher quality.</p></div>
        <div><div className="flex items-center justify-between"><label className={label} htmlFor="quality">Price vs. quality</label><span className="rounded-full bg-[#f6f6f8] px-3 py-1 text-xs font-semibold text-[#8b1730]">{preferences.quality_weight}% quality</span></div><input id="quality" className="mt-3 w-full accent-[#8b1730]" type="range" min="0" max="100" step="5" value={preferences.quality_weight} onChange={e=>setPref('quality_weight',Number(e.target.value))}/><div className="flex justify-between text-xs text-slate-500"><span>Lowest price</span><span>Highest quality</span></div></div>
        <div><div className="flex items-center justify-between"><label className={label} htmlFor="speed">Speed priority</label><span className="text-xs font-semibold text-[#8b1730]">{preferences.speed_weight}%</span></div><input id="speed" className="mt-3 w-full accent-[#8b1730]" type="range" min="0" max="100" step="5" value={preferences.speed_weight} onChange={e=>setPref('speed_weight',Number(e.target.value))}/><div className="flex justify-between text-xs text-slate-500"><span>Flexible</span><span>Fastest response</span></div></div>
        <div className="rounded-xl border border-[#dadadc] bg-[#f6f6f8] p-4"><div className="flex items-center gap-2 font-semibold text-[#8b1730]"><Brain size={19}/> Agent selection policy</div><p className="mt-2 text-xs leading-5 text-slate-600">Adaptive LinUCB learns quality from ratings, and speed and reliability from your runs. Static uses catalog estimates only. Both respect your budget.</p><div className="mt-3 grid grid-cols-2 gap-2">{(['adaptive','static'] as const).map(mode=><button key={mode} type="button" aria-pressed={(preferences.ranking_mode||'static')===mode} className={'rounded-lg border px-3 py-2 text-xs font-semibold '+((preferences.ranking_mode||'static')===mode?'bg-[#8b1730] text-white border-[#8b1730]':'bg-white text-[#8b1730]')} onClick={()=>setPref('ranking_mode',mode)}>{mode==='adaptive'?'Adaptive LinUCB':'Static baseline'}</button>)}</div><Link className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#8b1730]" to="/learning">Explore Learning Lab <ArrowRight size={13}/></Link></div>
        <ErrorNote message={error}/><button disabled={busy||request.trim().length<3} type="submit" className={button+' w-full'}>{busy?<Loader2 size={16} className="animate-spin"/>:<Search size={16}/>} Understand my request <ArrowRight size={16}/></button>
        <p className="text-center text-xs text-slate-500">Discovery does not deduct virtual credits. Your request is sent to the configured OpenAI model for interpretation; no agents are executed.</p>
      </section>
    </form>
  </Page>
}

export function ReviewRequest(){
  const {id}=useParams();const {data,error}=useDiscovery(id);const [busy,setBusy]=useState(false);const [submitError,setSubmitError]=useState('');const navigate=useNavigate()
  async function confirm(){if(!data||busy)return;setBusy(true);setSubmitError('');try{await marketplaceApi.confirm(data.id);navigate('/marketplace/recommendations/'+data.id)}catch(e){setSubmitError(authError(e,'Could not confirm request'))}finally{setBusy(false)}}
  return <Page step={1} title="Is this what you meant?" subtitle="Review the interpreted tasks and your preferences before we recommend any agents.">
    <Back to={id?'/marketplace?edit='+id:'/marketplace'}>Edit your request</Back>
    {error?<ErrorNote message={error}/>:!data?<Loading/>:<section className={panel+' space-y-5'}>
      <div><p className="text-xs font-bold uppercase tracking-wider text-slate-400">Original request</p><p className="mt-2 whitespace-pre-wrap text-sm text-[#25272c]">{data.request}</p></div>
      <div><h2 className="text-lg font-semibold">What Promptly understood</h2><p className="mt-1 text-xs text-slate-500">{data.interpretation.method}</p></div>
      {data.interpretation.summary&&<p className="rounded-xl bg-[#fcf8f9] p-4 text-sm leading-6 text-slate-700">{data.interpretation.summary}</p>}
      {data.interpretation.tasks.length===0?<div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"><p className="font-semibold">{data.interpretation.status==='clarification'?'We need a little more information':'No matching capability'}</p><p className="mt-2">{data.interpretation.question||'The current agent registry cannot satisfy this request. Edit your request or choose a different goal.'}</p></div>:data.interpretation.tasks.map((task,i)=><div key={task.id} className="flex gap-4 rounded-xl border border-[#e1e1e3] p-4"><span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#f6f6f8] font-bold text-[#8b1730]">{i+1}</span><div><h3 className="font-semibold">{task.label}</h3>{task.objective&&<p className="mt-1 text-sm text-slate-700">{task.objective}</p>}{task.source_text&&<p className="mt-2 whitespace-pre-wrap rounded-lg bg-[#fcf8f9] p-2 text-sm text-slate-700"><strong>Source text:</strong> {task.source_text}</p>}<p className="mt-1 text-sm text-slate-500">Input: {task.input_type.toUpperCase()}{task.depends_on?' · Can use output from '+task.depends_on.replace('task-','task '):''}</p></div></div>)}
      {data.interpretation.language&&<p className="text-sm"><strong>Target language:</strong> {data.interpretation.language}</p>}
      {data.interpretation.assumptions.map(note=><p key={note} className="rounded-lg bg-[#faf5f7] p-3 text-xs text-slate-600">{note}</p>)}
      <div className="grid gap-3 sm:grid-cols-3">{[['Max price',credits(data.preferences.max_credits)+' cr'],['Quality priority',data.preferences.quality_weight+'%'],['Speed priority',data.preferences.speed_weight+'%'],['Selection policy',data.preferences.ranking_mode==='adaptive'?'Adaptive LinUCB':'Static baseline']].map(([k,v])=><div key={k} className="rounded-xl bg-[#fcf8f9] p-4"><p className="text-xs text-slate-500">{k}</p><p className="mt-1 font-semibold text-[#8b1730]">{v}</p></div>)}</div>
      <ErrorNote message={submitError}/><div className="flex flex-wrap justify-end gap-3"><Link className={secondary} to={'/marketplace?edit='+data.id}>{data.interpretation.status==='clarification'?'Answer clarification':'Edit request'}</Link><button className={button} disabled={busy||!data.interpretation.tasks.length||data.interpretation.status==='clarification'||data.interpretation.status==='unsupported'} onClick={confirm}>{busy?<Loader2 className="animate-spin" size={16}/>:<CheckCircle2 size={16}/>} Confirm & find agents <ArrowRight size={16}/></button></div>
    </section>}
  </Page>
}

function AgentCard({agent,rank,children}:{agent:MarketplaceAgent;rank?:number;children?:ReactNode}){
  const photo=agentPhoto(agent.id)
  return <article className="flex flex-col gap-4 rounded-[20px] border border-[#e1e1e3] bg-white p-5">
    <div className="relative h-36 overflow-hidden rounded-xl bg-gradient-to-br from-[#dadadc] to-[#7a1b2e]"><img src={photo.url} alt={agent.name+" workspace"} loading="lazy" referrerPolicy="no-referrer" className="h-full w-full object-cover" onError={e=>{e.currentTarget.style.display="none"}}/><a href={photo.source} target="_blank" rel="noreferrer" className="absolute bottom-2 right-2 rounded-md bg-black/60 px-2 py-1 text-[10px] text-white">Photo: Pexels</a><span className="absolute left-2 top-2 rounded-full bg-white/95 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#8b1730]">{agent.category||"documents"}</span></div>
    <div className="flex items-start gap-3"><div className="min-w-0 flex-1">{rank===0&&<p className="mb-1 text-xs font-semibold text-[#8b1730]">Top match for your preferences</p>}<h3 className="text-lg font-semibold text-[#25272c]">{agent.name}</h3><p className="mt-1 text-xs leading-5 text-slate-500">{agent.description}</p></div><div className="text-right"><p className="text-xl font-bold text-[#8b1730]">{credits(agent.credit_cost)}</p><p className="text-xs text-slate-400">credits / run</p></div></div>
    <div className="flex flex-wrap gap-2">{agent.capabilities.map(c=><span key={c} className="rounded-md bg-[#f6f6f8] px-2 py-1 text-xs font-semibold text-[#5d626b]">{human(c)}</span>)}{agent.accepts.map(c=><span key={c} className="rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-600">{c.toUpperCase()} input</span>)}</div>
    <div className="grid grid-cols-2 gap-2 rounded-xl bg-[#fcfafb] p-3 text-sm"><div><p className="text-xs text-slate-500">Estimated quality</p><p className="font-semibold">{Math.round(agent.quality_estimate*100)} / 100</p></div><div><p className="text-xs text-slate-500">Estimated speed</p><p className="font-semibold">{agent.latency}</p></div></div>
    {agent.match_score!==undefined&&<p className="text-xs text-slate-500">Static preference score: <strong>{agent.match_score}/100</strong> · {agent.selection_reason}</p>}
    {agent.learning?.active&&<div className="rounded-xl border border-[#dadadc] bg-[#f6f6f8] p-3"><p className="flex items-center gap-1 text-xs font-bold text-[#8b1730]"><Brain size={15}/> Adaptive ranking · LinUCB</p><div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-600"><span>Estimated reward <b>{agent.learning.estimated_reward.toFixed(2)}</b></span><span>Exploration bonus <b>+{agent.learning.exploration_bonus.toFixed(2)}</b></span><span>Static rank <b>#{agent.learning.static_rank}</b></span><span>Observed attempts <b>{agent.learning.observations}</b></span></div>{agent.learning.components&&<><div className="mt-3 grid grid-cols-2 gap-2 border-t border-[#dadadc] pt-3 text-xs text-slate-600"><span>Learned quality <b>{Math.round(agent.learning.components.quality*100)}%</b></span><span>Reliability estimate <b>{Math.round(agent.learning.components.reliability*100)}%</b></span><span>Quality ratings <b>{agent.learning.signals.quality}</b></span><span>Speed samples <b>{agent.learning.signals.speed}</b></span></div><p className="mt-2 text-[11px] leading-4 text-slate-500">Recent evidence carries more weight. {agent.learning.signals.quality===0?'Quality still uses the catalog estimate.':'Quality and speed estimates adapt to your context.'}</p></>}</div>}
    {agent.available===false?<p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-800"><strong>Setup required.</strong> {agent.setup}</p>:<p className="text-xs font-semibold text-[#5d626b]">{agent.trial_available?'One free trial available':'Free trial already used'}</p>}
    {children}
  </article>
}

export function Recommendations(){
  const {id}=useParams();const {data,error}=useDiscovery(id);const balance=useWallet();const navigate=useNavigate()
  const [choices,setChoices]=useState<Record<string,GuidedChoice>>({}),[busy,setBusy]=useState(false),[submitError,setSubmitError]=useState('')
  useEffect(()=>{setChoices({});setSubmitError('')},[id])
  useEffect(()=>{if(data?.guided_plan)navigate('/marketplace/guided/'+data.id,{replace:true})},[data?.guided_plan,data?.id,navigate])
  const selected=data?.groups.flatMap(g=>{const c=choices[g.task.id],a=g.agents.find(a=>a.id===c?.agent_id);return a&&c?[{choice:c,agent:a}]:[]})||[]
  const total=selected.reduce((n,s)=>n+(s.choice.mode==='paid'?s.agent.credit_cost:0),0)
  const listed=selected.reduce((n,s)=>n+s.agent.credit_cost,0)
  const complete=!!data&&data.groups.length>0&&selected.length===data.groups.length
  const legacy=!!data?.runs.length&&!data.guided_plan
  function select(task:string,agent:MarketplaceAgent,mode:'trial'|'paid'){setChoices(prev=>({...prev,[task]:{task_id:task,agent_id:agent.id,mode}}));setSubmitError('')}
  async function confirm(){if(!id||!complete||busy)return;setBusy(true);setSubmitError('');try{await guidedApi.create(id,selected.map(s=>s.choice));navigate('/marketplace/guided/'+id)}catch(e){setSubmitError(authError(e,'Could not confirm the workflow'))}finally{setBusy(false)}}
  return <Page step={2} title="Choose your complete workflow" subtitle="Select exactly one agent and run mode for every task before providing inputs. Nothing executes until you explicitly approve each step.">
    <Back to={'/marketplace/review/'+id}>Review interpretation</Back>
    {error?<ErrorNote message={error}/>:!data?<Loading/>:!data.confirmed?<Link className={button} to={'/marketplace/review/'+id}>Confirm your request first</Link>:data.guided_plan?<Loading/>:legacy?<section className={panel+' space-y-4'}><h2 className="font-semibold">Previous individual executions</h2><p className="text-sm text-slate-600">These runs predate guided workflows. Start a new request to select and chain every task.</p>{data.runs.map(r=><Link key={r.id} className={secondary} to={'/marketplace/results/'+r.id}>{r.agent_id} · {credits(r.charged_credits)} cr</Link>)}<Link className={button} to={'/marketplace?edit='+id}>Create a new guided request</Link></section>:<>
      <section className={panel+' space-y-3'}><div className="flex flex-wrap justify-between items-center gap-3"><div><h2 className="text-xl font-semibold text-[#8b1730]">Workflow selection · {selected.length}/{data.groups.length}</h2><p className="text-sm text-slate-500">{data.preferences.ranking_mode==='adaptive'?'Adaptive LinUCB (static fallback until relevant evidence exists)':'Static preference ranking'}</p></div><Link to="/learning" className={secondary}>Learning Lab <ArrowRight size={15}/></Link></div><div className="h-2 rounded-full bg-[#eaeaec]"><div className="h-2 rounded-full bg-[#8b1730]" style={{width:(selected.length/Math.max(1,data.groups.length)*100)+'%'}}/></div><div className="grid gap-3 sm:grid-cols-3">{[['Wallet',balance===null?'—':credits(balance)+' cr'],['Listed total',credits(listed)+' cr'],['Maximum charge',credits(total)+' cr']].map(([k,v])=><div key={k} className="rounded-xl bg-[#fcf8f9] p-3"><p className="text-xs text-slate-500">{k}</p><p className="text-xl font-bold text-[#8b1730]">{v}</p></div>)}</div></section>
      {data.groups.map((group,i)=><section key={group.task.id} className="space-y-3"><div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-lg font-semibold text-[#25272c]">Step {i+1} · {group.task.label}</h2><p className="text-xs text-slate-500">{group.task.depends_on?'Input: automatic output from '+group.task.depends_on:'Initial '+group.task.input_type+' input'}</p></div><span className="text-xs font-semibold text-[#8b1730]">{choices[group.task.id]?'Agent selected':group.agents.length+' compatible agents'}</span></div>
        {!group.agents.length?<div className={panel}><p className="text-sm">No agents meet this task and price cap.</p><Link className={secondary} to={'/marketplace?edit='+data.id}>Adjust your preferences</Link></div>:<div className="grid gap-4 md:grid-cols-2">{group.agents.map((agent,rank)=>{const current=choices[group.task.id];const active=current?.agent_id===agent.id;const otherTrial=Object.values(choices).some(c=>c.task_id!==group.task.id&&c.agent_id===agent.id&&c.mode==='trial');return <div className={active?'rounded-[22px] ring-2 ring-[#8b1730]':''} key={agent.id}><AgentCard agent={agent} rank={rank}><div className="flex flex-wrap gap-2">
          <button type="button" aria-label={'Select '+agent.name+' free trial for step '+(i+1)} aria-pressed={active&&current.mode==='trial'} className={active&&current.mode==='trial'?button:secondary} disabled={!agent.trial_available||otherTrial||agent.available===false||busy} onClick={()=>select(group.task.id,agent,'trial')}><FlaskConical size={15}/> {active&&current.mode==='trial'?'Selected trial':agent.trial_available&&!otherTrial?'Select free trial':'Trial unavailable'}</button>
          <button type="button" aria-label={'Select '+agent.name+' paid for step '+(i+1)} aria-pressed={active&&current.mode==='paid'} className={active&&current.mode==='paid'?button:secondary} disabled={agent.available===false||busy} onClick={()=>select(group.task.id,agent,'paid')}>{active&&current.mode==='paid'?'Selected paid run':'Select paid run'} <ArrowRight size={15}/></button>
        </div></AgentCard></div>})}</div>}
      </section>)}
      <section className={panel+' sticky bottom-2 z-10 space-y-3'}><h2 className="font-semibold">Confirm your selected agents</h2><div className="flex flex-wrap gap-2">{data.groups.map((g,i)=><span key={g.task.id} className="rounded-lg bg-[#f6f6f8] px-3 py-2 text-xs">Step {i+1}: {selected.find(s=>s.choice.task_id===g.task.id)?.agent.name||'Not selected'}</span>)}</div><div className="flex flex-wrap items-center justify-between gap-3"><p className="text-sm">Maximum charge: <strong className="text-[#8b1730]">{credits(total)} credits</strong></p><button className={button} disabled={!complete||busy||(balance!==null&&total>balance)} onClick={confirm}>{busy?'Saving…':'Confirm all agents & provide inputs'} <ArrowRight size={16}/></button></div><ErrorNote message={submitError}/><p className="text-xs text-slate-500">One free trial per agent. Only successful paid steps are charged; no agent runs when you confirm selections.</p></section>
    </>}
  </Page>
}

export function ExecuteAgent(){
  const {id,taskId,agentId}=useParams();const [params]=useSearchParams();const mode=params.get('mode')==='trial'?'trial':'paid'
  const {data,error}=useDiscovery(id);const navigate=useNavigate();const balance=useWallet()
  useEffect(()=>{if(data&&(data.guided_plan||data.groups.length>1))navigate('/marketplace/'+(data.guided_plan?'guided/':'recommendations/')+data.id,{replace:true})},[data,navigate])
  const group=data?.groups.find(g=>g.task.id===taskId);const agent=group?.agents.find(a=>a.id===agentId)
  const [options,setOptions]=useState<Record<string,string>>({});const [source,setSource]=useState('');const [text,setText]=useState('');const [file,setFile]=useState<File|null>(null);const [language,setLanguage]=useState('French');const [busy,setBusy]=useState(false);const [runError,setRunError]=useState('')
  const requestKey=useRef(crypto.randomUUID())
  useEffect(()=>{if(data?.interpretation.language)setLanguage(data.interpretation.language);setText(group?.task.source_text||'');setSource('')},[data?.id,group?.task.id,group?.task.source_text,data?.interpretation.language])
  const prerequisite=data?.runs.filter(r=>r.task_id===group?.task.depends_on&&['document_text','summary','translated_text'].includes(r.result.type))||[]
  async function execute(e:FormEvent){e.preventDefault();if(!data||!agent||!group||busy)return;setBusy(true);setRunError('');const form=new FormData();form.append('task_id',group.task.id);form.append('agent_id',agent.id);form.append('mode',mode);form.append('request_key',requestKey.current);form.append('text',text);form.append('language',language);form.append('options',JSON.stringify(Object.fromEntries(Object.entries(options).filter(([,v])=>v.trim()))));if(source)form.append('source_run_id',source);if(file)form.append('file',file);try{const run=await marketplaceApi.execute(data.id,form);walletChanged();navigate('/marketplace/results/'+run.id)}catch(e){setRunError(authError(e,'Agent execution failed'))}finally{setBusy(false)}}
  const blocked=mode==='trial'?!agent?.trial_available:balance!==null&&!!agent&&balance<agent.credit_cost
  return <Page step={3} title={mode==='trial'?'Try an agent for free':'Purchase an agent run'} subtitle="Provide your input, then explicitly authorize this single agent. No other agent runs automatically.">
    <Back to={'/marketplace/recommendations/'+id}>Back to recommendations</Back>
    {error?<ErrorNote message={error}/>:!data?<Loading/>:!agent||!group?<ErrorNote message="This agent is not available for the confirmed task."/>:<form onSubmit={execute} className="grid gap-5 lg:grid-cols-[1.3fr_1fr]"><section className={panel+' space-y-4'}>
      <h2 className="text-lg font-semibold">{group.task.label}</h2>
      {group.task.input_type==='text'?<>
        {prerequisite.length>0&&<><label className={label} htmlFor="previous">Use a previous result (optional)</label><select id="previous" className={input} value={source} onChange={e=>setSource(e.target.value)}><option value="">Enter text manually</option>{prerequisite.map(r=><option key={r.id} value={r.id}>{r.agent_id} · {r.mode} · {r.created_at.slice(0,16).replace('T',' ')}</option>)}</select></>}
        {!source&&<><label className={label} htmlFor="source-text">Source text</label><textarea id="source-text" className={input+' min-h-[210px]'} value={text} onChange={e=>setText(e.target.value)} required maxLength={100000} placeholder="Paste the actual text the agent should process..."/></>}
        {group.task.capability==='translate'&&<><label className={label} htmlFor="language">Target language</label><select id="language" className={input} value={language} onChange={e=>setLanguage(e.target.value)}>{['French','Spanish','Arabic'].map(l=><option key={l}>{l}</option>)}</select><p className="text-xs text-slate-500">Your source text is sent to OpenAI only when you explicitly run this translation agent.</p></>}
      </>:<><label className={label} htmlFor="file">Upload a {group.task.input_type.toUpperCase()} file</label><input id="file" type="file" required accept={fileAccept[group.task.input_type]} className={input} onChange={e=>setFile(e.target.files?.[0]||null)}/><p className="text-xs text-slate-500">Maximum file size: 10 MB.</p></>}
      {hints[group.task.capability]&&<p className="rounded-lg bg-[#fcf8f9] p-3 text-xs text-slate-600">{hints[group.task.capability]}</p>}
      <UtilityOptions capability={group.task.capability} agentId={agent.id} values={options} onChange={setOptions}/>
      <ErrorNote message={runError}/>
    </section><section className={panel+' space-y-5'}><AgentCard agent={agent}/><div className="space-y-3 rounded-xl bg-[#fcf8f9] p-4 text-sm"><div className="flex justify-between"><span>Wallet balance</span><strong>{balance===null?'—':credits(balance)} cr</strong></div><div className="flex justify-between"><span>{mode==='trial'?'Free trial charge':'Run price'}</span><strong>{mode==='trial'?'0':credits(agent.credit_cost)} cr</strong></div><div className="flex justify-between border-t border-[#e1e1e3] pt-3"><span>Balance after successful run</span><strong>{balance===null?'—':credits(balance-(mode==='trial'?0:agent.credit_cost))} cr</strong></div></div>
    {blocked&&<ErrorNote message={mode==='trial'?'This free trial has already been used.':'Insufficient virtual credits.'}/>}
    <button className={button+' w-full'} disabled={busy||blocked} type="submit">{busy?<Loader2 size={16} className="animate-spin"/>:<CheckCircle2 size={16}/>} {busy?'Running agent…':mode==='trial'?'Run free trial':'Confirm purchase & run'}</button><p className="text-xs leading-5 text-slate-500">Virtual credits only. No real payment. Failed runs do not charge credits.</p></section></form>}
  </Page>
}

export function ExecutionResult(){
  const {runId}=useParams();const [run,setRun]=useState<AgentRun|null>(null);const [error,setError]=useState('')
  const [rating,setRating]=useState(0);const [saving,setSaving]=useState(false);const [feedbackError,setFeedbackError]=useState('')
  async function saveFeedback(){if(!run||!rating||saving)return;setSaving(true);setFeedbackError('');try{setRun(await learningApi.feedback(run.id,rating))}catch(e){setFeedbackError(authError(e,'Could not save feedback'))}finally{setSaving(false)}}
  useEffect(()=>{let active=true;if(runId)marketplaceApi.execution(runId).then(r=>{if(active)setRun(r)}).catch(e=>{if(active)setError(authError(e,'Could not load result'))});return()=>{active=false}},[runId])
  function download(){if(!run)return;const url=URL.createObjectURL(new Blob([JSON.stringify(run.result,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=run.agent_id+'-result.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
  const output=run?.result
  const mainText=output?.translation||output?.summary||output?.abstract||output?.text
  return <Page step={3} title="Your agent result" subtitle="This is the result produced by your chosen agent. You can download it or return to the other recommended agents.">
    {error?<ErrorNote message={error}/>:!run||!output?<Loading/>:<>
      <Back to={run.guided_plan?'/marketplace/guided/'+run.discovery_id:run.studio_kind?'/'+(run.studio_kind==='arena'?'arena':'workflow')+'?plan='+run.discovery_id:'/marketplace/recommendations/'+run.discovery_id}>{run.guided_plan?'Back to guided workflow':run.studio_kind?'Back to studio plan':'Back to recommendations'}</Back>
      <section className={panel+' space-y-5'}><div className="flex flex-wrap items-center justify-between gap-4"><div><p className="flex items-center gap-2 text-sm font-semibold text-emerald-700"><CheckCircle2 size={18}/> Completed · {run.mode==='trial'?'Free trial':'Paid run'}</p><h2 className="mt-2 text-xl font-semibold">{human(run.agent_id.replace(/-/g,' '))}</h2></div><div className="rounded-xl bg-[#fcf8f9] p-3 text-sm">Charged: <strong>{credits(run.charged_credits)} credits</strong></div></div>
      {mainText&&<div className="whitespace-pre-wrap break-words rounded-xl border border-[#e1e1e3] p-4 text-sm leading-7 text-slate-700">{String(mainText)}</div>}
      {Array.isArray(output.key_findings)&&<div><h3 className="font-semibold">Key findings</h3><ul className="mt-2 list-disc space-y-2 pl-5 text-sm text-slate-600">{output.key_findings.map((item:string,i:number)=><li key={i}>{item}</li>)}</ul></div>}
      <Artifacts files={output.files}/>
      <details open={!mainText&&!output.files?.length}><summary className="cursor-pointer text-sm font-semibold text-[#8b1730]">Structured output</summary><pre className="mt-3 max-h-[480px] overflow-auto whitespace-pre-wrap break-words rounded-xl bg-slate-50 p-4 text-xs">{JSON.stringify(output,(key,value)=>key==="base64"?"[file content]":value,2)}</pre></details>
      {run.learning&&<div className="rounded-xl border border-[#dadadc] bg-[#f6f6f8] p-4"><h3 className="flex items-center gap-2 font-semibold text-[#8b1730]"><Brain size={19}/> Help the orchestrator learn</h3><p className="mt-2 text-sm text-slate-600">Actual agent execution time: {(run.learning.elapsed_ms/1000).toFixed(2)} seconds. Speed and reliability already contribute to learning. Your rating adds the quality signal.</p>{run.learning.rating!==null?<p className="mt-3 flex flex-wrap items-center gap-2 text-sm font-semibold text-emerald-700"><CheckCircle2 size={18}/> Feedback recorded: {run.learning.rating}/5 · Reward {run.learning.reward?.toFixed(3)}</p>:<><div className="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Rate result quality">{[1,2,3,4,5].map(n=><button key={n} type="button" aria-label={'Rate '+n+' out of 5'} aria-pressed={rating===n} onClick={()=>setRating(n)} className="rounded-lg border bg-white p-2 text-[#8b1730]"><Star size={22} fill={n<=rating?'#8b1730':'none'}/></button>)}<span className="text-xs text-slate-600">{rating?rating+'/5':'Choose a rating'}</span></div><button type="button" disabled={!rating||saving} onClick={saveFeedback} className={button+' mt-3'}>{saving?'Saving…':'Submit learning feedback'}</button></>}<ErrorNote message={feedbackError}/><Link className="mt-3 block text-xs font-semibold text-[#8b1730]" to="/learning">View learning analytics <ArrowRight className="inline" size={13}/></Link></div>}
      <div className="flex flex-wrap gap-3"><button className={secondary} onClick={download}><FileText size={16}/> Download JSON</button><Link className={button} to={run.studio_kind?'/'+(run.studio_kind==='arena'?'arena':'workflow')+'?plan='+run.discovery_id:'/marketplace/recommendations/'+run.discovery_id}>{run.guided_plan?'Back to guided workflow':run.studio_kind?'Back to studio plan':'Choose another agent'} <ArrowRight size={16}/></Link></div></section>
    </>}
  </Page>
}

export { default as AgentRegistry } from "./AgentRegistry"
