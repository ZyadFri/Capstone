import { beforeEach, describe, expect, it, vi } from 'vitest'

const { getMock } = vi.hoisted(() => ({ getMock: vi.fn() }))

vi.mock('./api', () => ({
  default: {
    get: getMock,
    defaults: { baseURL: 'http://localhost:8000/api' },
  },
}))

import { fetchAuthenticatedBlob } from './download'

describe('authenticated avatar download', () => {
  beforeEach(() => getMock.mockReset())

  it('strips the API base URL and returns the blob', async () => {
    const blob = new Blob(['avatar'])
    getMock.mockResolvedValue({ data: blob })
    expect(await fetchAuthenticatedBlob('http://localhost:8000/api/auth/users/1/avatar')).toBe(blob)
    expect(getMock).toHaveBeenCalledWith('/auth/users/1/avatar', { responseType: 'blob' })
  })

  it('preserves a relative endpoint', async () => {
    getMock.mockResolvedValue({ data: new Blob(['avatar']) })
    await fetchAuthenticatedBlob('/auth/me/avatar')
    expect(getMock).toHaveBeenCalledWith('/auth/me/avatar', { responseType: 'blob' })
  })
})
