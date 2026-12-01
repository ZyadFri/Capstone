import { useEffect, useState } from 'react'
import { ArrowRight, Check, CheckCircle2, Code2, Database, Eye, FileText, Layers, Pencil, Play, Search, ShieldCheck, Sparkles, Star, Wallet, Zap } from 'lucide-react'
import { Link } from 'react-router-dom'
import { marketplaceApi, type CatalogAgent } from '../services/api'
import { agentPhoto } from '../services/agentPhotos'
import { useAuthStore } from '../store/auth'
import './Landing.css'

const featuredIds = ['paper-dataset', 'data-scout', 'uiux-feedback', 'deep-research']
const examples: Record<string, string> = {
  'paper-dataset': 'Extract the text and metadata from my scientific PDF.',
  'data-scout': 'Analyze my CSV dataset for statistics and correlations.',
  'uiux-feedback': 'Review my uploaded interface screenshot for usability and accessibility.',
  'deep-research': 'Perform deep research on small language models and produce a cited report.',
}
const categoryIcons: Record<string, typeof FileText> = {documents: FileText, data: Database, vision: Eye, research: Sparkles, code: Code2}
function agentLink(agent: CatalogAgent) {
  return '/marketplace?request=' + encodeURIComponent(examples[agent.id] || agent.description) + '&agent=' + encodeURIComponent(agent.id)
}
function Photo({agent}: {agent: CatalogAgent}) {
  return <img src={agentPhoto(agent.id).url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={e => {e.currentTarget.style.visibility = 'hidden'}}/>
}
function Ribbon() {
  return <div className="landing-ribbon" aria-hidden="true">
    <svg viewBox="0 0 1500 400" preserveAspectRatio="none">
      <defs>
        <linearGradient id="home-ribbon" x1="0" y1=".8" x2="1" y2=".2"><stop stopColor="#f5dce5" stopOpacity=".2"/><stop offset=".5" stopColor="#d46d98" stopOpacity=".5"/><stop offset="1" stopColor="#a33460" stopOpacity=".32"/></linearGradient>
        <linearGradient id="home-thread"><stop stopColor="#fff" stopOpacity=".2"/><stop offset=".55" stopColor="#fff" stopOpacity=".6"/><stop offset="1" stopColor="#fff" stopOpacity=".2"/></linearGradient>
      </defs>
      <path d="M-80 150 C220 90 260 390 560 275 S930 90 1120 130 S1350 -10 1580 -5 L1580 95 C1340 50 1330 240 1100 210 S810 180 570 345 S200 190 -80 240Z" fill="url(#home-ribbon)"/>
      {Array.from({length:45},(_,i)=><path key={i} d={`M-80 ${150+i*2} C220 ${90+i*2} 260 ${390-i*.7} 560 ${275+i*1.55} S930 ${90+i*1.9} 1120 ${130+i*1.8} S1350 ${-10+i*2} 1580 ${-5+i*2.3}`} stroke="url(#home-thread)" strokeWidth=".65" fill="none"/>)}
    </svg>
  </div>
}
function Laptop({agents, total}: {agents: CatalogAgent[]; total: number}) {
  return <div className="landing-laptop" aria-label="Illustrative preview of the agent registry">
    <div className="landing-device-screen">
      <div className="landing-device-ui">
        <div className="landing-device-top"><Sparkles size={13}/><b>PROMPTLY</b><span>AI AGENT MARKETPLACE</span></div>
        <div className="landing-device-content">
          <div className="landing-device-sidebar"><small>WORKSPACE</small><span><Sparkles size={10}/> Orchestrator</span><b><Layers size={10}/> Agent registry</b><span>Profile</span></div>
          <div className="landing-device-main">
            <div className="landing-device-heading"><div><small>AI AGENT MARKETPLACE</small><strong>Agent registry</strong><span>Discover the right agent for your task.</span></div><div className="landing-device-count"><Layers size={15}/><b>{total || '—'}</b><small>Agents</small></div></div>
            <div className="landing-device-search"><Search size={11}/> Search agents by name or capability <span>All</span><span>Data</span><span>Code</span></div>
            <div className="landing-device-cards">{agents.slice(0,3).map(agent=><div key={agent.id} className="landing-device-card"><Photo agent={agent}/><b>{agent.name}</b><small>{agent.credit_cost.toFixed(2)} credits</small></div>)}</div>
          </div>
        </div>
      </div>
    </div>
    <div className="landing-device-base"><span/></div>
    <div className="landing-device-shadow"/>
  </div>
}
function FeaturedCard({agent}: {agent: CatalogAgent}) {
  const Icon = categoryIcons[agent.category || 'documents'] || Layers
  return <article className="landing-agent-card" data-testid="landing-agent">
    <div className="landing-agent-photo"><Photo agent={agent}/><span><Icon size={13}/>{agent.category || 'documents'}</span><a href={agentPhoto(agent.id).source} target="_blank" rel="noreferrer" aria-label={'Photo source for '+agent.name}>Pexels</a></div>
    <div className="landing-agent-body"><div className="landing-agent-head"><h3>{agent.name}</h3><div><strong>{agent.credit_cost.toFixed(2)}</strong><small>credits / run</small></div></div>
      <p>{agent.description}</p><div className="landing-tags">{agent.capabilities.slice(0,1).map(c=><span key={c}>{c.replace(/_/g,' ')}</span>)}{agent.accepts.slice(0,1).map(c=><span key={c}>{c.toUpperCase()} input</span>)}</div>
      <div className="landing-agent-bottom"><span title="Estimated quality"><Star size={15}/><span><small>Est. quality</small><b>{Math.round(agent.quality_estimate*100)}/100</b></span></span><span title="Estimated latency"><Zap size={15}/><span><small>Est. speed</small><b>{agent.latency}</b></span></span><Link to={agentLink(agent)} className="landing-btn landing-btn-primary landing-btn-small">Use agent <ArrowRight size={13}/></Link></div>
    </div>
  </article>
}
const steps = [
  {Icon:Pencil, title:'Describe your task', body:'Tell us what you want to achieve in natural language.'},
  {Icon:Layers, title:'Review recommendations', body:'Compare compatible agents by quality, speed and price.'},
  {Icon:Play, title:'Choose and run agents', body:'Select a free trial or a paid run, then view your results.'},
]
export default function Landing() {
  const token = useAuthStore(s=>s.token)
  const [agents, setAgents] = useState<CatalogAgent[]>([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  useEffect(()=>{
    let active=true
    marketplaceApi.catalog().then(data=>{if(active)setAgents(data)}).catch(()=>{if(active)setFailed(true)}).finally(()=>{if(active)setLoading(false)})
    return ()=>{active=false}
  },[])
  const featured=featuredIds.map(id=>agents.find(a=>a.id===id)).filter((a):a is CatalogAgent=>Boolean(a))
  const categoryCount=new Set(agents.map(a=>a.category || 'documents')).size
  return <div className="landing-page">
    <div className="landing-container">
      <header className="landing-navbar">
        <Link to="/" className="landing-brand" aria-label="Promptly home"><span className="landing-brand-icon"><Sparkles size={22}/></span><span><b>PROMPTLY</b><small>AI AGENT MARKETPLACE</small></span></Link>
        <nav aria-label="Main navigation" className="landing-nav"><Link to="/" aria-current="page">Home</Link><Link to="/agents">Agents</Link><a href="#pricing">Pricing</a><a href="#about">About</a><Link to="/learning">Learning Lab</Link></nav>
        <div className="landing-nav-actions">{token?<Link to="/profile" className="landing-btn landing-btn-light">Profile</Link>:<Link to="/login" className="landing-btn landing-btn-light">Log in</Link>}<Link to={token?'/marketplace':'/register'} className="landing-btn landing-btn-primary">{token?'Workspace':'Get started'} <ArrowRight size={15}/></Link></div>
      </header>
      <main>
        <section className="landing-hero" aria-labelledby="home-title">
          <Ribbon/>
          <div className="landing-hero-copy"><div className="landing-eyebrow"><Sparkles size={16}/> AI AGENT MARKETPLACE</div><h1 id="home-title">Your marketplace<br/>for AI agents</h1><p>Discover agents, compare quality and price, and launch the orchestrator to find the right agent for your goal.</p><div className="landing-actions"><Link to="/agents" className="landing-btn landing-btn-light"><Layers size={20}/> Explore agents</Link><Link to="/marketplace" className="landing-btn landing-btn-primary"><Play size={17}/> Launch Orchestrator <ArrowRight size={17}/></Link></div></div>
          <Laptop agents={featured} total={agents.length}/>
        </section>
        <section id="pricing" className="landing-stats" aria-label="Marketplace at a glance">
          {[{Icon:Layers,value:loading?'—':failed?'—':agents.length,label:'Registered agents'},{Icon:Zap,value:loading||failed?'—':categoryCount,label:'Agent categories'},{Icon:Wallet,value:'200',label:'Starter virtual credits'},{Icon:ShieldCheck,value:'1',label:'Free trial per agent'}].map(({Icon,value,label})=><div className="landing-stat" key={label}><span><Icon size={25}/></span><div><strong>{value}</strong><small>{label}</small></div></div>)}
        </section>
        <section className="landing-featured" aria-labelledby="featured-title">
          <div className="landing-section-head"><div><h2 id="featured-title"><Sparkles size={20}/> Featured agents</h2><p>Specialized agents for your most common tasks.</p></div><Link to="/agents" className="landing-btn landing-btn-light landing-btn-small">View all agents <ArrowRight size={14}/></Link></div>
          {loading?<p className="landing-catalog-message" role="status">Loading agent catalog…</p>:failed?<p className="landing-catalog-message" role="status">The catalog is unavailable right now. You can still open the agent registry or workspace.</p>:<div className="landing-agent-grid">{featured.map(agent=><FeaturedCard key={agent.id} agent={agent}/>)}</div>}
        </section>
        <section id="about" className="landing-how"><div><h2>How it works</h2><p>Go from a goal to results in three simple steps.</p></div><div className="landing-steps">{steps.map(({Icon,title,body},i)=><div className="landing-step" key={title}><span><Icon size={24}/></span><div><h3>{i+1}. {title}</h3><p>{body}</p></div></div>)}</div></section>
        <section className="landing-orchestrator">
          <div><div className="landing-eyebrow"><Sparkles size={15}/> THE ORCHESTRATOR</div><h2>Meet the Orchestrator</h2><p>Describe your goal and let Promptly identify suitable agents. Review the plan, compare the options, and run the agent you choose.</p><div className="landing-actions"><Link to="/marketplace" className="landing-btn landing-btn-primary"><Play size={15}/> Launch Orchestrator <ArrowRight size={15}/></Link></div><div className="landing-benefits">{['Agent discovery','Agent comparison','Explicit approval'].map(s=><span key={s}><Check size={14}/>{s}</span>)}</div></div>
          <div className="landing-flow-preview" aria-label="Illustrative orchestrator workflow"><div className="landing-flow-top"><Sparkles size={16}/><strong>Orchestrator</strong><span><CheckCircle2 size={13}/> Plan</span><span><CheckCircle2 size={13}/> Compare</span><span><Play size={13}/> Run</span></div><p>Example: extract findings from a research paper.</p><div className="landing-flow-input"><Pencil size={15}/> Analyze my research paper and summarize the findings.</div><div className="landing-flow-nodes">{[{Icon:FileText,title:'Interpret request',sub:'Identify the task'},{Icon:Layers,title:'Recommend agents',sub:'Compare compatible tools'},{Icon:Play,title:'Choose & run',sub:'Review and approve'}].map(({Icon,title,sub})=><div key={title}><Icon size={19}/><span><b>{title}</b><small>{sub}</small></span></div>)}</div></div>
        </section>
      </main>
      <section className="landing-orchestrator" style={{marginTop:16}}><div><div className="landing-eyebrow"><Sparkles size={15}/> ADAPTIVE AI</div><h2>Intelligence that learns.</h2><p>Explore our contextual bandit, compare it with static ranking, and run reproducible learning experiments without using credits or an AI API.</p></div><div className="landing-actions"><Link to="/learning" className="landing-btn landing-btn-primary"><Sparkles size={17}/> Open Learning Lab <ArrowRight size={15}/></Link></div></section>
      <section className="landing-featured" aria-labelledby="studio-title"><div className="landing-section-head"><div><h2 id="studio-title"><Sparkles size={20}/> Intelligence Studio</h2><p>Plan, optimize and evaluate real agent runs.</p></div></div><div className="landing-steps">{[{to:'/workflow',title:'Workflow Studio',description:'Build a directed graph of agents, validate dependencies and execute approved plans.'},{to:'/optimization',title:'Optimization Lab',description:'Find Pareto-optimal agents across cost, estimated quality and speed.'},{to:'/arena',title:'Agent Arena',description:'Run two compatible agents on identical text and compare measured results.'}].map(t=><div className="landing-step" key={t.to}><span><Layers size={22}/></span><div><h3>{t.title}</h3><p>{t.description}</p><Link to={t.to} className="landing-btn landing-btn-small landing-btn-light" style={{marginTop:8}}>Open studio <ArrowRight size={13}/></Link></div></div>)}</div></section>
      <footer className="landing-footer"><span>© PROMPTLY · AI agent marketplace</span><span>One request. The right agents.</span></footer>
    </div>
  </div>
}
