import { describe, expect, it } from 'vitest'
import { isSocialBrowser, platformOf } from './pwa'

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148'
describe('instalação', () => {
  it('reconhece o aparelho, inclusive iPad que se apresenta como Mac', () => {
    expect(platformOf(IPHONE)).toBe('iphone')
    expect(platformOf('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', 5)).toBe('iphone')
    expect(platformOf('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', 0)).toBe('other')
    expect(platformOf('Mozilla/5.0 (Linux; Android 16; Pixel 10)')).toBe('android')
    expect(platformOf('Mozilla/5.0 (Windows NT 10.0; Win64; x64)')).toBe('windows')
  })
  it('reconhece navegadores embutidos', () => {
    expect(isSocialBrowser(`${IPHONE} Instagram 400.0`)).toBe(true)
    expect(isSocialBrowser(`${IPHONE} [LinkedInApp]/9.31`)).toBe(true)
    expect(isSocialBrowser(`${IPHONE} Version/26.0 Safari/604.1`)).toBe(false)
  })
})
