import { describe, expect, it } from 'vitest'
import { authLink, returnPath } from './returnPath'
describe('safe post-auth navigation',()=>{
  it('preserves agent discovery and registry destinations',()=>{
    const target='/marketplace?request=hello&agent=paper-dataset'
    expect(returnPath(authLink('/login',target).split('?')[1])).toBe(target)
    expect(returnPath('?next=%2Fagents')).toBe('/agents')
  })
  it('defaults to personal home',()=>{expect(returnPath('')).toBe('/');expect(returnPath('?next=%2F')).toBe('/')})
  it('rejects external destinations',()=>{
    for(const url of ['https://example.com','//example.com','/\\example.com','/marketplace\\evil'])expect(returnPath('?next='+encodeURIComponent(url))).toBe('/')
  })
})
