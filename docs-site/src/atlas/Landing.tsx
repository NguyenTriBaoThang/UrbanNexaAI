import { ArrowRight, ArrowUpRight, Box, BookOpen, Network } from 'lucide-react'
import { City } from './City'
import { useLabels, usePrefs } from './Prefs'
import { NAV } from '../data/site'

function Figure({ index }: { index: number }) {
  const range = Array.from({ length: 19 }, (_, i) => i)
  return (
    <svg viewBox="0 0 126 100" fill="none" stroke="currentColor" aria-hidden>
      {index === 0 &&
        [28, 14, 0].map((y, i) => (
          <g key={i} transform={'translate(0 ' + y + ')'}>
            <path d="M16 31 61 9 108 31 63 55Z" fill="var(--panel)" strokeWidth="1.5" />
            <path d="M16 31v7l47 25 45-24v-8M63 55v8" opacity=".86" />
            {range.slice(1, 9).map((j) => (
              <path
                key={j}
                d={
                  'M' +
                  (16 + j * 5) +
                  ' ' +
                  (31 - j * 2.44) +
                  'l47 24m' +
                  (45 - j * 5) +
                  ' ' +
                  (-24 + j * 2.3) +
                  'l-45 24'
                }
                opacity=".34"
              />
            ))}
          </g>
        ))}
      {index === 1 && (
        <g>
          {range.map((i) => (
            <ellipse
              key={i}
              cx="62"
              cy="50"
              rx="41"
              ry={2 + i * 1.8}
              transform={'rotate(' + i * 11 + ' 62 50)'}
              opacity=".68"
              strokeDasharray={i % 3 === 0 ? '1 3' : undefined}
            />
          ))}
          <circle cx="97" cy="33" r="4" fill="currentColor" />
        </g>
      )}
      {index === 2 && (
        <g transform="translate(4 9)">
          {range.map((i) => (
            <path
              key={i}
              d={
                'M8 ' +
                (i * 2 + 38) +
                'C40 ' +
                (45 + i * 2) +
                ' 42 ' +
                (-17 + i * 3) +
                ' 70 ' +
                (13 + i * 2.6) +
                'S98 ' +
                (13 + i * 2.6) +
                ' 117 ' +
                (7 + i * 3)
              }
              opacity={0.25 + i * 0.033}
            />
          ))}
          <path d="M18 53 Q70 17 99 35" strokeWidth="2" />
          {[
            [18, 53],
            [99, 35],
            [56, 34],
          ].map(([x, y]) => (
            <circle key={x} cx={x} cy={y} r="4" fill="var(--panel)" strokeWidth="2" />
          ))}
        </g>
      )}
      {index === 3 && (
        <g transform="translate(10 3)">
          {range.slice(0, 7).map((i) => (
            <path
              key={i}
              d={
                'M' +
                (48 + i * 2) +
                ' ' +
                (8 + i * 3) +
                'L' +
                (24 + i * 2) +
                ' ' +
                (26 + i * 3) +
                'v46L' +
                (48 + i * 2) +
                ' ' +
                (90 - i * 2) +
                'L' +
                (87 + i * 2) +
                ' ' +
                (72 - i * 1.3) +
                'V' +
                (26 + i * 1.4) +
                'Z'
              }
              opacity=".5"
            />
          ))}
          <path d="m51 39-10 9 10 9m25-18 10 9-10 9m-10-24-7 31" strokeWidth="2.4" />
        </g>
      )}
    </svg>
  )
}
export default function Landing() {
  const { vi } = usePrefs()
  const label = useLabels()
  const featured = ['architecture', 'concierge', 'planning', 'api']
  return (
    <>
      <section className="intro">
        <div className="wrap cover-grid">
          <div className="cover-copy">
            <div className="kicker">
              <span />
              {vi ? 'Tài liệu kỹ thuật' : 'Technical documentation'}
            </div>
            <h1>
              UrbanNexa<span>AI</span>
            </h1>
            <p>
              {vi
                ? 'Khám phá nền tảng GeoAI cho du lịch đô thị, từ dữ liệu địa điểm và trợ lý AI đến tối ưu lịch trình trên bản đồ 3D.'
                : 'Explore the GeoAI platform for urban travel, from place data and AI assistance to itinerary optimization on a 3D map.'}
            </p>
            <div className="cover-links">
              <a className="action" href="#/guide">
                <BookOpen size={18} />
                {vi ? 'Bắt đầu đọc' : 'Start reading'}
                <ArrowRight size={17} />
              </a>
              <a className="action ghost" href="#/graph">
                <Network size={18} />
                {vi ? 'Đồ thị tri thức' : 'Knowledge graph'}
              </a>
            </div>
          </div>
          <City hero />
        </div>
      </section>
      <section className="wrap explore-docs">
        <div className="section-line">
          <h2>{vi ? 'Khám phá hệ thống' : 'Explore the system'}</h2>
          <a href="#/overview">
            {vi ? 'Tổng quan' : 'Overview'} <ArrowUpRight size={16} />
          </a>
        </div>
        <div className="feature-grid">
          {featured.map((id, i) => {
            const n = NAV.find((n) => n.id === id)!
            return (
              <a className={'folio c' + i} key={id} href={'#' + n.path}>
                <div>
                  <span className="mono">0{i + 1} /</span>
                  <ArrowUpRight size={18} />
                </div>
                <Figure index={i} />
                <h3>{label(n)}</h3>
                <p>
                  {
                    (vi
                      ? [
                          'Luồng dữ liệu và các dịch vụ lõi',
                          'Từ hội thoại đến đề xuất',
                          'Kiểm tra giờ, chỗ và chi phí',
                          'Endpoint, quyền và dữ liệu',
                        ]
                      : [
                          'Services and data flows',
                          'Conversation to recommendations',
                          'Slots, travel time and costs',
                          'Endpoints, roles and schemas',
                        ])[i]
                  }
                </p>
              </a>
            )
          })}
        </div>
        <div className="section-line">
          <h2>{vi ? 'Mục lục tài liệu' : 'Documentation index'}</h2>
          <Box size={23} />
        </div>
        <div className="all-links">
          {NAV.slice(1).map((n, i) => (
            <a key={n.path} href={'#' + n.path}>
              <span>{String(i + 1).padStart(2, '0')}</span>
              {label(n)}
              <ArrowRight size={17} />
            </a>
          ))}
        </div>
        <small className="attribute">
          {vi ? 'Tuyến xe máy mẫu' : 'Saved motorbike route'} ·{' '}
          <a
            href="https://github.com/NguyenTriBaoThang/UrbanNexaAI/blob/main/docs/baselines/artifacts/m2-01-hcmc.geojson"
            target="_blank"
            rel="noreferrer"
          >
            Goong Directions
          </a>{' '}
          · {vi ? 'Mô hình đô thị minh họa' : 'Illustrative city model'}
        </small>
      </section>
    </>
  )
}
