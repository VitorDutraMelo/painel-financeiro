import { describe, expect, it } from 'vitest'
import { ago, day, duration, money, pct, zonedToIso } from './format'

const clean = (s: string) => s.replace(/\u00a0/g, ' ')
describe('formatação', () => {
  it('dinheiro respeita a moeda original', () => {
    expect(clean(money(-1234.5, 'USD'))).toBe('-US$ 1.234,50')
    expect(clean(money(8, 'BRL', { sign: true }))).toBe('+R$ 8,00')
    expect(money(null, 'USD')).toBe('—')
  })
  it('data do servidor não muda de dia', () => expect(day('2026-03-01')).toBe('01/03/2026'))
  it('percentual e duração', () => {
    expect(pct(2.3, true)).toBe('+2,30%')
    expect([duration(45), duration(60), duration(3700), duration(90000)]).toEqual(['45s', '1min', '1h 1min', '1d 1h'])
  })
  it('horário digitado vira ISO no fuso do usuário', () => {
    expect(zonedToIso('2026-06-10T12:00', 'America/Sao_Paulo')).toBe('2026-06-10T15:00:00.000Z')
    expect(zonedToIso('2026-07-01T12:00', 'Europe/London')).toBe('2026-07-01T11:00:00.000Z')
  })
  it('tempo relativo', () => expect(ago('2026-01-01T00:00:00Z', Date.parse('2026-01-01T02:10:00Z'))).toBe('há 2 h'))
})
