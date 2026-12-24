import type { Allergen, Diet } from '@/api/types'

// No endpoint lists the cities. The first group has restaurants in the current data.
export const CITIES_WITH_RESTAURANTS = [
  'Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune',
]
export const OTHER_CITIES = [
  'Ahmedabad', 'Chandigarh', 'Gurugram', 'Jaipur', 'Kochi', 'Kolkata', 'Lucknow', 'Noida',
]

export const CUISINES = [
  'North Indian', 'South Indian', 'Biryani', 'Chinese', 'Street Food', 'Seafood', 'Healthy', 'Desserts',
]

export const DIETS: Record<Diet, { label: string; hint: string }> = {
  veg: { label: 'Vegetarian', hint: 'No meat, fish or egg' },
  jain: { label: 'Jain', hint: 'Jain dishes only' },
  eggetarian: { label: 'Eggetarian', hint: 'Vegetarian, plus egg' },
  nonveg: { label: 'Non-veg', hint: 'I eat everything' },
}

// The most common ones come first.
export const ALLERGENS: Record<Allergen, string> = {
  peanut: 'Peanut',
  tree_nut: 'Tree nuts',
  dairy: 'Dairy',
  egg: 'Egg',
  gluten: 'Gluten',
  soy: 'Soy',
  fish: 'Fish',
  shellfish: 'Shellfish',
  sesame: 'Sesame',
  mustard: 'Mustard',
  coconut: 'Coconut',
  celery: 'Celery',
  lupin: 'Lupin',
  sulphite: 'Sulphites',
}

export const MAX_QUANTITY = 1000
