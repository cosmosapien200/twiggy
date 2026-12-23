import type { Diet, Dish } from '@/api/types'

/** From the loosest to the strictest. Each allows only some of what the one before it does. */
export const DIET_MODES: { diet: Diet; label: string }[] = [
  { diet: 'nonveg', label: 'All' },
  { diet: 'eggetarian', label: 'Eggetarian' },
  { diet: 'veg', label: 'Veg' },
  { diet: 'jain', label: 'Jain' },
]

/** Only for choosing what to show. The API decides what is safe. */
export function fitsDiet(dish: Pick<Dish, 'food_type' | 'is_jain'>, diet: Diet) {
  switch (diet) {
    case 'nonveg': return true
    case 'eggetarian': return dish.food_type !== 'nonveg'
    case 'veg': return dish.food_type === 'veg'
    case 'jain': return dish.is_jain
  }
}

/** A diet from the address bar, where anyone can type anything. */
export const readDiet = (text: string | null) => DIET_MODES.find(({ diet }) => diet === text)?.diet ?? null
