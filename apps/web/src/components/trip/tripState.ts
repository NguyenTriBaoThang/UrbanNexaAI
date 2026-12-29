const MEALS: [string, string, string][] = [['Bữa sáng', '06:00', '10:00'], ['Bữa trưa', '11:00', '14:00'], ['Bữa tối', '17:00', '21:00']]

export function mealOf(kind: string | undefined, startTime: string, locale: 'vi' | 'en' = 'vi'): string | null {
  if (kind !== 'an-uong') return null
  const index = MEALS.findIndex(([, lo, hi]) => lo <= startTime && startTime < hi)
  if (index === -1) return null
  return locale === 'en' ? ['Breakfast', 'Lunch', 'Dinner'][index] : MEALS[index][0]
}
