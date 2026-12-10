export function BrandMark({ className = 'h-9 w-9' }: { className?: string }) {
  return <img src="/logo-mark.png" alt="UrbanNexaAI" className={`${className} object-contain`} />
}

export function BrandLogo({
  subtitle = 'Intelligent GeoAI Platform',
  dark = false,
}: {
  subtitle?: string
  dark?: boolean
}) {
  return (
    <div className="flex items-center gap-2.5">
      <BrandMark />
      <div className="leading-tight">
        <p className={`text-sm font-bold tracking-tight ${dark ? 'text-white' : 'text-ink'}`}>
          UrbanNexa<span className={dark ? 'text-emerald-400' : 'text-brand-500'}>AI</span>
        </p>
        <p className={`text-[11px] font-medium ${dark ? 'text-slate-300' : 'text-slate-500'}`}>{subtitle}</p>
      </div>
    </div>
  )
}
