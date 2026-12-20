/**
 * Builds a small Material You (Monet) inspired tonal palette.
 *
 * The supplied seed controls the hue family; each nav swatch uses a muted
 * tonal offset so the filled icon tiles stay readable with white glyphs.
 */

type Hsl = [number, number, number]

const TONE_OFFSETS = [35, -185, -70, -10, 120, -105, 70, -45]
const TONE_SATURATIONS = [0.28, 0.32, 0.42, 0.3, 0.36, 0.3, 0.3, 0.32]
const TONE_LIGHTNESS = [0.43, 0.37, 0.36, 0.44, 0.43, 0.38, 0.42, 0.42]
const FALLBACK_SEED = '#7C4DFF'

function normalizeHex(hex: string): string {
  const value = String(hex || '').trim()
  if (/^#[0-9a-fA-F]{6}$/.test(value)) return value
  if (/^#[0-9a-fA-F]{3}$/.test(value)) {
    return `#${value[1]}${value[1]}${value[2]}${value[2]}${value[3]}${value[3]}`
  }
  return FALLBACK_SEED
}

function hexToHsl(hex: string): Hsl {
  const value = normalizeHex(hex)
  const r = parseInt(value.slice(1, 3), 16) / 255
  const g = parseInt(value.slice(3, 5), 16) / 255
  const b = parseInt(value.slice(5, 7), 16) / 255
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const l = (max + min) / 2
  const d = max - min
  if (d === 0) return [0, 0, l]
  const s = d / (1 - Math.abs(2 * l - 1))
  let h = 0
  if (max === r) h = ((g - b) / d) % 6
  else if (max === g) h = (b - r) / d + 2
  else h = (r - g) / d + 4
  return [(h * 60 + 360) % 360, s, l]
}

function hueToRgb(p: number, q: number, t: number): number {
  let value = t
  if (value < 0) value += 1
  if (value > 1) value -= 1
  if (value < 1 / 6) return p + (q - p) * 6 * value
  if (value < 1 / 2) return q
  if (value < 2 / 3) return p + (q - p) * (2 / 3 - value) * 6
  return p
}

function hslToHex(hue: number, saturation: number, lightness: number): string {
  const h = (((hue % 360) + 360) % 360) / 360
  const q =
    lightness < 0.5
      ? lightness * (1 + saturation)
      : lightness + saturation - lightness * saturation
  const p = 2 * lightness - q
  const toHex = (channel: number) =>
    Math.round(Math.max(0, Math.min(1, channel)) * 255)
      .toString(16)
      .padStart(2, '0')
  return `#${toHex(hueToRgb(p, q, h + 1 / 3))}${toHex(hueToRgb(p, q, h))}${toHex(
    hueToRgb(p, q, h - 1 / 3),
  )}`.toUpperCase()
}

export function buildMonetPalette(seed: string, count = TONE_OFFSETS.length): string[] {
  const [seedHue] = hexToHsl(seed)
  return Array.from({ length: count }, (_, index) => {
    const tone = index % TONE_OFFSETS.length
    return hslToHex(
      seedHue + TONE_OFFSETS[tone],
      TONE_SATURATIONS[tone],
      TONE_LIGHTNESS[tone],
    )
  })
}
