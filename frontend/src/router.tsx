import { createBrowserRouter, Link, Navigate } from 'react-router'
import { EmptyState } from './components/states'
import { Button } from './components/ui/button'
import { GuestPage, LoginPage, SignupPage } from './pages/welcome'
import { CartPage } from './pages/cart'
import { CheckoutPage } from './pages/checkout'
import { CreditsPage } from './pages/credits'
import { HomePage } from './pages/home'
import { MenuPage } from './pages/menu'
import { OrderPage } from './pages/order'
import { OrdersPage } from './pages/orders'
import { ProfilePage } from './pages/profile'
import { SearchPage } from './pages/search'
import { Shell } from './shell'

function Message({ title, text }: { title: string; text: string }) {
  return (
    <main className="mx-auto max-w-2xl p-6">
      <EmptyState title={title} action={<Button asChild><Link to="/" reloadDocument>Find food</Link></Button>}>
        {text}
      </EmptyState>
    </main>
  )
}

export const router = createBrowserRouter([
  {
    errorElement: <Message title="This page broke" text="Your cart and orders are safe. Go home to carry on." />,
    children: [
      { path: 'welcome', element: <GuestPage /> },
      { path: 'login', element: <LoginPage /> },
      { path: 'signup', element: <SignupPage /> },
      { path: 'credits', element: <CreditsPage /> },
      {
        element: <Shell />,
        children: [
          { index: true, element: <HomePage /> },
          { path: 'search', element: <SearchPage /> },
          { path: 'restaurants', element: <Navigate to="/" replace /> },
          { path: 'restaurants/:id', element: <MenuPage /> },
          { path: 'cart/:restaurantId?', element: <CartPage /> },
          { path: 'checkout', element: <Navigate to="/cart" replace /> },
          { path: 'checkout/:restaurantId', element: <CheckoutPage /> },
          { path: 'orders', element: <OrdersPage /> },
          { path: 'orders/:id', element: <OrderPage /> },
          { path: 'profile', element: <ProfilePage /> },
        ],
      },
      { path: '*', element: <Message title="There's no page here" text="The link may be old or mistyped." /> },
    ],
  },
])
