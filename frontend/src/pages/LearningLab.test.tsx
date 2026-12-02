// @vitest-environment jsdom
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest'
import {MemoryRouter} from 'react-router-dom'
import LearningLab from './LearningLab'

const {stats,simulate,emptyStats,result}=vi.hoisted(()=>{
  const emptyStats={attempts:0,successes:0,ratings:0,updates:0,pending_feedback:0,average_reward:null,history_limit:2000,alpha:.22,timeline:[],agents:[],half_life:100,policy_version:'component-linucb-v2',feedback_coverage:null,signal_updates:{quality:0,speed:0,reliability:0},pending_runs:[]}
  const final={episode:500,static:.6,adaptive:.7,random:.5,oracle:.8}
  const regret={static:100,adaptive:50,random:150,oracle:0}
  const result={synthetic:true,policy_version:'component-linucb-v2',episodes:500,seed:42,alpha:.22,runs:5,scenario:'stationary',half_life:100,change_episode:null,weights:[.595,.255,.15],curve:[final],regret_curve:[{episode:500,...regret}],final,regret,difference_ci95:{low:.06,high:.14},win_rate:.8,per_run:[{seed:42,final,regret}],agents:[{id:'a',name:'Swift Summary',static:2500,adaptive:1250,random:800}]}
  return {emptyStats,result,stats:vi.fn(),simulate:vi.fn()}
})
vi.mock('../services/api',()=>({learningApi:{stats,simulate}}))
beforeEach(()=>{stats.mockReset().mockResolvedValue(emptyStats);simulate.mockReset().mockResolvedValue(result)})
afterEach(cleanup)
const renderLab=()=>render(<MemoryRouter><LearningLab/></MemoryRouter>)

describe('Learning Lab',()=>{
  it('shows repeated synthetic experiments, uncertainty and regret separately from live data',async()=>{
    renderLab()
    expect(screen.getByText(/Synthetic data only/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button',{name:'Run simulation'}))
    expect(await screen.findAllByText('70.0%')).toBeTruthy()
    expect(simulate).toHaveBeenCalledWith({episodes:500,seed:42,quality_weight:70,speed_weight:15,alpha:.22,runs:5,scenario:'stationary',half_life:100})
    expect(screen.getByText('+6.0 pp to +14.0 pp')).toBeTruthy()
    expect(screen.getByText(/Uniform random/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button',{name:'Cumulative regret'}))
    expect(screen.getByRole('img',{name:'Simulated cumulative regret'})).toBeTruthy()
    fireEvent.click(screen.getByRole('button',{name:/Live learning/}))
    expect(await screen.findByText('No learning updates yet')).toBeTruthy()
    expect(screen.queryByText('70.0%')).toBeNull()
  })

  it('submits drift and memory controls and flags results when settings change',async()=>{
    renderLab()
    fireEvent.change(screen.getByLabelText('Environment'),{target:{value:'drift'}})
    fireEvent.change(screen.getByLabelText('Evidence half-life'),{target:{value:'0'}})
    fireEvent.change(screen.getByLabelText(/Independent seeds/),{target:{value:'3'}})
    fireEvent.click(screen.getByRole('button',{name:'Run simulation'}))
    await screen.findAllByText('70.0%')
    expect(simulate).toHaveBeenCalledWith(expect.objectContaining({scenario:'drift',half_life:0,runs:3}))
    fireEvent.change(screen.getByLabelText(/Speed priority/),{target:{value:'50'}})
    expect(screen.getByRole('status').textContent).toContain('Settings changed')
  })

  it('shows a useful feedback queue even when successful outputs are unrated',async()=>{
    stats.mockResolvedValue({...emptyStats,attempts:1,successes:1,pending_feedback:1,feedback_coverage:0,
      signal_updates:{quality:0,speed:1,reliability:1},
      pending_runs:[{execution_id:'run-123',agent_id:'compact-summary',elapsed_ms:1200,created_at:'2026-01-01T10:00:00'}]})
    renderLab()
    fireEvent.click(screen.getByRole('button',{name:/Live learning/}))
    const link=await screen.findByRole('link',{name:/Review & rate/})
    expect(link.getAttribute('href')).toBe('/marketplace/results/run-123')
    expect(screen.getByText('Evidence available')).toBeTruthy()
    expect(screen.getByText(/Speed and reliability are already learning/)).toBeTruthy()
    expect(screen.getByText('Compact Summary')).toBeTruthy()
  })

  it('does not claim repeatability for a single seed or a clear improvement for an interval spanning zero',async()=>{
    simulate.mockResolvedValue({...result,runs:1,difference_ci95:null})
    renderLab()
    fireEvent.click(screen.getByRole('button',{name:'Run simulation'}))
    expect(await screen.findByText(/Run at least two seeds/)).toBeTruthy()
    simulate.mockResolvedValue({...result,difference_ci95:{low:-.02,high:.12}})
    fireEvent.click(screen.getByRole('button',{name:'Run simulation'}))
    expect(await screen.findByText(/The interval includes zero/)).toBeTruthy()
  })

  it('keeps the last successful experiment visible after a failed rerun',async()=>{
    renderLab()
    fireEvent.click(screen.getByRole('button',{name:'Run simulation'}))
    await screen.findAllByText('70.0%')
    simulate.mockRejectedValue(new Error('unavailable'))
    fireEvent.click(screen.getByRole('button',{name:'Run simulation'}))
    await waitFor(()=>expect(screen.getByRole('alert').textContent).toContain('Simulation failed'))
    expect(screen.getAllByText('70.0%')[0]).toBeTruthy()
    expect(screen.getByRole('button',{name:'Run simulation'}).hasAttribute('disabled')).toBe(false)
  })
})
