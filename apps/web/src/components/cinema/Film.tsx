import { useEffect, useRef, useState, type RefObject } from 'react'
import { Pause, Play } from 'lucide-react'

/** Footage is a bonus: people who asked for less motion or less data keep the still frame. */
const wantsStill = () => matchMedia('(prefers-reduced-motion: reduce)').matches
  || Boolean((navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData)

function useNear(ref: RefObject<Element | null>, onChange: (near: boolean) => void) {
  const latest = useRef(onChange)
  latest.current = onChange
  useEffect(() => {
    const io = new IntersectionObserver(([entry]) => latest.current(entry.isIntersecting), { rootMargin: '200px' })
    io.observe(ref.current!)
    return () => io.disconnect()
  }, [ref])
}

/** Footage behind a headline. It loops silently, stops off screen, and has a pause button. */
export function Film({ name, vi, eager = false }: { name: string; vi: boolean; eager?: boolean }) {
  const video = useRef<HTMLVideoElement>(null)
  const [still] = useState(wantsStill)
  const [playing, setPlaying] = useState(false)
  const stopped = useRef(still)
  const play = () => { video.current?.play().catch(() => setPlaying(false)) }
  useNear(video, near => { if (near && !stopped.current) play(); else video.current?.pause() })
  return <>
    <video ref={video} className="film" muted loop playsInline aria-hidden tabIndex={-1} preload={eager && !still ? 'auto' : 'none'}
      poster={`/cinema/${name}.webp`} onPlaying={() => setPlaying(true)} onPause={() => setPlaying(false)}>
      <source media="(max-width: 600px)" src={`/cinema/${name}-sm.mp4`} type="video/mp4" />
      <source src={`/cinema/${name}.mp4`} type="video/mp4" />
    </video>
    <button type="button" className="film-toggle" onClick={() => { stopped.current = playing; if (playing) video.current?.pause(); else play() }}
      aria-label={playing ? (vi ? 'Dừng phim nền' : 'Pause background film') : (vi ? 'Phát phim nền' : 'Play background film')}>
      {playing ? <Pause size={18} aria-hidden /> : <Play size={18} aria-hidden />}
    </button>
  </>
}

/** Seconds into ngay-dem.mp4 that match an hour of the day: daylight until 16:30, lit towers from 19:00. */
const moments = [[6, 0], [16.5, .85], [17.5, 1.25], [19, 2.2], [23.5, 4.3]]
export function filmTime(hour: number) {
  const next = Math.max(1, moments.findIndex(([h]) => h >= hour))
  const [[h0, s0], [h1, s1]] = [moments[next - 1], moments[next]]
  return s0 + (s1 - s0) * Math.min(1, Math.max(0, (hour - h0) / (h1 - h0)))
}

/** The same view of the city at the hour being chosen. */
export function CityAtHour({ hour }: { hour: number }) {
  const video = useRef<HTMLVideoElement>(null)
  const target = useRef(0)
  const run = useRef(() => undefined as void)
  useNear(video, near => { if (near && video.current && video.current.preload !== 'auto') { video.current.preload = 'auto'; video.current.load() } })
  useEffect(() => {
    const film = video.current!
    const jump = matchMedia('(prefers-reduced-motion: reduce)').matches
    let frame = 0
    const step = () => {
      frame = 0
      const gap = target.current - film.currentTime
      if (film.readyState < 1 || Math.abs(gap) < .03) return
      if (!film.seeking) film.currentTime += jump ? gap : gap * .22 + Math.sign(gap) * .01
      frame = requestAnimationFrame(step)
    }
    run.current = () => { if (!frame) frame = requestAnimationFrame(step) }
    const start = () => run.current()
    film.addEventListener('loadeddata', start)
    return () => { cancelAnimationFrame(frame); film.removeEventListener('loadeddata', start) }
  }, [])
  useEffect(() => { target.current = filmTime(hour); run.current() }, [hour])
  const dawn = Math.max(0, 1 - (hour - 6) / 3)
  return <div className="city-hour" aria-hidden>
    <video ref={video} className="film" muted playsInline preload="none" tabIndex={-1} poster="/cinema/ngay-dem.webp" src="/cinema/ngay-dem.mp4" />
    <i style={{ opacity: dawn }} />
  </div>
}
