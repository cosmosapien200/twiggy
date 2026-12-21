import { cn } from 'cn'
import { ReceiptText, Search, ShoppingBag, UserRound } from 'lucide-react'
import { Link, Navigate, NavLink, Outlet, ScrollRestoration, useLocation } from 'react-router'
import { useCart } from './api/queries'
import { Logo } from './components/twig'
import { CartActionsProvider } from './features/cart-actions'
import { countItems } from './lib/format'
import { useSession } from './lib/session'

const LINKS = [
  { to: '/', label: 'Find food', icon: Search },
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
      <a
        href="#content"
        className="fixed top-2 left-2 z-50 -translate-y-20 rounded-md bg-primary px-4 py-2 font-bold text-primary-foreground focus:translate-y-0"
      >
        Skip to content
      </a>
      <header className="z-30 bg-turmeric md:sticky md:top-0">
        <div className="mx-auto flex h-16 max-w-[88rem] items-center justify-between px-4 sm:px-6">
          <Link to="/" aria-label="Twiggy, find food"><Logo /></Link>
          <Navigation className="hidden gap-1 md:flex" />
        </div>
      </header>
      <main id="content" tabIndex={-1} className="pb-28 outline-none md:pb-16">
        <Outlet />
      </main>
      <Navigation bottom className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t bg-background pb-[env(safe-area-inset-bottom)] md:hidden" />
      <ScrollRestoration />
    </CartActionsProvider>
  )
}

function Navigation({ className, bottom = false }: { className: string; bottom?: boolean }) {
  const { data: cart } = useCart()
  const count = countItems(cart)
  return (
    <nav aria-label="Main" className={className}>
      {LINKS.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          className={({ isActive }) =>
            cn(
              'flex items-center font-semibold',
              bottom ? 'flex-col gap-0.5 py-2 text-sm' : 'h-10 gap-2 rounded-md px-3.5',
              bottom
                ? isActive ? 'text-primary' : 'text-muted-foreground'
                : isActive ? 'bg-primary text-primary-foreground' : 'hover:bg-foreground/10',
            )
          }
        >
          <span className="relative">
            <Icon className="size-5" aria-hidden />
            {bottom && to === '/cart' && count > 0 && <Count value={count} className="absolute -top-1.5 left-3" />}
          </span>
          {label}
          {!bottom && to === '/cart' && count > 0 && <Count value={count} />}
        </NavLink>
      ))}
    </nav>
  )
}

function Count({ value, className }: { value: number; className?: string }) {
  return (
    <span className={cn('grid h-5 min-w-5 place-items-center rounded-full bg-foreground px-1 text-xs font-bold text-turmeric tabular-nums', className)}>
      {value}<span className="sr-only"> items</span>
    </span>
  )
}
