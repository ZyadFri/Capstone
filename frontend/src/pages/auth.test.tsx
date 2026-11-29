// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import Login from './Login'
import Register from './Register'
import { useAuthStore } from '../store/auth'

const { login, register } = vi.hoisted(() => ({ login: vi.fn(), register: vi.fn() }))
vi.mock('../services/api', () => ({ authApi: { login, register } }))

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label, { exact: true }), { target: { value } })
}

describe('authentication forms', () => {
  beforeEach(() => { useAuthStore.getState().logout(); login.mockReset(); register.mockReset() })
  afterEach(cleanup)
  it('submits login and stores the returned session', async () => {
    login.mockResolvedValue({ access_token: 'token', user_id: 1, email: 'user@example.com', full_name: 'User' })
    render(<MemoryRouter><Login /></MemoryRouter>)
    fill('Email address', 'user@example.com')
    fill('Password', 'password123')
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }))
    await waitFor(() => expect(useAuthStore.getState().token).toBe('token'))
    expect(login).toHaveBeenCalledWith('user@example.com', 'password123')
  })
  it('keeps failed login on the form with an error', async () => {
    login.mockRejectedValue({ isAxiosError: true, response: { data: { detail: 'Invalid email or password' } } })
    render(<MemoryRouter><Login /></MemoryRouter>)
    fill('Email address', 'user@example.com')
    fill('Password', 'wrong')
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', 'Invalid email or password')
    expect(useAuthStore.getState().token).toBeNull()
  })
  it('rejects unmatched registration passwords without an API call', async () => {
    render(<MemoryRouter><Register /></MemoryRouter>)
    fill('Full name', 'User')
    fill('Email address', 'user@example.com')
    fill('Password', 'password123')
    fill('Confirm password', 'different123')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', 'Passwords do not match')
    expect(register).not.toHaveBeenCalled()
  })
  it('registers matching passwords and stores the returned session', async () => {
    register.mockResolvedValue({ access_token: 'token', user_id: 1, email: 'user@example.com', full_name: 'User' })
    render(<MemoryRouter><Register /></MemoryRouter>)
    fill('Full name', 'User')
    fill('Email address', 'user@example.com')
    fill('Password', 'password123')
    fill('Confirm password', 'password123')
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    await waitFor(() => expect(useAuthStore.getState().token).toBe('token'))
    expect(register).toHaveBeenCalledWith('user@example.com', 'User', 'password123')
  })
})
