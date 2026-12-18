import { describe, expect, it } from 'vitest'
import {
  describeApiError,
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

  it('yalnızca nokta içeren üç haneli gruplar binlik ayracıdır', () => {
    expect(parseTRNum('1.000')).toBe(1000)
    expect(parseTRNum('1.000.000')).toBe(1000000)
  })

  it('nokta ondalık ayracı olabilir (üç haneli grup değilse)', () => {
    expect(parseTRNum('1.5')).toBe(1.5)
    expect(parseTRNum('12.34')).toBe(12.34)
  })
})

describe('API hata mesajı', () => {
  it('429 ve Retry-After varsa beklenecek süreyi saniye olarak ekler', () => {
    expect(describeApiError(429, 'Çok fazla deneme yapıldı.', '30'))
      .toBe('Çok fazla deneme yapıldı. Yaklaşık 30 saniye sonra tekrar deneyebilirsiniz.')
  })

  it('60 saniyeden uzun beklemeyi dakikaya yuvarlar', () => {
    expect(describeApiError(429, 'Çok fazla deneme yapıldı.', '901'))
      .toBe('Çok fazla deneme yapıldı. Yaklaşık 16 dakika sonra tekrar deneyebilirsiniz.')
  })

  it('429 başlıksız veya geçersiz Retry-After ile yalnızca sunucu mesajını gösterir', () => {
    expect(describeApiError(429, 'Çok fazla deneme yapıldı.', undefined)).toBe('Çok fazla deneme yapıldı.')
    expect(describeApiError(429, 'Çok fazla deneme yapıldı.', 'abc')).toBe('Çok fazla deneme yapıldı.')
  })

  it('429 dışındaki durumlarda Retry-After yok sayılır', () => {
    expect(describeApiError(409, 'Kayıt çakışıyor.', '30')).toBe('Kayıt çakışıyor.')
  })

  it('422 doğrulama listesindeki mesajları birleştirir', () => {
    expect(describeApiError(422, [{ msg: 'Plaka zorunlu.' }, { msg: 'Yıl geçersiz.' }]))
      .toBe('Plaka zorunlu. Yıl geçersiz.')
  })

  it('detay yoksa genel mesaj döner', () => {
    expect(describeApiError(500, undefined)).toBe('Sunucu işlemi reddetti!')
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
