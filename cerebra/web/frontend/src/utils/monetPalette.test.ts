import { describe, expect, it } from 'vitest'
import { buildMonetPalette } from './monetPalette'

describe('buildMonetPalette', () => {
  it('returns readable six-digit hex tones and wraps the tone list', () => {
    const palette = buildMonetPalette('#7C4DFF', 10)
    expect(palette).toHaveLength(10)
    expect(palette.every((color) => /^#[0-9A-F]{6}$/.test(color))).toBe(true)
    expect(new Set(palette.slice(0, 8)).size).toBe(8)
    expect(palette[8]).toBe(palette[0])
  })

  it('rotates hue families when the theme seed changes', () => {
    expect(buildMonetPalette('#7C4DFF')[0]).not.toBe(buildMonetPalette('#00897B')[0])
    expect(buildMonetPalette('not-a-color')).toEqual(buildMonetPalette('#7C4DFF'))
  })
})
