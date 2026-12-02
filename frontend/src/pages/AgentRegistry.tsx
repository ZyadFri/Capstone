import { useEffect, useMemo, useState } from 'react'
import { ArrowRight, AudioWaveform, Bookmark, CheckCircle2, Code2, Database, Eye, FileText, LayoutGrid, Layers, List, Search, Sigma, Sparkles, Star, Zap, BarChart3, Loader2 } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { marketplaceApi, type MarketplaceAgent } from '../services/api'
import { agentPhoto } from '../services/agentPhotos'
import { authError } from '../services/authErrors'
import { useAuthStore } from '../store/auth'
import './AgentRegistry.css'

const categories = [{id:'all',label:'All',icon:Layers},{id:'research',label:'Research',icon:Sparkles},{id:'documents',label:'Documents',icon:FileText},{id:'data',label:'Data',icon:Database},{id:'vision',label:'Vision',icon:Eye},{id:'audio',label:'Audio',icon:AudioWaveform},{id:'code',label:'Code',icon:Code2},{id:'math',label:'Math',icon:Sigma},{id:'education',label:'Education',icon:FileText},{id:'lifestyle',label:'Lifestyle',icon:Star},{id:'productivity',label:'Productivity',icon:Zap}]
const featured = ['multi-agent-researcher','devpulse-ai','deep-research','system-architect','teaching-team','coding-team','uiux-feedback','ai-journalist','meal-planner','competitor-intelligence','seo-audit','meeting-agent','paper-dataset','signal-summary','code-check','data-scout','pixel-forge','audio-script']
const requests: Record<string,string> = {
  'paper-dataset':'Extract the text and metadata from my scientific PDF.',
  'signal-summary':'Summarize my text into a detailed brief.',
  'compact-summary':'Create a concise summary of my text.',
  'polyglot':'Translate my text into Spanish.',
  'data-scout':'Analyze my CSV dataset for statistics and correlations.',
  'code-check':'Check my Python code for syntax and lint issues.',
  'pixel-forge':'Resize an image.',
  'audio-script':'Transcribe an audio recording.',
  'pdf-studio':'Compress my PDF.',
  'file-convert':'Convert my table to JSON.',
  'math-solver':'Solve an equation.',
  'unit-convert':'Convert a measurement between units.',
  'doc-forge':'Create a document from my text.',
  'archive-pro':'Compress my file into a ZIP archive.',
  'multi-agent-researcher':'Research the current evidence about retrieval-augmented generation and compare major perspectives.',
  'devpulse-ai':'Find recent developer signals about open-source AI agents.',
  'deep-research':'Perform deep research on the current state of small language models and produce a cited report.',
  'system-architect':'Design a secure, scalable architecture for a multi-tenant SaaS application.',
  'teaching-team':'Create an intermediate learning package for understanding retrieval-augmented generation.',
  'coding-team':'Build a small TypeScript REST API with validation and include a test plan.',
  'uiux-feedback':'Review my uploaded interface screenshot for usability and accessibility.',
  'ai-journalist':'Research and write a balanced sourced article about recent AI agent developments.',
  'meal-planner':'Create a seven-day vegetarian meal plan for two people with a practical shopping list.',
  'competitor-intelligence':'Analyze the public positioning of leading AI assistant products and identify market gaps.',
  'seo-audit':'Audit https://example.com for technical and content SEO opportunities.',
  'meeting-agent':'Prepare a meeting brief for a partnership discussion with an AI infrastructure company.',
}
const formatPrice = (v:number)=>v.toFixed(2)
const speed = (a:MarketplaceAgent)=>Number(a.latency.match(/\d+(?:\.\d+)?/)?.[0]||0)
function readSaved(key:string):string[]{try{const v=JSON.parse(localStorage.getItem(key)||'[]');return Array.isArray(v)?v.filter(x=>typeof x==='string'):[]}catch{return []}}
function RegistryCard({agent,saved,onSave}:{agent:MarketplaceAgent;saved:boolean;onSave:()=>void}){
  const photo=agentPhoto(agent.id), category=categories.find(c=>c.id===agent.category)||categories[1], Icon=category.icon
  const available=agent.available!==false
  const request=requests[agent.id]||'I want to '+agent.capabilities[0]?.replace(/_/g,' ')+'.'
  return <article className="registry-card" data-testid="registry-card">
    <div className="registry-photo">
      <img src={photo.url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={e=>{e.currentTarget.style.visibility='hidden'}}/>
      <span className="registry-category-tag"><Icon size={14}/>{category.label}</span>
      <button className={'registry-bookmark '+(saved?'is-saved':'')} type="button" aria-label={(saved?'Unsave ':'Save ')+agent.name} aria-pressed={saved} onClick={onSave}><Bookmark size={19} fill={saved?'currentColor':'none'}/></button>
      <a className="registry-photo-credit" href={photo.source} target="_blank" rel="noreferrer" aria-label={'Photo source for '+agent.name}>Pexels</a>
    </div>
    <div className="registry-card-body">
      <div className="registry-card-main"><div className="registry-copy"><h2>{agent.name}</h2><p>{agent.description}</p></div><div className="registry-price"><strong>{formatPrice(agent.credit_cost)}</strong><span>credits / run</span></div></div>
      <div className="registry-tags">{agent.capabilities.map(c=><span key={c}>{c.replace(/_/g,' ')}</span>)}{agent.accepts.map(c=><span className="input-tag" key={c}>{c.toUpperCase()} input</span>)}</div>
      <div className="registry-card-footer">
        <div className="registry-metric"><Star size={17}/><div><span>Quality</span><strong>{Math.round(agent.quality_estimate*100)} / 100</strong></div></div>
        <div className="registry-metric"><Zap size={17}/><div><span>Speed</span><strong>{agent.latency}</strong></div></div>
        <span className={'registry-status '+(!available?'needs-setup':'')} title={agent.setup||undefined}><CheckCircle2 size={13}/>{available?'Available':'Setup required'}</span>
        {available?<Link className="registry-use" to={'/marketplace?request='+encodeURIComponent(request)+'&agent='+encodeURIComponent(agent.id)}>Use agent <ArrowRight size={14}/></Link>:<button className="registry-use" disabled title={agent.setup||'Setup required'}>Unavailable</button>}
      </div>
      {!available&&<p className="registry-setup">{agent.setup}</p>}
      {agent.provider_status&&<p className="registry-setup" title={agent.provider_status.map(p=>p.provider+': '+p.status).join('\n')}>{agent.provider_status.filter(p=>!p.required).every(p=>p.configured)?'Optional providers configured':'Public fallbacks active; optional provider keys can improve coverage'}</p>}
    </div>
  </article>
}
export default function AgentRegistry(){
  const [params]=useSearchParams()
  const userId=useAuthStore(s=>s.user?.id)
  const saveKey='promptly-registry-saved-'+(userId??'guest')
  const [agents,setAgents]=useState<MarketplaceAgent[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState('')
  const [query,setQuery]=useState(params.get('q')||''),[category,setCategory]=useState('all'),[sort,setSort]=useState('relevance'),[view,setView]=useState<'grid'|'list'>('grid'),[savedOnly,setSavedOnly]=useState(false)
  const [saved,setSaved]=useState<string[]>(()=>readSaved(saveKey))
  useEffect(()=>{setSaved(readSaved(saveKey))},[saveKey])
  useEffect(()=>{setQuery(params.get('q')||'')},[params])
  useEffect(()=>{let active=true;marketplaceApi.agents().then(a=>{if(active)setAgents(a)}).catch(e=>{if(active)setError(authError(e,'Could not load agents'))}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[])
  function toggleSaved(id:string){setSaved(current=>{const next=current.includes(id)?current.filter(x=>x!==id):[...current,id];try{localStorage.setItem(saveKey,JSON.stringify(next))}catch{}return next})}
  const active=agents.filter(a=>a.available!==false)
  const avgQuality=active.length?Math.round(active.reduce((s,a)=>s+a.quality_estimate*100,0)/active.length):0
  const avgSpeed=active.length?Math.round(active.reduce((s,a)=>s+speed(a),0)/active.length):0
  const visible=useMemo(()=>{const items=agents.filter(a=>(category==='all'||a.category===category)&&(!savedOnly||saved.includes(a.id))&&(a.name+' '+a.description+' '+a.capabilities.join(' ')+' '+a.accepts.join(' ')).toLowerCase().includes(query.trim().toLowerCase()));return items.sort((a,b)=>{if(sort==='price')return a.credit_cost-b.credit_cost;if(sort==='quality')return b.quality_estimate-a.quality_estimate;if(sort==='speed')return speed(a)-speed(b);if(sort==='name')return a.name.localeCompare(b.name);const rank=(id:string)=>featured.includes(id)?featured.indexOf(id):featured.length;return rank(a.id)-rank(b.id)})},[agents,category,query,sort,savedOnly,saved])
  const stats=[{icon:Layers,value:agents.length,label:'Agents'},{icon:Zap,value:active.length,label:'Available'},{icon:Star,value:avgQuality+' / 100',label:'Avg. quality'},{icon:BarChart3,value:'~'+avgSpeed+' sec',label:'Avg. speed'}]
  return <div className="registry-page">
    <header className="registry-hero">
      <div className="registry-ribbon" aria-hidden="true"><svg viewBox="0 0 900 200" preserveAspectRatio="none"><defs><linearGradient id="ribbon-fill" x1="0" y1="1" x2="1" y2="0"><stop stopColor="#eaeaec" stopOpacity="0"/><stop offset=".5" stopColor="#a9adb5" stopOpacity=".62"/><stop offset="1" stopColor="#626873" stopOpacity=".23"/></linearGradient><linearGradient id="ribbon-lines"><stop stopColor="#f6f6f8" stopOpacity="0"/><stop offset=".5" stopColor="#a9adb5" stopOpacity=".68"/><stop offset="1" stopColor="#fff" stopOpacity=".9"/></linearGradient></defs><path d="M0 200 C230 198 250 16 445 24 S740 115 900 -18 L900 70 C690 155 583 71 440 85 S250 210 0 200Z" fill="url(#ribbon-fill)"/>{Array.from({length:38},(_,i)=><path key={i} d={`M0 ${200+i*.35} C230 ${198+i*.25} 250 ${16+i*1.65} 445 ${24+i*1.65} S740 ${115+i*1.1} 900 ${-18+i*2.25}`} fill="none" stroke="url(#ribbon-lines)" strokeWidth=".7"/>)}</svg></div>
      <div className="registry-heading"><div className="registry-eyebrow"><Sparkles size={16}/> PROMPTLY MARKETPLACE</div><h1>Agent registry</h1><p>Explore available agents and their capabilities. To try or purchase an agent, first describe a request so we can match your requirements.</p></div>
      <div className="registry-stats">{stats.map(({icon:Icon,value,label})=><div key={label} className="registry-stat"><span className="registry-stat-icon"><Icon size={22}/></span><div><strong>{loading?'—':value}</strong><span>{label}</span></div></div>)}</div>
    </header>
    <section className="registry-toolbar" aria-label="Agent filters">
      <div className="registry-search"><Search size={21}/><input aria-label="Search agents" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search agents by name, capability, or task..."/></div>
      <div className="registry-categories">{categories.map(({id,label,icon:Icon})=><button key={id} type="button" aria-pressed={category===id} className={category===id?'active':''} onClick={()=>setCategory(id)}>{id!=='all'&&<Icon size={16}/>} {label}</button>)}</div>
    </section>
    <div className="registry-controls"><p aria-live="polite">{visible.length} agents shown · {active.length} available</p><div className="registry-control-group"><button type="button" className={'registry-saved-filter '+(savedOnly?'selected':'')} aria-pressed={savedOnly} onClick={()=>setSavedOnly(!savedOnly)}><Bookmark size={15} fill={savedOnly?'currentColor':'none'}/> Saved</button><label>Sort by: <select aria-label="Sort agents" value={sort} onChange={e=>setSort(e.target.value)}><option value="relevance">Relevance</option><option value="price">Lowest price</option><option value="quality">Highest quality</option><option value="speed">Fastest</option><option value="name">Name</option></select></label><div className="registry-view"><button type="button" aria-label="Grid view" aria-pressed={view==='grid'} className={view==='grid'?'selected':''} onClick={()=>setView('grid')}><LayoutGrid size={18}/></button><button type="button" aria-label="List view" aria-pressed={view==='list'} className={view==='list'?'selected':''} onClick={()=>setView('list')}><List size={20}/></button></div></div></div>
    {loading?<div className="registry-empty"><Loader2 className="animate-spin"/> Loading agents…</div>:error?<div role="alert" className="registry-empty">{error}</div>:visible.length?<div className={'registry-grid '+(view==='list'?'registry-list':'')}>{visible.map(agent=><RegistryCard key={agent.id} agent={agent} saved={saved.includes(agent.id)} onSave={()=>toggleSaved(agent.id)}/>)}</div>:<div className="registry-empty">No matching agents. <button type="button" onClick={()=>{setQuery('');setCategory('all');setSavedOnly(false)}}>Clear filters</button></div>}
    <p className="registry-note">Quality and speed are estimated registry values, not measured benchmarks. Prices are virtual credits.</p>
  </div>
}
