import type { OrderStatus } from '@/api/types'

export const STATUS: Record<OrderStatus, { short: string; title: string; text: string }> = {
  PLACED: { short: 'Placed', title: 'Order placed', text: 'Waiting for the restaurant to accept it.' },
  ACCEPTED: { short: 'Accepted', title: 'The restaurant said yes', text: "They'll start cooking shortly." },
  PREPARING: { short: 'Preparing', title: 'Your food is being made', text: 'You can still cancel until it leaves.' },
  OUT_FOR_DELIVERY: { short: 'On the way', title: 'Twiggy is on the way', text: "It has left the restaurant, so it can't be cancelled now." },
  DELIVERED: { short: 'Delivered', title: 'Delivered. Enjoy!', text: 'Twiggy has earned a nap.' },
  CANCELLED: { short: 'Cancelled', title: 'Order cancelled', text: "The restaurant won't prepare it." },
}

export const STAGES: OrderStatus[] = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
