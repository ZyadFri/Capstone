import {useEffect,useRef,useState} from 'react'
import {Bell,ChevronDown,LogOut,Menu,Search,Sparkles,UserRound,WalletCards,Workflow,Layers,ArrowRight,X,Clock} from 'lucide-react'
import {Link,useLocation,useNavigate} from 'react-router-dom'
import {useAuthStore} from '../store/auth'
import Avatar from './Avatar'
import {useWallet} from '../store/wallet'
import {workspaceApi,type HistoryItem} from '../services/workspace'
import {marketplaceApi,type MarketplaceAgent} from '../services/api'

const destinations=[['/','Home'],['/marketplace','Orchestrator'],['/agents','Agent registry'],['/workflow','Workflow Studio'],['/optimization','Optimization Lab'],['/arena','Agent Arena'],['/learning','Learning Lab'],['/?history=1','History'],['/profile','Profile']] as const
type Panel='search'|'activity'|'profile'|'navigation'|null
export default function TopNavbar(){
  const {user,logout}=useAuthStore(),balance=useWallet(),location=useLocation(),navigate=useNavigate()
  const [panel,setPanel]=useState<Panel>(null),[query,setQuery]=useState(''),[history,setHistory]=useState<HistoryItem[]>([]),[agents,setAgents]=useState<MarketplaceAgent[]>([]),[busy,setBusy]=useState(false),[issue,setIssue]=useState('')
  const searchRef=useRef<HTMLInputElement>(null)
  const shortName=(user?.full_name||user?.email||'Creator').split(/\s+/)[0]
  useEffect(()=>{setPanel(null)},[location.pathname,location.search])
  useEffect(()=>{const key=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();setPanel('search')}else if(e.key==='Escape')setPanel(null)};window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key)},[])
  useEffect(()=>{if(panel==='search')searchRef.current?.focus()},[panel])
  useEffect(()=>{if(panel!=='search'&&panel!=='activity')return;let active=true;setBusy(true);setIssue('');const load=panel==='search'?Promise.all([workspaceApi.get(),marketplaceApi.agents()]):Promise.all([workspaceApi.get(),Promise.resolve([] as MarketplaceAgent[])]);load.then(([w,a])=>{if(active){setHistory(w.history);setAgents(a)}}).catch(()=>{if(active)setIssue('Could not load activity or search results. Reopen to retry.')}).finally(()=>{if(active)setBusy(false)});return()=>{active=false}},[panel,user?.id])
  const q=query.trim().toLowerCase()
  const matches=history.filter(h=>!q||[h.title,...h.agents].join(' ').toLowerCase().includes(q)).slice(0,5)
  const agentMatches=q?agents.filter(a=>[a.name,a.description,...a.capabilities].join(' ').toLowerCase().includes(q)).slice(0,5):[]
  const navMatches=destinations.filter(([,label])=>!q||label.toLowerCase().includes(q)).slice(0,5)
  const go=(url:string)=>{setPanel(null);navigate(url)}
  return <header className="workspace-navbar app-topbar"><div className="workspace-navbar-inner app-topbar-inner">
    <Link to="/" aria-label="Promptly home" className="app-brand"><span className="app-brand-mark"><Sparkles size={21}/></span><strong>PROMPTLY</strong><span className="app-brand-divider"/><span className="app-brand-description">AI Agent Marketplace</span></Link>
    <button className="app-search-trigger" aria-label="Search workspace" onClick={()=>{setQuery('');setPanel('search')}}><Search size={19}/><span>Search for agents, workflows, or results...</span><kbd>Ctrl + K</kbd></button>
    <div className="app-top-actions">
      <button className="app-top-icon" aria-label="Recent activity" aria-expanded={panel==='activity'} onClick={()=>setPanel(panel==='activity'?null:'activity')}><Bell size={20}/></button>
      <div className="app-wallet"><WalletCards size={17}/><b>{balance===null?'—':Number(balance.toFixed(1)).toLocaleString()} credits</b></div>
      <span className="app-user-divider"/>
      <button className="app-user" aria-label="Account menu" aria-expanded={panel==='profile'} onClick={()=>setPanel(panel==='profile'?null:'profile')}><Avatar user={user} size={36}/><span>{shortName}</span><ChevronDown size={15}/></button>
      <button className="app-mobile-nav" aria-label="Open workspace navigation" aria-expanded={panel==='navigation'} onClick={()=>setPanel(panel==='navigation'?null:'navigation')}><Menu size={22}/></button>
    </div>
    {panel&&<button className="app-overlay" aria-label="Close menu" onClick={()=>setPanel(null)}/>}
    {panel==='profile'&&<div className="app-popover app-account"><div className="app-account-label"><strong>{user?.full_name}</strong><small>{user?.email}</small></div><button onClick={()=>go('/profile')}><UserRound size={17}/> Profile & settings</button><button className="app-signout" onClick={()=>{setPanel(null);logout();navigate('/')}}><LogOut size={17}/> Sign out</button></div>}
    {panel==='navigation'&&<nav className="app-popover app-mobile-menu" aria-label="Workspace navigation">{destinations.map(([url,label])=><Link to={url} key={url} onClick={()=>setPanel(null)}>{label}</Link>)}</nav>}
    {panel==='activity'&&<div className="app-popover app-activity"><h2>Recent activity</h2><p>Latest saved activity from your workspace.</p>{busy?<p>Loading…</p>:issue?<p role="alert">{issue}</p>:history.length?history.slice(0,5).map(h=><button key={h.id} onClick={()=>go(h.href)}><Clock size={16}/><span><b>{h.title}</b><small>{h.status.replaceAll('_',' ')} · {new Date(h.updated_at).toLocaleDateString()}</small></span><ArrowRight size={15}/></button>):<p>No activity yet.</p>}<button className="app-pop-link" onClick={()=>go('/?history=1')}>View all activity <ArrowRight size={15}/></button></div>}
    {panel==='search'&&<div className="app-popover app-search-pop" role="dialog" aria-label="Search agents and workflows"><div className="app-search-input"><Search size={20}/><input ref={searchRef} aria-label="Global search" placeholder="Search agents, workflows, or results..." value={query} onChange={e=>setQuery(e.target.value)}/><button aria-label="Close search" onClick={()=>setPanel(null)}><X size={18}/></button></div><div className="app-search-results">{busy&&<p>Loading…</p>}{issue&&<p role="alert">{issue}</p>}{navMatches.length>0&&<><h3>Go to</h3>{navMatches.map(([url,label])=><button key={url} onClick={()=>go(url)}><ArrowRight size={15}/><span>{label}</span></button>)}</>}{matches.length>0&&<><h3>Workflows & results</h3>{matches.map(h=><button key={h.id} onClick={()=>go(h.href)}><Workflow size={16}/><span><b>{h.title}</b><small>{h.agents.join(' · ')}</small></span></button>)}</>}{agentMatches.length>0&&<><h3>Agents</h3>{agentMatches.map(a=><button key={a.id} onClick={()=>go('/agents?q='+encodeURIComponent(a.name))}><Layers size={16}/><span><b>{a.name}</b><small>{a.description}</small></span></button>)}</>}{!busy&&!issue&&q&&!matches.length&&!agentMatches.length&&!navMatches.length&&<p>No matching agents or workflows.</p>}</div></div>}
  </div></header>
}
