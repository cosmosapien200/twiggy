import { useQuery } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ApiError, messageOf, request } from '@/api/client'
import { cartAt, refreshCarts, saveProfile, useProfile, userQuery } from '@/api/queries'
import type { Cart, Profile } from '@/api/types'
import { ErrorState, Loading, Notice, PageTitle } from '@/components/states'
import { Button } from '@/components/ui/button'
import {
  AddressFields, AllergensField, BudgetField, checkDraft, CityField, DietField, focusFirstError,
  toDraft, type FieldErrors, type ProfileDraft,
} from '@/features/profile-fields'
import { plural } from '@/lib/format'
import { forgetSession } from '@/lib/session'
import { Narrow } from './menu'

export function ProfilePage() {
  const { data: profile, error, isPending, refetch } = useProfile()
  return (
    <Narrow>
      <title>Your profile · Twiggy</title>
      <PageTitle>Your profile</PageTitle>
      <div className="mt-6">
        {isPending ? <Loading label="Loading your profile" />
          : !profile ? <ErrorState error={error} onRetry={() => void refetch()} />
          : <ProfileForm profile={profile} />}
      </div>
      <Account />
    </Narrow>
  )
}

function ProfileForm({ profile }: { profile: Profile }) {
  const [draft, setDraft] = useState<ProfileDraft>(() => toDraft(profile))
  const [errors, setErrors] = useState<FieldErrors>({})
  const [failure, setFailure] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [toConfirm, setToConfirm] = useState(0)
  const busy = useRef(false)
  const navigate = useNavigate()
  const [params] = useSearchParams()

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const { profile, errors } = checkDraft(draft)
    setErrors(errors)
    setFailure(null)
    if (!profile) return focusFirstError(form)
    if (busy.current) return
    busy.current = true
    setSaving(true)
    try {
      const saved = await request<Profile>('PUT', '/profile', { body: profile })
      saveProfile(saved)
      setDraft(toDraft(saved))
      toast.success('Profile saved')
      const carts = await refreshCarts().catch(() => [])
      const toConfirmIn = (cart?: Cart) => cart?.items.filter((item) => item.needs_confirmation).length ?? 0
      setToConfirm(carts.reduce((count, cart) => count + toConfirmIn(cart), 0))
      const next = params.get('next')?.match(/^\/checkout\/(\w+)$/)
      if (next && toConfirmIn(cartAt(carts, next[1])) === 0) void navigate(next[0])
    } catch (problem) {
      setErrors(problem instanceof ApiError ? problem.fields : {})
      setFailure(messageOf(problem))
    } finally {
      busy.current = false
      setSaving(false)
    }
  }

  const fields = {
    draft, errors,
    onChange: (change: Partial<ProfileDraft>) => setDraft((old) => ({ ...old, ...change })),
  }
  return (
    <form noValidate onSubmit={(event) => void onSubmit(event)} className="space-y-9">
      <div className="space-y-7 rounded-xl bg-turmeric-soft p-5">
        <AllergensField {...fields} />
        <DietField {...fields} />
      </div>
      <CityField {...fields} />
      <div id="address"><AddressFields {...fields} /></div>
      <BudgetField {...fields} />
      <div className="space-y-4">
        {failure && <Notice tone="danger" live>{failure}</Notice>}
        {toConfirm > 0 && (
          <Notice tone="danger" live>
            {plural(toConfirm, 'dish', 'dishes')} in your carts {toConfirm === 1 ? "isn't" : "aren't"} safe with these changes.{' '}
            <Link to="/cart" className="font-bold underline underline-offset-4">Review your carts</Link>
          </Notice>
        )}
        <Button type="submit" size="lg" className="h-12 px-8 text-base font-bold" disabled={saving}>
          {saving ? 'Saving…' : 'Save profile'}
        </Button>
      </div>
    </form>
  )
}

function Account() {
  const { data: user } = useQuery(userQuery)
  const [leaving, setLeaving] = useState(false)
  const guest = user?.kind === 'guest'
  async function logOut() {
    setLeaving(true)
    // Leave even if the server can't be reached: the token is gone from this device either way.
    await request('POST', '/auth/logout').catch(() => {})
    forgetSession()
  }
  return (
    <section aria-labelledby="account" className="mt-12 border-t pt-6">
      <h2 id="account" className="text-xl font-bold">Account</h2>
      <p className="mt-1">
        {guest
          ? "You're a guest. If you log out, you can't get back to this cart or these orders."
          : user?.email && <>Logged in as <strong>{user.email}</strong></>}
      </p>
      <Button variant="outline" size="lg" className="mt-4 border-input" disabled={leaving} onClick={() => void logOut()}>
        {guest ? 'Leave guest session' : 'Log out'}
      </Button>
    </section>
  )
}
