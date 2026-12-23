import type { Allergen, Cart } from '@/api/types'
import { ALLERGENS } from './constants'

const whole = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
})
const exact = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })

export const rupees = (amount: number) =>
  (Number.isInteger(amount) ? whole : exact).format(amount)

const dateTime = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit',
})
export const formatTime = (iso: string) => dateTime.format(new Date(iso))

export const plural = (count: number, one: string, many = `${one}s`) =>
  `${count} ${count === 1 ? one : many}`

export const allergenList = (allergens: Allergen[]) =>
  allergens.map((allergen) => ALLERGENS[allergen].toLowerCase()).join(', ')

const sum = (numbers: number[]) => numbers.reduce((total, number) => total + number, 0)
export const countItems = (carts: Cart[] | undefined = []) =>
  sum(carts.flatMap((cart) => cart.items.map((item) => item.quantity)))
export const totalOf = (carts: Cart[]) => sum(carts.map((cart) => cart.item_total))
