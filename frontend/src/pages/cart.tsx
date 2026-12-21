import { Link } from 'react-router'
import { useCart } from '@/api/queries'
import { EmptyState, ErrorState, Loading, PageTitle } from '@/components/states'
import { Button } from '@/components/ui/button'
import { useCartActions } from '@/features/cart-actions-context'
import { CartLines, CheckoutButton } from '@/features/cart-contents'
import { Narrow } from './menu'

export function CartPage() {
  const { data: cart, error, isPending, refetch } = useCart()
  const { clear } = useCartActions()
  return (
    <Narrow>
      <title>Your cart · Twiggy</title>
      <div className="flex items-baseline justify-between gap-4">
        <PageTitle>Your cart</PageTitle>
        {cart?.restaurant && <Button variant="link" className="px-0 text-base" onClick={() => void clear()}>Clear cart</Button>}
      </div>
      <div className="mt-3">
        {isPending ? (
          <Loading label="Loading your cart" rows={2} />
        ) : !cart ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : !cart.restaurant ? (
          <EmptyState title="Your cart is empty" action={<Button size="lg" asChild><Link to="/">Find food</Link></Button>}>
            Add a dish and it will show up here.
          </EmptyState>
        ) : (
          <>
            <p className="text-lg">
              From{' '}
              <Link to={`/restaurants/${cart.restaurant.id}`} className="font-bold underline underline-offset-4">{cart.restaurant.name}</Link>
            </p>
            <CartLines cart={cart} />
            <CheckoutButton cart={cart} />
          </>
        )}
      </div>
    </Narrow>
  )
}
