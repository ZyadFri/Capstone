// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import AgentRegistry from './AgentRegistry'

vi.mock('../services/api',()=>({marketplaceApi:{agents:vi.fn(async()=>[
  {id:'paper-dataset',name:'Paper to Dataset',description:'Extract scientific PDFs',capabilities:['extract_pdf'],accepts:['pdf'],category:'documents',credit_cost:3.2,quality_estimate:.85,latency:'~8 sec',available:true},
  {id:'code-check',name:'CodeCheck',description:'Check Python',capabilities:['check_code'],accepts:['text'],category:'code',credit_cost:1.2,quality_estimate:.9,latency:'~2 sec',available:true},
  {id:'audio-script',name:'AudioScript',description:'Transcribe audio',capabilities:['transcribe'],accepts:['audio'],category:'audio',credit_cost:3.2,quality_estimate:.85,latency:'~30 sec',available:false,setup:'Install optional engine'},
])}}))
describe('registry controls',()=>{
  beforeEach(()=>localStorage.clear())
  afterEach(cleanup)
  async function open(){render(<MemoryRouter><AgentRegistry/></MemoryRouter>);await screen.findByText('Paper to Dataset')}
  it('filters, sorts and switches view',async()=>{
    await open()
    expect(screen.getAllByTestId('registry-card')).toHaveLength(3)
    fireEvent.change(screen.getByLabelText('Sort agents'),{target:{value:'price'}})
    expect(screen.getAllByTestId('registry-card')[0].textContent).toContain('CodeCheck')
    fireEvent.click(screen.getByRole('button',{name:'List view'}))
    expect(screen.getByRole('button',{name:'List view'}).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button',{name:'Documents'}))
    expect(screen.getAllByTestId('registry-card')).toHaveLength(1)
    fireEvent.change(screen.getByLabelText('Search agents'),{target:{value:'no result'}})
    expect(screen.queryAllByTestId('registry-card')).toHaveLength(0)
  })
  it('saves agents and respects availability',async()=>{
    await open()
    expect(screen.getByRole('button',{name:'Unavailable'}).hasAttribute('disabled')).toBe(true)
    expect(screen.getAllByRole('link',{name:'Use agent'})[0].getAttribute('href')).toContain('/marketplace?request=')
    fireEvent.click(screen.getByRole('button',{name:'Save CodeCheck'}))
    fireEvent.click(screen.getByRole('button',{name:'Saved'}))
    expect(screen.getAllByTestId('registry-card')).toHaveLength(1)
    expect(screen.getByText('CodeCheck')).toBeTruthy()
    expect(screen.getByRole('button',{name:'Unsave CodeCheck'}).getAttribute('aria-pressed')).toBe('true')
  })
})
