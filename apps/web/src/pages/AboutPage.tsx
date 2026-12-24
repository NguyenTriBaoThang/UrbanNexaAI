import { Link } from 'react-router-dom'
import { useTranslation } from '../i18n'

export function AboutPage() {
  const { t, locale } = useTranslation()

  const concepts = [
    {
      hue: 'green',
      title: locale === 'en' ? 'Place' : 'Địa điểm',
      desc: locale === 'en'
        ? 'A point on the map with an address, a district and an entrance. Everything else is attached to it.'
        : 'Một điểm trên bản đồ có địa chỉ, khu vực và lối vào. Mọi thứ khác gắn vào điểm này.',
    },
    {
      hue: 'pink',
      title: locale === 'en' ? 'Experience' : 'Trải nghiệm',
      desc: locale === 'en'
        ? 'The concrete activity you participate in: pottery wheel, heritage sock coffee tasting, handmade paper craft. Bound to duration and cost.'
        : 'Hành động cụ thể bạn tham gia tại địa điểm: vẽ gốm, nếm cà phê bít tất, làm giấy dó. Gắn liền với thời lượng và chi phí.',
    },
    {
      hue: 'gold',
      title: locale === 'en' ? 'Time slot' : 'Khung giờ',
      desc: locale === 'en'
        ? 'Discrete time windows with specific capacity and live vacancy. Decides whether you can actually participate upon arrival.'
        : 'Khung giờ độc lập có sức chứa riêng và trạng thái chỗ trống. Quyết định trực tiếp bạn có thể tham gia vào lúc bạn đến hay không.',
    },
    {
      hue: 'cobalt',
      title: locale === 'en' ? 'Itinerary' : 'Lịch trình',
      desc: locale === 'en'
        ? 'Several experiences in a row, ordered by opening hours, travel time between districts and how much your group wants to do.'
        : 'Nhiều trải nghiệm nối tiếp nhau, xếp theo giờ mở cửa, thời gian đi giữa các quận và sức đi của nhóm.',
    },
  ]

  return (
    <div className="page-wrap about">
      <header className="page-head">
        <h1>{t('about.heroTitle1')} {t('about.heroTitle2')}</h1>
        <p>{t('about.heroLead')}</p>
        <div className="action-row">
          <Link to="/planner" className="btn-plate">{t('about.ctaBtn')}</Link>
        </div>
      </header>

      <section>
        <h2>{t('about.dataModelTitle')}</h2>
        <dl className="about-route">
          {concepts.map((item) => (
            <div key={item.title} data-hue={item.hue}>
              <dt><span className="plate">{item.title}</span></dt>
              <dd>{item.desc}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="about-principles">
        <div>
          <h2>{t('about.heuristicTitle')}</h2>
          <p>{t('about.heuristicDesc')}</p>
        </div>
        <div>
          <h2>{t('about.certaintyTitle')}</h2>
          <p>{t('about.certaintyDesc')}</p>
        </div>
      </section>

      <section className="about-data">
        <h2>
          {locale === 'en' ? 'Data acknowledgements' : 'Ghi nhận nguồn dữ liệu'}
        </h2>
        <p>
          {locale === 'en'
            ? 'Weather data provided by Open-Meteo (CC BY 4.0). Air-quality data from CAMS ENSEMBLE, distributed through Open-Meteo.'
            : 'Dữ liệu thời tiết do Open-Meteo cung cấp (CC BY 4.0). Dữ liệu chất lượng không khí từ CAMS ENSEMBLE, phân phối qua Open-Meteo.'}
        </p>
        <div className="action-row">
          <a className="underline" href="https://open-meteo.com/en/docs" target="_blank" rel="noreferrer">
            {locale === 'en' ? 'Weather data details' : 'Thông tin dữ liệu thời tiết'}
          </a>
          <a className="underline" href="https://open-meteo.com/en/docs/air-quality-api" target="_blank" rel="noreferrer">
            {locale === 'en' ? 'Air-quality data details' : 'Thông tin dữ liệu chất lượng không khí'}
          </a>
        </div>
      </section>
    </div>
  )
}
