import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router'
import { ApiError, messageOf, request } from '@/api/client'
import type { Token } from '@/api/types'
import leaping from '@/assets/leaping.webp'
import { FoodMark, UnsafeTag } from '@/components/food'
import { Notice } from '@/components/states'
import { Logo } from '@/components/twig'
import { Button } from '@/components/ui/button'
import {
  AllergensField, checkDraft, CityField, DietField, EMPTY_DRAFT, focusFirstError, TextField,
  type FieldErrors, type ProfileDraft,
} from '@/features/profile-fields'
import { startSession, useSession } from '@/lib/session'

/** Only ever go back to a path inside the app. */
function useReturnPath() {
  const { state } = useLocation() as { state: { from?: string } | null }
  return state?.from?.startsWith('/') ? state.from : '/'
}

function Layout({ title, intro, children }: { title: string; intro?: ReactNode; children: ReactNode }) {
  const { token } = useSession()
  const returnPath = useReturnPath()
  if (token) return <Navigate to={returnPath} replace />
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div className="relative isolate overflow-hidden bg-turmeric px-5 py-6 sm:px-10 lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:justify-between lg:p-12">
        <img
          src={leaping} alt="" width={1600} height={800}
          className="absolute inset-x-0 bottom-0 -z-10 hidden h-3/5 w-full object-cover [mask-image:linear-gradient(transparent,#000_35%)] lg:block"
        />
        <Link to="/welcome" aria-label="Twiggy" className="w-fit"><Logo /></Link>
        <p className="mt-6 max-w-[15ch] text-4xl font-wide sm:text-5xl lg:mt-8 lg:mb-auto xl:text-6xl">
          Order dinner without reading every label.
        </p>
        <Sample />
      </div>
      <main className="px-5 py-8 sm:px-10 lg:px-14 lg:py-12">
        <div className="max-w-2xl">
          <h1 className="text-3xl font-wide">{title}</h1>
          {intro && <div className="mt-2 text-lg text-muted-foreground">{intro}</div>}
          <div className="mt-7">{children}</div>
        </div>
      </main>
    </div>
  )
}

function Sample() {
  return (
    <figure className="hidden max-w-md rounded-xl bg-background px-5 lg:block">
      <figcaption className="border-b py-2.5 text-sm font-semibold text-muted-foreground">What someone allergic to peanut sees</figcaption>
      <div className="flex items-start gap-2 border-b py-3.5">
        <FoodMark type="veg" className="mt-0.5" />
        <p><span className="font-bold">Masala Dosa</span><span className="block text-sm">No allergens listed</span></p>
      </div>
      <div className="flex items-start gap-2 py-3.5">
        <FoodMark type="veg" className="mt-0.5" />
        <div>
          <p className="font-bold">Thai Peanut Salad</p>
          <UnsafeTag reason="It contains peanut" className="mt-1" />
        </div>
      </div>
    </figure>
  )
}

/** Shared by all three forms: one request at a time, with errors shown beside their fields. */
function useAuthForm() {
  const [errors, setErrors] = useState<FieldErrors>({})
  const [failure, setFailure] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const sending = useRef(false)

  async function submit(form: HTMLFormElement, problems: FieldErrors, path: string, body: unknown) {
    setErrors(problems)
    setFailure(null)
    if (Object.keys(problems).length) return focusFirstError(form)
    if (sending.current) return
    sending.current = true
    setBusy(true)
    try {
      startSession((await request<Token>('POST', path, { body })).token)
    } catch (error) {
      const fields = error instanceof ApiError ? error.fields : {}
      setErrors(fields)
      if (Object.keys(fields).length) focusFirstError(form)
      setFailure(messageOf(error))
    } finally {
      sending.current = false
      setBusy(false)
    }
  }
  return { errors, failure, busy, submit }
}

function Submit({ busy, failure, children }: { busy: boolean; failure: string | null; children: string }) {
  return (
    <div className="space-y-4">
      {failure && <Notice tone="danger" live>{failure}</Notice>}
      <Button type="submit" size="lg" className="h-12 w-full text-base font-bold sm:w-auto sm:px-8" disabled={busy}>
        {busy ? 'One moment…' : children}
      </Button>
    </div>
  )
}

