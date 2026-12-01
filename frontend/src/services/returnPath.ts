// Allow only internal workspace routes after sign-in; never external redirects.
export function returnPath(search: string): string {
  const value = new URLSearchParams(search).get('next') || ''
  return /^\/(?:marketplace(?:\/[^?#]*)?|agents|profile|learning|workflow|optimization|arena)(?:\?[^#]*)?$/.test(value) && !value.includes('\\') ? value : '/marketplace'
}
export function authLink(path: '/login' | '/register', next: string) {
  return path + '?next=' + encodeURIComponent(next)
}
