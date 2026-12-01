// @vitest-environment jsdom
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {afterEach,describe,expect,it,vi} from 'vitest'
import {MemoryRouter} from 'react-router-dom'
import LearningLab from './LearningLab'
const {stats,simulate}=vi.hoisted(()=>({stats:vi.fn(async()=>({attempts:0,successes:0,ratings:0,updates:0,pending_feedback:0,average_reward:null,history_limit:2000,alpha:.22,timeline:[],agents:[]})),simulate:vi.fn(async()=>({synthetic:true,episodes:500,seed:42,alpha:.22,weights:[.595,.255,.15],curve:[{episode:500,static:.6,adaptive:.7,oracle:.8}],final:{episode:500,static:.6,adaptive:.7,oracle:.8},agents:[{id:'a',name:'Swift Summary',static:500,adaptive:250}]}))}))
vi.mock('../services/api',()=>({learningApi:{stats,simulate}}))
afterEach(cleanup)
describe('Learning Lab',()=>{
  it('shows explicitly synthetic experiment results, then an empty live history',async()=>{
    render(<MemoryRouter><LearningLab/></MemoryRouter>)
    expect(screen.getByText(/Synthetic data only/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button',{name:'Run simulation'}))
    expect(await screen.findByText('70.0%')).toBeTruthy()
    expect(screen.getByText('60.0%')).toBeTruthy()
    expect(simulate).toHaveBeenCalledWith({episodes:500,seed:42,quality_weight:70,speed_weight:15,alpha:.22})
    fireEvent.click(screen.getByRole('button',{name:/Live learning/}))
    expect(await screen.findByText('No learning updates yet')).toBeTruthy()
    expect(screen.queryByText('70.0%')).toBeNull()
  })
})
