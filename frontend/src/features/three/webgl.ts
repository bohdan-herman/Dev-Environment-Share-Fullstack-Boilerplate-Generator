/**
 * Umí prohlížeč WebGL? Bez něj (staré zařízení, vypnutá grafická akcelerace) se místo
 * 3D scény ukáže statická náhrada. V testech (jsdom) WebGL není, scéna se tam nevykresluje.
 */
export function supportsWebGL(): boolean {
  if (import.meta.env.MODE === 'test') return false
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'))
  } catch {
    return false
  }
}
