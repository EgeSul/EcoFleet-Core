import { describe, expect, it } from 'vitest'
import {
  formatNumber,
  isDateField,
  normalizeKey,
  normalizeNameStr,
  normalizePlateStr,
  parseTRNum,
  statusClass,
  toIsoDateStr,
} from '../../src/utils/fleetConfig.js'

describe('plaka ve ad normalizasyonu', () => {
  it('plakayı büyük harfe çevirir ve ayraçları atar', () => {
    expect(normalizePlateStr(' 34 abc-123 ')).toBe('34ABC123')
  })

  it('boş girdi boş plaka üretir', () => {
    expect(normalizePlateStr(undefined)).toBe('')
  })

  it('ad normalizasyonu fazla boşlukları tek boşluğa indirir', () => {
    expect(normalizeNameStr('  Ali   Veli ')).toBe('ali veli')
  })

  it('anahtar normalizasyonu Türkçe harfleri ASCII karşılığına çevirir', () => {
    expect(normalizeKey('Ağır Ş')).toBe('agirs')
  })
})

describe('Türkçe sayı ayrıştırma', () => {
  it('nokta binlik, virgül ondalık ayracıdır', () => {
    expect(parseTRNum('1.234,50')).toBe(1234.5)
  })

  it('yalnızca virgül ondalık ayracıdır', () => {
    expect(parseTRNum('1234,5')).toBe(1234.5)
  })

  it('para birimi simgesi ve boşluklar temizlenir', () => {
    expect(parseTRNum(' 1234,5 ₺ ')).toBe(1234.5)
  })

  it('sonlu olmayan veya boş girdi 0 döner', () => {
    expect(parseTRNum('')).toBe(0)
    expect(parseTRNum(Number.NaN)).toBe(0)
  })

  // Bilinen kusur: "1.000" Türkçe kullanıcı tarafından bin olarak yazılır, ancak nokta ondalık sayılır.
  // Düzeltildiğinde bu test geçer ve it.fails uyarısı, beklentinin güncellenmesi gerektiğini bildirir.
  it.fails('nokta binlik ayracı olarak da tanınmalıdır (bilinen kusur)', () => {
    expect(parseTRNum('1.000')).toBe(1000)
  })
})

describe('tarih ve durum yardımcıları', () => {
  it('gün/ay/yıl biçimini ISO tarihe çevirir', () => {
    expect(toIsoDateStr('05/03/2026')).toBe('2026-03-05')
  })

  it('ISO tarihin ilk on karakterini alır', () => {
    expect(toIsoDateStr('2026-03-05T10:00')).toBe('2026-03-05')
  })

  it('tanınmayan biçim boş döner', () => {
    expect(toIsoDateStr('yarın')).toBe('')
  })

  it('tarih alanlarını tanır', () => {
    expect(isDateField('vizeDate')).toBe(true)
    expect(isDateField('brand')).toBe(false)
  })

  it('durum sınıfını eşler ve bilinmeyeni varsayılana çevirir', () => {
    expect(statusClass('Arızalı')).toBe('st-danger')
    expect(statusClass('Bilinmeyen')).toBe('st-active')
  })

  it('sayıları Türkçe binlik ayracıyla biçimlendirir', () => {
    expect(formatNumber(1234)).toBe('1.234')
  })
})
