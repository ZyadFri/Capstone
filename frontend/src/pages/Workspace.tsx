import {useEffect,useMemo,useState} from 'react'
import {Link} from 'react-router-dom'
import {ArrowRight,CheckCircle2,Clock,FolderOpen,History,Layers,Plus,RefreshCw,Search,Sparkles,Swords,WalletCards,Workflow} from 'lucide-react'
import {useAuthStore} from '../store/auth'
import {workspaceApi,type HistoryItem,type HistoryStatus,type WorkspaceData} from '../services/workspace'
import {authError} from '../services/authErrors'
import './Workspace.css'

const titles={guided:'Orchestrator',workflow:'Workflow Studio',arena:'Agent Arena',individual:'Individual run'}
const statuses:Record<HistoryStatus,string>={completed:'Completed',in_progress:'In progress',not_started:'Not started'}
const credit=(n:number)=>n.toLocaleString(undefined,{maximumFractionDigits:1})
function date(s:string){const d=new Date(s);return Number.isNaN(d.valueOf())?'—':d.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})}

function HistoryCard({item}:{item:HistoryItem}){
  const Icon=item.kind==='arena'?Swords:item.kind==='individual'?Sparkles:Workflow
  const StateIcon=item.status==='completed'?CheckCircle2:item.status==='in_progress'?Clock:FolderOpen
  return <article className="ws-history-card" data-testid="workspace-history-item">
    <div className="ws-card-top"><span className="ws-item-icon"><Icon size={21}/></span><div className="ws-item-title"><div className="ws-item-meta">{titles[item.kind]} <span>·</span> {date(item.updated_at)}</div><h3>{item.title}</h3></div><span className={'ws-status '+item.status}><StateIcon size={14}/>{statuses[item.status]}</span></div>
    <div className="ws-agents" aria-label="Selected agents">{item.agents.map((a,i)=><span className="ws-agent" key={a+i}>{a}</span>)}</div>
    <div className="ws-progress" role="progressbar" aria-label="Completed tasks" aria-valuemin={0} aria-valuemax={item.total||1} aria-valuenow={item.completed}><i style={{width:Math.min(100,item.total?100*item.completed/item.total:0)+'%'}}/></div>
    <div className="ws-card-bottom"><div><strong>{item.completed}/{item.total}</strong> {item.kind==='individual'?'run':'tasks'} · <strong>{credit(item.charged_credits)}</strong> credits spent</div><Link to={item.href} className="ws-result-link">{item.status==='completed'?'View results':item.status==='in_progress'?'Resume workflow':'Open workflow'} <ArrowRight size={15}/></Link></div>
  </article>
}

