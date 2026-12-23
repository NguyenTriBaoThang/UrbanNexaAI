import { usePrefs } from '../atlas/Prefs'
import { examplesFor } from '../data/extra'
import { PageHeader, Callout } from '../components/ui'
import type { Status } from '../data/site'

const COLS: { statuses: Status[]; title: string }[] = [
  { statuses: ['implemented', 'verified'], title: 'Implemented & Verified' },
  { statuses: ['partial', 'experimental'], title: 'In Progress / Research' },
  { statuses: ['planned'], title: 'Planned Roadmap' },
]

export default function Roadmap() {
  const { vi } = usePrefs()
  const { ROADMAP } = examplesFor(vi)
  const titles = ['Đã triển khai và kiểm thử', 'Đang phát triển và nghiên cứu', 'Dự kiến']

  return (
    <section className="page">
      <PageHeader
        eyebrow="Roadmap"
        title="Project development progress"
        lead="Complete roadmap covering Phases 0 through 15. Every item reflects verified implementations in the repository."
      />
      <div className="road">
        {COLS.map((c, index) => {
          const items = ROADMAP.filter((r) => c.statuses.includes(r.status))
          return (
            <section key={c.title} className="card" aria-labelledby={`r-${index}`}>
              <h2 id={`r-${index}`}>
                {vi ? titles[index] : c.title} <span className="mono dim">{items.length}</span>
              </h2>
              {items.length ? (
                <ul className="plain">
                  {items.map((r) => (
                    <li key={r.text}>
                      {r.text}
                      {r.note && <small className="caveat"> {r.note}</small>}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="dim">
                  {vi ? 'Chưa có hạng mục nào trong nhóm này.' : 'No active items in this category.'}
                </p>
              )}
            </section>
          )
        })}
      </div>
      <Callout title={vi ? 'Giới hạn triển khai' : 'Honest Delivery Gaps'}>
        {vi ? (
          <>
            Mô hình xếp hạng XGBoost và mô hình dự báo ngập vẫn đang thử nghiệm. Ứng dụng dùng Goong cho tuyến xe
            và bộ lập lịch theo quy tắc để kiểm tra tính khả thi.
          </>
        ) : (
          <>
            The project strictly segregates production-verified functionality from research prototypes. The XGBoost
            candidate ranker and flood risk classifier are flagged as research prototypes; live routing uses Goong
            and the deterministic heuristic planner.
          </>
        )}
      </Callout>
    </section>
  )
}
