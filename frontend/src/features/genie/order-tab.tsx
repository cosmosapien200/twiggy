import { Link } from 'react-router'
import { useCarts } from '@/api/queries'
import suggests from '@/assets/genie-suggests.webp'
import { ErrorState, Loading } from '@/components/states'
import { CartLines, CheckoutButton } from '@/features/cart-contents'
import { useGenie } from './genie-context'

/** The same carts as everywhere else, whoever added the dishes. */
export function OrderTab() {
  const { data: carts, error, isPending, refetch } = useCarts()
  const { leave } = useGenie()
  return (
    <div className="min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain p-4">
      {isPending ? <Loading label="Loading your carts" rows={2} />
        : !carts ? <ErrorState error={error} onRetry={() => void refetch()} />
        : carts.length === 0 ? (
          <div className="pt-4 text-center">
            <img src={suggests} alt="" width={480} height={445} className="mx-auto h-36 w-auto" />
            <p className="mt-3 text-xl font-bold">Nothing in your carts yet</p>
            <p>Ask me for a dish, or add one from a menu.</p>
          </div>
        ) : (
          <>
            {carts.length > 1 && <p>Each restaurant is a separate order.</p>}
            {carts.map((cart) => (
              <section
                key={cart.restaurant.id} aria-label={cart.restaurant.name} className="rounded-xl border bg-card p-4"
                onClick={({ target }) => { if ((target as Element).closest('a')) leave() }}
              >
                <h3 className="text-xl font-wide">
                  <Link to={`/restaurants/${cart.restaurant.id}`} className="hover:underline">{cart.restaurant.name}</Link>
                </h3>
                <CartLines cart={cart} />
                <CheckoutButton cart={cart} />
              </section>
            ))}
          </>
        )}
    </div>
  )
}
