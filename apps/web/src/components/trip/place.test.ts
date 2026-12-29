import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import type { Itinerary } from '../../api/trips'
import { kindName, nextStop, openToday, references, selectedPlace, tourStops } from './place.ts'

const WEEK = { mon: ['07:00', '22:00'], tue: ['07:00', '22:00'], wed: ['07:00', '22:00'], thu: ['07:00', '22:00'],
  fri: ['07:00', '22:00'], sat: ['07:00', '22:00'], sun: null } as Record<string, string[] | null>

describe('openToday', () => {
  it('ngày cụ thể → giờ mở hôm đó (2026-10-18 là Chủ Nhật)', () => {
    assert.deepEqual(openToday(WEEK, '2026-10-17'), 'Mở 07:00 đến 22:00')
    assert.deepEqual(openToday(WEEK, '2026-10-18'), 'Hôm đó đóng cửa')
  })
  it('{} hoặc 00:00–24:00 → mở cả ngày', () => {
    assert.deepEqual(openToday({}, '2026-10-17'), 'Mở cả ngày')
    assert.deepEqual(openToday({ sat: ['00:00', '24:00'] }, '2026-10-17'), 'Mở cả ngày')
  })
  it('không có ngày: 7 ngày giống nhau thì hiện giờ, khác nhau thì ẩn', () => {
    const same = Object.fromEntries(['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map((d) => [d, ['08:00', '17:00']]))
    assert.deepEqual(openToday(same as Record<string, string[]>, null), 'Mở 08:00 đến 17:00')
    assert.equal(openToday(WEEK, null), null)
  })
  it('nhiều khung trong ngày; giờ chưa rõ không bao giờ thành mở cả ngày', () => {
    assert.equal(openToday({ sat: ['06:00', '10:00', '16:00', '21:00'] }, '2026-10-17', 'en'), 'Open 06:00 to 10:00, 16:00 to 21:00')
    assert.equal(openToday({}, '2026-10-17', 'vi', false), 'Chưa rõ giờ, nên hỏi quán trước')
  })
  it('Itinerary lưu trước T4 không có open_hours → ẩn dòng', () => {
    assert.equal(openToday(undefined, '2026-10-17'), null)
  })
})

describe('kindName', () => {
  it('kind biết → nhãn tiếng Việt; kind lạ → mặc định', () => {
    assert.deepEqual(kindName('cafe'), 'Cà phê')
    assert.deepEqual(kindName('an-uong'), 'Ăn uống')
    assert.deepEqual(kindName('xyz'), 'Địa điểm')
  })
})

const IT = {
  stay_place_id: 9, total_cost: 0, conflicts: [], summary: '',
  days: [
    { date: null, rain_chance: null, legs: [], stops: [{ place_id: 1 }, { place_id: 2 }] },
    { date: null, rain_chance: null, legs: [], stops: [{ place_id: 3 }] },
  ],
} as unknown as Itinerary

describe('selectedPlace', () => {
  it('Stop, Stay, không chọn, chỉ số lệch (Itinerary vừa đổi)', () => {
    assert.deepEqual(selectedPlace(IT, { day: 1, stop: 0 }), 3)
    assert.deepEqual(selectedPlace(IT, 'stay'), 9)
    assert.equal(selectedPlace(IT, null), null)
    assert.equal(selectedPlace(IT, { day: 5, stop: 0 }), null)
    assert.equal(selectedPlace(null, { day: 0, stop: 0 }), null)
  })
})

describe('tourStops', () => {
  it('theo ngày rồi theo thứ tự Stop', () => {
    assert.deepEqual(tourStops(IT), [{ day: 0, stop: 0 }, { day: 0, stop: 1 }, { day: 1, stop: 0 }])
  })
})

describe('nextStop', () => {
  const stops = [{ day: 0, stop: 0 }, { day: 0, stop: 1 }, { day: 2, stop: 0 }] // day 1 is empty
  it('goes on into the next day that has stops, and ends at the ends', () => {
    assert.deepEqual(nextStop(stops, { day: 0, stop: 1 }, 1), { day: 2, stop: 0 })
    assert.deepEqual(nextStop(stops, { day: 2, stop: 0 }, -1), { day: 0, stop: 1 })
    assert.equal(nextStop(stops, { day: 2, stop: 0 }, 1), null)
    assert.equal(nextStop(stops, { day: 0, stop: 0 }, -1), null)
  })
  it('starts at the first stop of the day on screen when none is chosen', () => {
    assert.deepEqual(nextStop(stops, null, 1, 2), { day: 2, stop: 0 })
    assert.equal(nextStop(stops, null, -1, 2), null)
    assert.equal(nextStop([], null, 1), null)
  })
})

describe('references', () => {
  it('names the visitors, the pages and the map each fact rests on', () => {
    const found = references({ details: {
      people: 42, month: '2026-12', position: { source: 'osm', ref: 'node/123' }, hours_from: 'map',
      sources: [{ url: 'https://www.museum.vn/gio', label: null, seen_on: '2026-12-28' }],
      links: [{ url: 'https://vi.wikipedia.org/wiki/A', label: 'Wikipedia', seen_on: null }],
      photos: [{ url: 'https://a/1.jpg', source_url: 'https://commons.wikimedia.org/wiki/File:A', credit: 'An', license: 'CC BY 4.0', sample: true }],
    } }, 'vi')
    assert.deepEqual(found.map(({ term, url }) => [term, url]), [
      ['Lời kể', null], ['Trang chính thức', 'https://www.museum.vn/gio'], ['Đọc thêm', 'https://vi.wikipedia.org/wiki/A'], ['Vị trí và giờ mở cửa', 'https://www.openstreetmap.org/node/123'],
      ['Ảnh minh họa', 'https://commons.wikimedia.org/wiki/File:A']])
    assert.equal(found[0].text, 'UrbanNexaAI tổng hợp từ 42 người đã tới, không nêu tên')
    assert.equal(found[1].text, 'museum.vn, xem ngày 28/12/2026')
  })
  it('links nothing but web pages, and an older trip still says what it rests on', () => {
    const trust = { code: 'community', vi: 'Có 3 người kể', en: '3 people told us about it' }
    assert.deepEqual(references({ trust, details: { website: 'javascript:alert(1)' } }, 'en').map(({ text, url }) => [text, url]), [['3 people told us about it', null]])
    assert.deepEqual(references({ details: {} }, 'vi'), [])
  })
})
