import { describe, expect, it } from 'vitest'

import { isSoftwareRenderer, supportsWebGL } from './webgl'

describe('podpora 3D scény', () => {
  it.each([
    'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)',
    'llvmpipe (LLVM 15.0.7, 256 bits)',
    'Microsoft Basic Render Driver',
    'Google SwiftShader',
  ])('softwarové vykreslování „%s“ scénu vypne', (renderer) => {
    expect(isSoftwareRenderer(renderer)).toBe(true)
  })

  it.each([
    'ANGLE (Apple, ANGLE Metal Renderer: Apple M2, Unspecified Version)',
    'ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)',
    'Mali-G78',
    '',
  ])('grafická karta „%s“ scénu povolí', (renderer) => {
    expect(isSoftwareRenderer(renderer)).toBe(false)
  })

  it('v testech (jsdom) se scéna nevykresluje', () => {
    expect(supportsWebGL()).toBe(false)
  })
})
