import {Link,NavLink,useLocation} from 'react-router-dom'
import {Boxes,Brain,Home,Sparkles,UserRound,Workflow,SlidersHorizontal,Swords,Clock,ArrowRight,Settings} from 'lucide-react'
import clsx from 'clsx'
const links=[{to:'/',label:'Home',Icon:Home,end:true},{to:'/marketplace',label:'Orchestrator',Icon:Sparkles,end:false},{to:'/agents',label:'Agent registry',Icon:Boxes,end:false},{to:'/workflow',label:'Workflow Studio',Icon:Workflow,end:true},{to:'/optimization',label:'Optimization Lab',Icon:SlidersHorizontal,end:true},{to:'/arena',label:'Agent Arena',Icon:Swords,end:true},{to:'/learning',label:'Learning Lab',Icon:Brain,end:true}]
export default function HomeSidebar(){
 const location=useLocation(),history=location.pathname==='/'&&new URLSearchParams(location.search).get('history')==='1'
 return <aside className="workspace-sidebar app-sidebar hidden lg:flex">
  <nav className="app-side-nav" aria-label="Main workspace navigation">{links.map(({to,label,Icon,end})=><NavLink key={label} to={to} end={end} className={({isActive})=>clsx('app-side-link',isActive&&!(to==='/'&&history)&&'active')} aria-current={to==='/'&&history?false:undefined}><Icon size={19}/><span>{label}</span></NavLink>)}
   <div className="app-side-rule"/>
   <Link to="/?history=1" className={'app-side-link '+(history?'active':'')} aria-current={history?'page':undefined}><Clock size={19}/> History</Link>
   <NavLink to="/profile" className={({isActive})=>'app-side-link '+(isActive?'active':'')}><UserRound size={19}/> Profile</NavLink>
   <Link to="/profile" className="app-side-link"><Settings size={19}/> Settings</Link>
  </nav>
  <div className="app-side-promo"><Sparkles size={21}/><h3>Create with AI Agents</h3><p>Build, run and optimize intelligent workflows.</p><Link to="/marketplace">New workflow <ArrowRight size={15}/></Link></div>
 </aside>
}
