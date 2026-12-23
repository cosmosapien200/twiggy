import { cn } from 'cn'
import { House, MapPin, ReceiptText, Search, ShoppingBag, UserRound } from 'lucide-react'
import { useId } from 'react'
import {
  Link, Navigate, NavLink, Outlet, ScrollRestoration, useLocation, useNavigate, useSearchParams,
} from 'react-router'
import { cartAt, useCarts, useProfile } from './api/queries'
import { Logo } from './components/twig'
import { CartActionsProvider } from './features/cart-actions'
import { useDebouncedInput } from './features/filters'
import { useGenie } from './features/genie/genie-context'
import { GenieProvider } from './features/genie/genie-provider'
import { GenieButton, GeniePanel } from './features/genie/panel'
import { countItems, plural, rupees, totalOf } from './lib/format'
import { useSession } from './lib/session'
import { useWide } from './lib/use-wide'

const TABS = [
  { to: '/', label: 'Home', icon: House },
  { to: '/orders', label: 'Orders', icon: ReceiptText },
  { to: '/profile', label: 'Profile', icon: UserRound },
  { to: '/cart', label: 'Cart', icon: ShoppingBag },
]

/** The frame around every screen that needs a login. */
export function Shell() {
  const { token, expired } = useSession()
  const { pathname, search } = useLocation()
  if (!token) {
    const from = pathname === '/' && !search ? undefined : pathname + search
    return <Navigate to={expired ? '/login' : '/welcome'} state={{ from }} replace />
  }
  // The key gives a new user a fresh screen, with nothing left over from the last one.
  return (
    <CartActionsProvider key={token}>
      <GenieProvider>
        <Frame />
        <GeniePanel />
      </GenieProvider>
    </CartActionsProvider>
  )
}

function Frame() {
  const { pathname } = useLocation()
  const { open } = useGenie()
  const wide = useWide()
  const finding = pathname === '/' || pathname === '/search'
  return (
    // On a phone the panel covers everything, so the page behind it can't be reached.
    <div inert={open && !wide}>
      <a
        href="#content"
        className="fixed top-2 left-2 z-50 -translate-y-20 rounded-md bg-primary px-4 py-2 font-bold text-primary-foreground focus:translate-y-0"
      >
        Skip to content
      </a>
      <header className="z-30 bg-turmeric lg:sticky lg:top-0">
        <div className="mx-auto flex max-w-[80rem] flex-wrap items-center gap-x-5 gap-y-2 px-4 py-2.5 sm:px-6 lg:h-18 lg:flex-nowrap lg:py-0">
          <Link to="/" aria-label="Twiggy, home" className="shrink-0"><Logo /></Link>
          <DeliverTo />
          <SearchBox className={cn('order-last w-full lg:order-none lg:w-auto lg:flex-1', !finding && 'max-lg:hidden')} />
          <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
            {TABS.slice(1, 3).map(({ to, label }) => (
              <NavLink
                key={to} to={to}
                className={({ isActive }) => cn('rounded-full px-3.5 py-2 font-semibold hover:bg-foreground/10', isActive && 'bg-foreground/10')}
              >
                {label}
              </NavLink>
            ))}
            <CartLink />
          </nav>
        </div>
      </header>
      <main id="content" tabIndex={-1} className={cn('@container/page pb-52 outline-none md:pb-32', open && 'lg:mr-[25rem]')}>
        <Outlet />
        <footer className="mx-auto mt-14 max-w-[80rem] px-4 text-sm text-muted-foreground sm:px-6">
          Photos show the kind of dish, not the restaurant's own.{' '}
          <Link to="/credits" className="font-semibold underline underline-offset-4">Photo credits</Link>
        </footer>
      </main>
      <div className="pointer-events-none fixed inset-x-0 bottom-0 z-30">
        <GenieButton />
        <div className="pointer-events-auto md:hidden">
          <CartBar />
          <Tabs />
        </div>
      </div>
      <ScrollRestoration />
    </div>
  )
}