export default function Workspace(){
  const user=useAuthStore(s=>s.user)
  const [data,setData]=useState<WorkspaceData|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(true),[reload,setReload]=useState(0)
  const [search,setSearch]=useState(''),[status,setStatus]=useState<'all'|HistoryStatus>('all'),[kind,setKind]=useState('all'),[limit,setLimit]=useState(12)
  useEffect(()=>{let active=true;setLoading(true);setError('');workspaceApi.get().then(d=>{if(active)setData(d)}).catch(e=>{if(active)setError(authError(e,'Could not load your workspace'))}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[reload,user?.id])
  useEffect(()=>{const refresh=()=>setReload(v=>v+1);window.addEventListener('focus',refresh);window.addEventListener('promptly:wallet-changed',refresh);return()=>{window.removeEventListener('focus',refresh);window.removeEventListener('promptly:wallet-changed',refresh)}},[])
  useEffect(()=>{setLimit(12)},[search,status,kind])
  const results=useMemo(()=>{const q=search.trim().toLowerCase();return (data?.history||[]).filter(x=>(status==='all'||x.status===status)&&(kind==='all'||x.kind===kind)&&(!q||[x.title,...x.agents,titles[x.kind]].some(t=>t.toLowerCase().includes(q))))},[data,search,status,kind])
  const stats=data?.stats
  const metrics=[{label:'Total workflows',value:stats?.total_workflows,Icon:Layers,note:'All saved workflows'},{label:'Completed',value:stats?.completed,Icon:CheckCircle2,note:'All tasks completed'},{label:'In progress',value:stats?.in_progress,Icon:Clock,note:(stats?.not_started??0)+' not started'},{label:'Available credits',value:stats?.balance,Icon:WalletCards,note:stats?credit(stats.credits_spent)+' credits spent':'Virtual wallet'}]
  const first=user?.full_name.trim().split(/\s+/)[0]||'there'
  return <div className="ws-page">
    <header className="ws-hero"><div className="ws-hero-copy"><div className="ws-eyebrow"><Sparkles size={15}/> YOUR PERSONAL WORKSPACE</div><h1>My Workspace</h1><p className="ws-welcome">Welcome back, {first}.</p><p>Pick up where you left off, review previous results, or start a new intelligent workflow.</p><div className="ws-hero-actions"><Link to="/marketplace" className="ws-primary"><Plus size={18}/> New workflow <ArrowRight size={15}/></Link><Link to="/agents" className="ws-secondary">Explore agents</Link></div></div><div className="ws-decoration" aria-hidden="true"><Workflow size={110} strokeWidth={.9}/></div></header>
    {error&&<div className="ws-error" role="alert">{error} <button className="ws-secondary" onClick={()=>setReload(x=>x+1)}>Retry</button></div>}
    <section className="ws-metrics" aria-label="Workspace overview">{metrics.map(({label,value,Icon,note})=><div className="ws-metric" key={label}><div><span>{label}</span><span className="ws-metric-icon"><Icon size={19}/></span></div><strong>{value==null?'—':credit(value)}</strong><small>{label==='In progress'&&!stats?'Awaiting data':note}</small></div>)}</section>
    <section className="ws-history"><div className="ws-history-head"><div><div className="ws-eyebrow"><History size={15}/> ACTIVITY & RESULTS</div><h2>My workflows</h2><p>Saved orchestrator workflows, Studio plans, Arena comparisons and past individual runs.</p></div><button className="ws-secondary" disabled={loading} onClick={()=>setReload(x=>x+1)}><RefreshCw size={15}/> Refresh</button></div>
    <div className="ws-filters"><label className="ws-search"><Search size={18}/><input aria-label="Search workflows" placeholder="Search workflows or agents..." value={search} onChange={e=>setSearch(e.target.value)}/></label><select aria-label="Workflow status" value={status} onChange={e=>setStatus(e.target.value as 'all'|HistoryStatus)}><option value="all">All statuses</option>{Object.entries(statuses).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select><select aria-label="Activity type" value={kind} onChange={e=>setKind(e.target.value)}><option value="all">All activity types</option>{Object.entries(titles).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></div>
    {loading&&!data?<div className="ws-empty" role="status">Loading your workflow history…</div>:!data?<div className="ws-empty">Your history could not be loaded. Try refreshing.</div>:data.history.length===0?<div className="ws-empty"><div className="ws-empty-icon"><FolderOpen size={30}/></div><h3>No workflows yet</h3><p>Start a workflow and your saved progress and results will appear here.</p><Link className="ws-primary" to="/marketplace"><Plus size={17}/> Create your first workflow</Link></div>:results.length===0?<div className="ws-empty"><Search size={29}/><h3>No matching activities</h3><p>Try a different search or reset your filters.</p><button className="ws-secondary" onClick={()=>{setSearch('');setStatus('all');setKind('all')}}>Clear filters</button></div>:<><p className="ws-count" aria-live="polite">{results.length} {results.length===1?'activity':'activities'} · newest first</p><div className="ws-list">{results.slice(0,limit).map(item=><HistoryCard key={item.id} item={item}/>)}</div>{limit<results.length&&<button className="ws-secondary ws-more" onClick={()=>setLimit(x=>x+12)}>Show more</button>}</>}
    </section>
    <p className="ws-footnote">Workflow metrics count saved guided and Studio/Arena plans. Earlier individual runs appear separately in your history. Credits are actual successful charges, not estimated prices.</p>
  </div>
}
