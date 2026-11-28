/** Spojí CSS třídy a vynechá prázdné hodnoty: cn('a', podminka && 'b', undefined) → 'a b'. */
export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(' ')
}
