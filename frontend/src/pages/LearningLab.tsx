import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, ArrowRight, Brain, CheckCircle2, Download, FlaskConical, Gauge, Layers, Play, RefreshCw, Star, TrendingUp, Zap } from 'lucide-react'
import { learningApi, type LearningStats, type SimulationConfig, type SimulationResult, type PolicyValues } from '../services/api'
import { authError } from '../services/authErrors'
import './LearningLab.css'

const defaults:SimulationConfig={episodes:500,seed:42,quality_weight:70,speed_weight:15,alpha:.22,runs:5,scenario:'stationary',half_life:100}
const percent=(v:number|null|undefined)=>v==null?'—':(v*100).toFixed(1)+'%'
const points=(v:number)=>(v>=0?'+':'')+(v*100).toFixed(1)+' pp'
const display=(id:string)=>id.replace(/-/g,' ').replace(/\b\w/g,c=>c.toUpperCase())
const policies:Array<{key:keyof PolicyValues;name:string;color:string}>=[
  {key:'adaptive',name:'Adaptive LinUCB',color:'#8b1730'},
  {key:'static',name:'Static ranking',color:'#ae879c'},
  {key:'random',name:'Uniform random',color:'#248370'},
  {key:'oracle',name:'Expected-reward oracle',color:'#6156a0'},
]
type Series={name:string;color:string;points:Array<{x:number;y:number}>}
function Chart({series,label,percentage=true,changeEpisode}:{series:Series[];label:string;percentage?:boolean;changeEpisode?:number|null}){
  const maxX=Math.max(1,...series.flatMap(s=>s.points.map(p=>p.x)))
  const maxY=percentage?1:Math.max(1,...series.flatMap(s=>s.points.map(p=>p.y)))*1.08
  const point=(p:{x:number;y:number})=>[49+p.x/maxX*685,216-p.y/maxY*193]
  return <div className="lab-chart">
    <div className="lab-legend">{series.map(s=><span key={s.name}><i style={{background:s.color}}/>{s.name}</span>)}</div>
    <svg viewBox="0 0 760 248" role="img" aria-label={label} preserveAspectRatio="xMidYMid meet">
      {[0,.25,.5,.75,1].map(v=><g key={v}><line x1="49" y1={216-v*193} x2="734" y2={216-v*193} stroke="#e9dce3" strokeDasharray="4 4"/><text x="38" y={220-v*193} textAnchor="end" fill="#766578" fontSize="11">{percentage?Math.round(v*100)+'%':(v*maxY).toFixed(0)}</text></g>)}
      {[0,.25,.5,.75,1].map(v=><text key={v} x={49+685*v} y="238" textAnchor="middle" fill="#766578" fontSize="11">{Math.round(v*maxX)}</text>)}
      {changeEpisode!=null&&<g><line x1={point({x:changeEpisode,y:0})[0]} x2={point({x:changeEpisode,y:0})[0]} y1="23" y2="216" stroke="#87613b" strokeDasharray="5 4"/><text x={point({x:changeEpisode,y:0})[0]+6} y="17" fill="#87613b" fontSize="11">Performance changes</text></g>}
      {series.map(s=><g key={s.name}><polyline points={s.points.map(p=>point(p).join(',')).join(' ')} fill="none" stroke={s.color} strokeWidth="2.6" strokeLinejoin="round" strokeLinecap="round"/>{s.points.length===1&&<circle cx={point(s.points[0])[0]} cy={point(s.points[0])[1]} r="4" fill={s.color}/>}</g>)}
    </svg>
  </div>
}
function Metric({Icon,label,value,note}:{Icon:typeof Activity;label:string;value:string|number;note:string}){
  return <div className="lab-metric"><div><span>{label}</span><Icon size={20}/></div><strong>{value}</strong><small>{note}</small></div>
}
function exportExperiment(result:SimulationResult){
  const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}))
  const link=document.createElement('a')
  link.href=url;link.download='promptly-learning-'+result.scenario+'-'+result.seed+'.json'
  document.body.appendChild(link);link.click();link.remove()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export default function LearningLab(){
  const [stats,setStats]=useState<LearningStats|null>(null),[error,setError]=useState(''),[refresh,setRefresh]=useState(0)
  const [config,setConfig]=useState<SimulationConfig>(defaults),[sim,setSim]=useState<SimulationResult|null>(null)
  const [usedConfig,setUsedConfig]=useState(''),[busy,setBusy]=useState(false),[simError,setSimError]=useState('')
  const [tab,setTab]=useState<'live'|'simulation'>('simulation'),[metric,setMetric]=useState<'reward'|'regret'>('reward')
  useEffect(()=>{let live=true;setError('');learningApi.stats().then(r=>{if(live)setStats(r)}).catch(e=>{if(live)setError(authError(e,'Could not load learning data'))});return()=>{live=false}},[refresh])
  const update=<K extends keyof SimulationConfig>(k:K,v:SimulationConfig[K])=>setConfig(c=>({...c,[k]:v}))
  async function run(){
    if(busy)return
    setBusy(true);setSimError('')
    const request={...config}
    try{setSim(await learningApi.simulate(request));setUsedConfig(JSON.stringify(request))}
    catch(e){setSimError(authError(e,'Simulation failed'))}finally{setBusy(false)}
  }
  const q=(1-config.speed_weight/100)*config.quality_weight,c=(1-config.speed_weight/100)*(100-config.quality_weight),s=config.speed_weight
  const rewardWeights=[{name:'Quality',value:q,color:'#8b1730'},{name:'Cost',value:c,color:'#ba7595'},{name:'Speed',value:s,color:'#6156a0'}]
  const delta=sim?sim.final.adaptive-sim.final.static:0
  const stale=!!sim&&usedConfig!==JSON.stringify(config)
  return <div className="lab-page">
    <header className="lab-hero">
      <div className="lab-eyebrow"><Brain size={17}/> PROMPTLY INTELLIGENCE · CONTEXTUAL BANDITS</div>
      <h1>Learning Lab</h1><p>Learn from every run. Explore how quality, speed and reliability shape recommendations, and test how the policy adapts when performance changes.</p>
      <div className="lab-hero-actions"><Link className="lab-button" to="/marketplace"><Play size={15}/> Launch Orchestrator <ArrowRight size={15}/></Link><span className="lab-pill"><CheckCircle2 size={15}/> CPU only · No extra API</span></div>
      <div className="lab-hero-decoration"><Brain size={130} strokeWidth={.8}/></div>
    </header>
    <div className="lab-tabs" aria-label="Learning data mode">
      <button type="button" aria-pressed={tab==='simulation'} onClick={()=>setTab('simulation')}><FlaskConical size={18}/> Simulation Lab <small>Repeated experiments</small></button>
      <button type="button" aria-pressed={tab==='live'} onClick={()=>setTab('live')}><Activity size={18}/> Live learning <small>Your real executions</small></button>
    </div>
    {tab==='simulation'?<>
      <div className="lab-notice"><FlaskConical size={19}/><div><strong>Simulation mode · Synthetic data only</strong><p>No real agents are called. No credits or API keys are used. Three artificial agents face identical tasks and hidden outcomes. These results do not prove real-world improvement or change your live policy settings.</p></div></div>
      <div className="lab-experiment">
        <section className="lab-panel"><div className="lab-panel-heading"><div><h2>Experiment settings</h2><p>Compare policies across independent seeds.</p></div><Gauge size={22}/></div>
          <fieldset className="lab-fields" disabled={busy}>
            <label htmlFor="lab-scenario">Environment</label><select id="lab-scenario" value={config.scenario} onChange={e=>update('scenario',e.target.value as SimulationConfig['scenario'])}><option value="stationary">Stable performance</option><option value="drift">Performance changes halfway</option></select>
            <label htmlFor="lab-episodes">Episodes per seed <b>{config.episodes}</b></label><input id="lab-episodes" type="range" min="50" max="2000" step="50" value={config.episodes} onChange={e=>update('episodes',Number(e.target.value))}/>
            <label htmlFor="lab-runs">Independent seeds <b>{config.runs}</b></label><input id="lab-runs" type="range" min="1" max="10" value={config.runs} onChange={e=>update('runs',Number(e.target.value))}/>
            <label htmlFor="lab-quality">Quality vs. cost <b>{config.quality_weight}% quality</b></label><input id="lab-quality" type="range" min="0" max="100" value={config.quality_weight} onChange={e=>update('quality_weight',Number(e.target.value))}/>
            <label htmlFor="lab-speed">Speed priority <b>{config.speed_weight}%</b></label><input id="lab-speed" type="range" min="0" max="100" value={config.speed_weight} onChange={e=>update('speed_weight',Number(e.target.value))}/>
            <label htmlFor="lab-alpha">Exploration α <b>{config.alpha.toFixed(2)}</b></label><input id="lab-alpha" type="range" min="0" max="1" step=".01" value={config.alpha} onChange={e=>update('alpha',Number(e.target.value))}/>
            <label htmlFor="lab-memory">Evidence half-life</label><select id="lab-memory" value={config.half_life} onChange={e=>update('half_life',Number(e.target.value))}><option value="50">50 comparable attempts</option><option value="100">100 comparable attempts</option><option value="250">250 comparable attempts</option><option value="0">No forgetting</option></select>
            <p className="lab-small">Shorter memory reacts faster; longer memory smooths noisy feedback.</p>
            <label htmlFor="lab-seed">Starting seed</label><input id="lab-seed" type="number" min="0" max="1000000" value={config.seed} onChange={e=>update('seed',Math.max(0,Math.min(1000000,Number(e.target.value)||0)))}/>
          </fieldset>
          <div className="lab-reward"><strong>Reward on successful runs</strong><div className="lab-weight-bar">{rewardWeights.map(w=><i key={w.name} style={{width:w.value+'%',background:w.color}}/>)}</div><div className="lab-legend">{rewardWeights.map(w=><span key={w.name}><i style={{background:w.color}}/>{w.name} {w.value.toFixed(0)}%</span>)}</div><p>R = {(q/100).toFixed(2)}Q + {(c/100).toFixed(2)}C + {(s/100).toFixed(2)}S</p><p>Expected reward also accounts for reliability.</p></div>
          {simError&&<p role="alert" className="lab-error">{simError}</p>}
          <div className="lab-controls"><button className="lab-button" disabled={busy} onClick={run}><Play size={16}/>{busy?'Running simulation…':'Run simulation'}</button><button className="lab-secondary" onClick={()=>setConfig({...defaults})} disabled={busy}><RefreshCw size={15}/> Reset</button></div>
        </section>
        <section className="lab-panel lab-results" aria-busy={busy}>
          <div className="lab-panel-heading"><div><h2>Policy comparison</h2><p>Expected reward and regret, averaged across seeds.</p></div><TrendingUp size={23}/></div>
          {sim?<>
            {stale&&<p role="status" className="lab-stale">Settings changed. Run again to update these results.</p>}
            <div className="lab-sim-metrics"><Metric Icon={Brain} label="Adaptive LinUCB" value={percent(sim.final.adaptive)} note="Mean expected reward"/><Metric Icon={Layers} label="Static baseline" value={percent(sim.final.static)} note="Mean expected reward"/><Metric Icon={Activity} label="Difference" value={points(delta)} note="Adaptive minus static"/></div>
            <div className="lab-evidence"><div><strong>95% interval for the difference</strong><p>{sim.difference_ci95?points(sim.difference_ci95.low)+' to '+points(sim.difference_ci95.high):'Run at least two seeds to estimate uncertainty.'}</p></div><div><strong>Seeds outperforming static</strong><p>{percent(sim.win_rate)} · {sim.runs} independent {sim.runs===1?'seed':'seeds'}</p></div></div>
            <p className="lab-small">{sim.difference_ci95?(sim.difference_ci95.low>0?'The estimated difference is positive in this synthetic experiment.':sim.difference_ci95.high<0?'Static ranking performs better in this synthetic experiment.':'The interval includes zero; this experiment does not establish a clear improvement.'):'A single seed cannot establish repeatability.'} The approximate paired t interval measures variation across seeds, not uncertainty about real agents.</p>
            <div className="lab-chart-controls" aria-label="Simulation chart metric">{(['reward','regret'] as const).map(value=><button key={value} className="lab-secondary" aria-pressed={metric===value} onClick={()=>setMetric(value)}>{value==='reward'?'Mean reward':'Cumulative regret'}</button>)}</div>
            <Chart label={metric==='reward'?'Simulated expected rewards':'Simulated cumulative regret'} percentage={metric==='reward'} changeEpisode={sim.change_episode} series={policies.map(p=>({name:p.name,color:p.color,points:(metric==='reward'?sim.curve:sim.regret_curve).map(v=>({x:v.episode,y:v[p.key]}))}))}/>
            <p className="lab-small">{metric==='regret'?'Lower regret is better: it sums the expected reward missed by each choice relative to the best agent for that task.':'Higher reward is better. The learner sees only noisy results from the agent it chooses.'} The oracle knows expected performance, but cannot foresee random outcomes.</p>
            <p className="lab-small lab-run-summary">Last experiment: {sim.episodes} episodes × {sim.runs} seeds · starting seed {sim.seed} · α {sim.alpha.toFixed(2)} · {sim.scenario==='drift'?'performance shift':'stable performance'} · {sim.half_life?sim.half_life+'-attempt half-life':'no forgetting'} · Q {(sim.weights[0]*100).toFixed(0)}% / C {(sim.weights[1]*100).toFixed(0)}% / S {(sim.weights[2]*100).toFixed(0)}%.</p>
            <h3 className="lab-subhead">Which agents were selected?</h3>
            <div className="lab-table-scroll"><table><thead><tr><th>Synthetic agent</th><th>Adaptive</th><th>Static</th><th>Random</th></tr></thead><tbody>{sim.agents.map(a=><tr key={a.id}><td>{a.name}</td><td>{a.adaptive}<div className="lab-mini-bar"><i style={{width:a.adaptive/(sim.episodes*sim.runs)*100+'%'}}/></div></td><td>{a.static}</td><td>{a.random}</td></tr>)}</tbody></table></div>
            <details className="lab-seeds"><summary>Inspect individual seeds</summary><div className="lab-table-scroll"><table><thead><tr><th>Seed</th><th>Adaptive reward</th><th>Static reward</th><th>Difference</th><th>Adaptive regret</th></tr></thead><tbody>{sim.per_run.map(r=><tr key={r.seed}><td>{r.seed}</td><td>{percent(r.final.adaptive)}</td><td>{percent(r.final.static)}</td><td>{points(r.final.adaptive-r.final.static)}</td><td>{r.regret.adaptive.toFixed(2)}</td></tr>)}</tbody></table></div></details>
            <button className="lab-secondary" onClick={()=>exportExperiment(sim)}><Download size={15}/> Export experiment JSON</button>
          </>:<div className="lab-empty"><FlaskConical size={38}/><h3>Ready to compare policies</h3><p>Run an experiment to compare four policies, inspect variation across seeds, and measure missed reward.</p><button className="lab-button" disabled={busy} onClick={run}><Play size={15}/>{busy?'Running…':'Run first experiment'}</button></div>}
        </section>
      </div>
    </>:<>
      <div className="lab-notice live"><Activity size={20}/><div><strong>Live learning · Your account only</strong><p>Every recorded attempt teaches reliability. Successful runs teach speed immediately; your ratings teach quality. A missing rating stays unknown. Recorded failures have zero reward; invalid-input rejections are excluded.</p></div><button className="lab-secondary" onClick={()=>setRefresh(r=>r+1)}><RefreshCw size={14}/> Refresh</button></div>
      {error&&<p className="lab-error" role="alert">{error}</p>}
      <div className="lab-live-metrics"><Metric Icon={Activity} label="Recorded attempts" value={stats?.attempts??'—'} note="Reliability observations"/><Metric Icon={CheckCircle2} label="Success rate" value={stats?.attempts?percent(stats.successes/stats.attempts):'—'} note="Observed completion"/><Metric Icon={Star} label="Feedback coverage" value={percent(stats?.feedback_coverage)} note="Successful outputs with ratings"/><Metric Icon={Brain} label="Average reward" value={percent(stats?.average_reward)} note="Rated results + recorded failures"/></div>
      <div className="lab-live-grid">
        <section className="lab-panel"><div className="lab-panel-heading"><div><h2>Observed learning history</h2><p>Complete rewards in execution order; late ratings fill earlier observations.</p></div><TrendingUp size={22}/></div>
          {stats?.timeline.length?<Chart label="Real observed rewards" series={[{name:'Running mean',color:'#8b1730',points:stats.timeline.map(p=>({x:p.step,y:p.average}))},{name:'Recent 20 rewards',color:'#6156a0',points:stats.timeline.map(p=>({x:p.step,y:p.recent_average}))},{name:'Observed reward',color:'#ae879c',points:stats.timeline.map(p=>({x:p.step,y:p.reward}))}]}/>:<div className="lab-empty"><Activity size={36}/><h3>No learning updates yet</h3><p>{stats?.attempts?'Speed and reliability are already learning. Rate a successful output to add its complete reward.':'Run an agent and rate its output to start learning.'}</p><Link className="lab-button" to="/marketplace">Try an agent <ArrowRight size={16}/></Link></div>}
          <p className="lab-small">Only chosen-agent outcomes are observed. These averages do not establish a causal improvement over static ranking. The model uses the latest {stats?.history_limit??2000} attempts; older evidence fades by half after {stats?.half_life??100} comparable attempts.</p>
        </section>
        <section className="lab-panel"><div className="lab-panel-heading"><div><h2>Feedback & policy</h2><p>Separate signals, shared preferences.</p></div><Brain size={23}/></div>
          <div className="lab-policy-state"><strong>{stats?.attempts?'Evidence available':'Cold start'}</strong><p>{stats?.attempts?'Adaptive mode learns from eligible agents with observed outcomes.':'Catalog ranking is used until an eligible agent has observations.'}</p></div>
          <dl className="lab-dl"><div><dt>Quality labels</dt><dd>{stats?.signal_updates.quality??'—'}</dd></div><div><dt>Speed measurements</dt><dd>{stats?.signal_updates.speed??'—'}</dd></div><div><dt>Reliability outcomes</dt><dd>{stats?.signal_updates.reliability??'—'}</dd></div><div><dt>Exploration α</dt><dd>{stats?.alpha??.22}</dd></div><div><dt>Evidence half-life</dt><dd>{stats?.half_life??100} attempts</dd></div><div><dt>Awaiting feedback</dt><dd>{stats?.pending_feedback??'—'}</dd></div></dl>
          <Link className="lab-secondary" to="/marketplace">Open orchestrator <ArrowRight size={14}/></Link>
        </section>
      </div>
      {!!stats?.pending_runs.length&&<section className="lab-panel"><div className="lab-panel-heading"><div><h2>Finish the feedback loop</h2><p>Review your latest unrated outputs and teach the quality model.</p></div><Star size={22}/></div><div className="lab-feedback-list">{stats.pending_runs.map(run=><div key={run.execution_id}><div><strong>{display(run.agent_id)}</strong><p>{(run.elapsed_ms/1000).toFixed(2)} seconds · {new Date(run.created_at.endsWith('Z')?run.created_at:run.created_at+'Z').toLocaleString()}</p></div><Link className="lab-secondary" to={'/marketplace/results/'+run.execution_id}>Review & rate <ArrowRight size={14}/></Link></div>)}</div></section>}
      <section className="lab-panel"><div className="lab-panel-heading"><div><h2>Agent performance</h2><p>Observed measurements from your account; small samples can be noisy.</p></div><Layers size={21}/></div>
        {stats?.agents.length?<div className="lab-table-scroll"><table><thead><tr><th>Agent</th><th>Attempts</th><th>Success rate</th><th>Rating coverage</th><th>Avg. latency</th><th>Avg. reward</th></tr></thead><tbody>{stats.agents.map(a=><tr key={a.agent_id}><td>{display(a.agent_id)}</td><td>{a.attempts}</td><td>{percent(a.success_rate)}</td><td>{percent(a.feedback_coverage)}</td><td>{(a.average_latency_ms/1000).toFixed(2)} s</td><td>{percent(a.average_reward)}</td></tr>)}</tbody></table></div>:<p className="lab-small">Agent statistics appear after your first real execution.</p>}
      </section>
    </>}
    <section className="lab-panel lab-explain"><div className="lab-panel-heading"><div><h2>How adaptive orchestration works</h2><p>Personal learning with recency-weighted contextual models.</p></div><Brain size={22}/></div>
      <div className="lab-pipeline">{[{Icon:Layers,title:'1. Filter',text:'Match capability, input type, availability and budget.'},{Icon:Brain,title:'2. Rank',text:'Combine quality, speed and reliability estimates with an exploration bonus.'},{Icon:Play,title:'3. Execute',text:'You explicitly select a trial or paid run.'},{Icon:Zap,title:'4. Learn',text:'Observed outcomes update separate models; recent evidence counts more.'}].map(({Icon,title,text})=><div key={title}><Icon size={22}/><h3>{title}</h3><p>{text}</p></div>)}</div>
      <div className="lab-formula"><strong>Expected reward = reliability × (quality weight × quality + cost weight × cost + speed weight × speed)</strong><p>Quality uses your 1–5 rating mapped to 0–1. Cost uses the listed price relative to your budget, even on free trials. Speed uses 1/(1 + seconds/10). Exploration favors uncertain predictions; its bonus is a ranking heuristic, not a confidence interval. Models remain personal to your account and each agent’s capability.</p></div>
    </section>
  </div>
}
