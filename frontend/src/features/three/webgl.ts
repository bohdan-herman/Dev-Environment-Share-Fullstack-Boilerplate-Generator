/**
 * Lze vykreslit 3D scénu? Bez WebGL (staré zařízení, vypnutá grafická akcelerace) nebo
 * se softwarovým vykreslováním (bez grafické karty – virtuální stroje, CI) se místo scény
 * ukáže statická náhrada: procesor by scénu nestíhal a celá stránka by se zpomalila.
 * V testech (jsdom) WebGL není, scéna se tam nevykresluje.
 */
export function supportsWebGL(): boolean {
  if (import.meta.env.MODE === 'test') return false
  try {
    const canvas = document.createElement('canvas')
    const gl = (canvas.getContext('webgl2') ?? canvas.getContext('webgl')) as
      WebGLRenderingContext | WebGL2RenderingContext | null
    if (!gl) return false
    const info = gl.getExtension('WEBGL_debug_renderer_info')
    const renderer = info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : ''
    // Zkušební kontext hned uvolnit – prohlížeč jich povolí jen omezený počet.
    gl.getExtension('WEBGL_lose_context')?.loseContext()
    return !isSoftwareRenderer(renderer)
  } catch {
    return false
  }
}

/** Název grafického ovladače patří softwarovému vykreslování (bez grafické karty)? */
export function isSoftwareRenderer(renderer: string): boolean {
  return /swiftshader|llvmpipe|softpipe|software|basic render driver/i.test(renderer)
}