function DeliverTo() {
  const { data: profile } = useProfile()
  if (!profile) return <span className="flex-1 md:hidden" />
  const place = profile.address ?? profile.city
  return (
    <Link to="/profile#address" className="ml-auto flex min-w-0 items-center gap-1.5 md:mr-auto md:ml-0 md:max-w-48 lg:mr-0">
      <MapPin className="size-5 shrink-0" aria-hidden />
      <span className="min-w-0 leading-tight">
        <span className="block text-sm">Deliver to</span>
        <span className="block truncate font-bold">{place}</span>
      </span>
    </Link>
  )
}

function SearchBox({ className }: { className?: string }) {
  const id = useId()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  const onResults = pathname === '/search'
  const live = onResults || pathname === '/' // elsewhere, wait for Enter instead of leaving the page
  const search = (query: string) => {
    const next = new URLSearchParams(live ? params : undefined)
    next.delete('limit')
    next.delete('dish')
    if (query) next.set('query', query)
    else next.delete('query')
    void navigate(query ? `/search?${next}` : '/', { replace: onResults })
  }
  const field = useDebouncedInput(onResults ? (params.get('query') ?? '') : '', search, live)
  return (
    <search className={cn('relative block', className)}>
      <label htmlFor={id} className="sr-only">Search for a dish or restaurant</label>
      <Search className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2" aria-hidden />
      <input
        id={id} type="search" maxLength={100} placeholder="Search for a dish or restaurant"
        className="h-12 w-full rounded-full bg-card pr-4 pl-12 text-lg outline-none placeholder:text-muted-foreground focus-visible:ring-[3px] focus-visible:ring-foreground/70"
        {...field}
      />
    </search>
  )
}

function CartLink() {
  const { data: carts = [] } = useCarts()
  const count = countItems(carts)
  return (
    <Link to="/cart" className="ml-1 flex h-11 items-center gap-2 rounded-full bg-foreground px-4.5 font-bold text-background tabular-nums">
      <ShoppingBag className="size-5" aria-hidden />
      {count > 0 ? <><span className="sr-only">Cart, </span>{plural(count, 'item')} · {rupees(totalOf(carts))}</> : 'Cart'}
    </Link>
  )
}

/** On phones, the way from choosing food to paying for it. A menu shows its own restaurant's cart. */
function CartBar() {
  const { data: carts = [] } = useCarts()
  const { pathname } = useLocation()
  const here = cartAt(carts, pathname.match(/^\/restaurants\/([^/]+)/)?.[1])
  const shown = here ? [here] : carts
  if (!shown.length || !/^\/($|search|restaurants)/.test(pathname)) return null
  return (
    <Link
      to={shown.length === 1 ? `/cart/${shown[0].restaurant.id}` : '/cart'}
      className="mx-3 mb-2 flex items-center justify-between gap-3 rounded-xl bg-foreground px-4 py-3 text-background shadow-lg"
    >
      <span className="min-w-0">
        <span className="block font-bold tabular-nums">{plural(countItems(shown), 'item')} · {rupees(totalOf(shown))}</span>
        <span className="block truncate text-sm">{shown.length === 1 ? shown[0].restaurant.name : `From ${shown.length} restaurants`}</span>
      </span>
      <span className="shrink-0 font-bold text-turmeric">{shown.length === 1 ? 'View cart' : 'View carts'}</span>
    </Link>
  )
}

function Tabs() {
  const { data: carts } = useCarts()
  const count = countItems(carts)
  return (
    <nav aria-label="Main" className="grid grid-cols-4 border-t bg-card pb-[env(safe-area-inset-bottom)]">
      {TABS.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to} to={to} end={to === '/'}
          className={({ isActive }) => cn('flex flex-col items-center gap-0.5 py-2 text-sm font-semibold', isActive ? 'text-ember' : 'text-muted-foreground')}
        >
          <span className="relative">
            <Icon className="size-5" aria-hidden />
            {to === '/cart' && count > 0 && (
              <span className="absolute -top-1.5 left-3 grid h-5 min-w-5 place-items-center rounded-full bg-foreground px-1 text-xs font-bold text-turmeric tabular-nums">
                {count}<span className="sr-only"> items</span>
              </span>
            )}
          </span>
          {label}
        </NavLink>
      ))}
    </nav>
  )
}