function OtherWays({ children }: { children: ReactNode }) {
  return <p className="mt-7 border-t pt-5">{children}</p>
}

function TextLink({ to, children }: { to: string; children: ReactNode }) {
  const { state } = useLocation()
  return <Link to={to} state={state} className="font-bold underline underline-offset-4">{children}</Link>
}

function useDraft() {
  const [draft, setDraft] = useState<ProfileDraft>(EMPTY_DRAFT)
  return [draft, (change: Partial<ProfileDraft>) => setDraft((old) => ({ ...old, ...change }))] as const
}

export function GuestPage() {
  const [draft, onChange] = useDraft()
  const { errors, failure, busy, submit } = useAuthForm()
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const { profile, errors } = checkDraft(draft)
    void submit(event.currentTarget, errors, '/auth/guest', { profile })
  }
  const fields = { draft, onChange, errors }
  return (
    <Layout title="Start with what you can eat" intro="Three quick answers, and no account needed.">
      <title>Welcome to Twiggy</title>
      <form noValidate onSubmit={onSubmit} className="space-y-7">
        <DietField {...fields} />
        <AllergensField {...fields} />
        <CityField {...fields} />
        <Submit busy={busy} failure={failure}>Continue as guest</Submit>
      </form>
      <OtherWays>
        Want to keep your orders? <TextLink to="/signup">Create an account</TextLink> or{' '}
        <TextLink to="/login">log in</TextLink>.
      </OtherWays>
    </Layout>
  )
}

export function SignupPage() {
  const [draft, onChange] = useDraft()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { errors, failure, busy, submit } = useAuthForm()
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const { profile, errors } = checkDraft(draft)
    if (!/^\S+@\S+$/.test(email.trim())) errors.email = 'Enter your email address.'
    if (password.length < 8) errors.password = 'Use at least 8 characters.'
    void submit(event.currentTarget, errors, '/auth/signup', { email: email.trim(), password, profile })
  }
  const fields = { draft, onChange, errors }
  return (
    <Layout title="Create your account" intro="Your allergies and orders stay with you on any device.">
      <title>Create an account · Twiggy</title>
      <form noValidate onSubmit={onSubmit} className="space-y-7">
        <div className="grid gap-5 sm:grid-cols-2">
          <TextField
            label="Email" type="email" autoComplete="email" value={email} error={errors.email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <TextField
            label="Password" type="password" autoComplete="new-password" hint="At least 8 characters"
            maxLength={128} value={password} error={errors.password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>
        <DietField {...fields} />
        <AllergensField {...fields} />
        <CityField {...fields} />
        <Submit busy={busy} failure={failure}>Create account</Submit>
      </form>
      <OtherWays>
        Have an account? <TextLink to="/login">Log in</TextLink>. Just looking?{' '}
        <TextLink to="/welcome">Continue as guest</TextLink>.
      </OtherWays>
    </Layout>
  )
}

export function LoginPage() {
  const { expired } = useSession()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { errors, failure, busy, submit } = useAuthForm()
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const problems: FieldErrors = {}
    if (!email.trim()) problems.email = 'Enter your email address.'
    if (!password) problems.password = 'Enter your password.'
    void submit(event.currentTarget, problems, '/auth/login', { email: email.trim(), password })
  }
  return (
    <Layout title="Log in">
      <title>Log in · Twiggy</title>
      {expired && <Notice live className="mb-6">You've been logged out. Log in again to carry on.</Notice>}
      <form noValidate onSubmit={onSubmit} className="max-w-md space-y-5">
        <TextField
          label="Email" type="email" autoComplete="email" value={email} error={errors.email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <TextField
          label="Password" type="password" autoComplete="current-password" value={password} error={errors.password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Submit busy={busy} failure={failure}>Log in</Submit>
      </form>
      <OtherWays>
        New here? <TextLink to="/signup">Create an account</TextLink> or{' '}
        <TextLink to="/welcome">continue as guest</TextLink>.
      </OtherWays>
    </Layout>
  )
}
