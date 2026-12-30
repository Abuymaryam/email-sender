import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../components/Toast'
import { ConfirmDialog, Pagination } from '../components/ui'
import { AuthProvider } from '../hooks/useAuth'
import { Login } from '../pages/Login'
import { Templates } from '../pages/Templates'
import { BodyPreview } from '../components/IframePreview'

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status })

describe('Login', () => {
  beforeEach(() => sessionStorage.clear())
  afterEach(() => vi.restoreAllMocks())

  function setup() {
    return render(<MemoryRouter><ToastProvider><AuthProvider><Login /></AuthProvider></ToastProvider></MemoryRouter>)
  }

  it('shows an error for wrong credentials and stores no password', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json({ detail: 'Incorrect email or password' }, 401))
    setup()
    fireEvent.change(screen.getByLabelText(/email/i), { target: { value: 'a@b.com' } })
    fireEvent.change(screen.getByLabelText(/password/i), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/incorrect/i)
    expect(JSON.stringify({ ...sessionStorage })).not.toContain('secret-pass')
    expect(JSON.stringify({ ...localStorage })).not.toContain('secret-pass')
  })

  it('stores only the token in sessionStorage on success', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json({ access_token: 'T', user: { id: 1, email: 'a@b.com' } }))
    setup()
    fireEvent.change(screen.getByLabelText(/email/i), { target: { value: 'a@b.com' } })
    fireEvent.change(screen.getByLabelText(/password/i), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    await waitFor(() => expect(sessionStorage.getItem('es_token')).toBe('T'))
    expect(localStorage.length).toBe(0)
  })
})

describe('Templates page', () => {
  afterEach(() => vi.restoreAllMocks())
  const tpl = (i: number) => ({ id: i, name: `T${i}`, subject: `S${i}`, body: 'hello', body_format: 'text', is_active: true, created_at: null, updated_at: null })

  it('disables “Add template” at the 10 template limit', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json(Array.from({ length: 10 }, (_, i) => tpl(i + 1))))
    render(<MemoryRouter><ToastProvider><Templates /></ToastProvider></MemoryRouter>)
    await screen.findByText('T10')
    expect(screen.getByRole('button', { name: /add template/i })).toBeDisabled()
  })

  it('shows an empty state', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json([]))
    render(<MemoryRouter><ToastProvider><Templates /></ToastProvider></MemoryRouter>)
    expect(await screen.findByText(/no templates yet/i)).toBeInTheDocument()
  })
})

describe('shared components', () => {
  it('ConfirmDialog calls back', () => {
    const ok = vi.fn(), cancel = vi.fn()
    render(<ConfirmDialog open title="Sure?" message="really" confirmLabel="Do it" onConfirm={ok} onCancel={cancel} />)
    fireEvent.click(screen.getByRole('button', { name: 'Do it' }))
    expect(ok).toHaveBeenCalled()
  })

  it('Pagination moves between pages', () => {
    const onPage = vi.fn()
    render(<Pagination page={1} pageSize={10} total={35} onPage={onPage} />)
    fireEvent.click(screen.getByRole('button', { name: /next/i }))
    expect(onPage).toHaveBeenCalledWith(2)
  })

  it('previews HTML inside a sandboxed iframe without script permission', () => {
    const { container } = render(<BodyPreview body={'<p>hi</p><script>alert(1)</script>'} format="html" />)
    const f = container.querySelector('iframe')!
    expect(f).toBeTruthy()
    expect(f.getAttribute('sandbox') ?? '').not.toContain('allow-scripts')
  })
})
