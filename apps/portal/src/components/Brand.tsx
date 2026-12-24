export function BrandMark({ className = 'h-10 w-10' }: { className?: string }) {
  return <img src="/logo-mark.png" alt="" className={`${className} object-contain`} />
}

export function BrandLogo({ subtitle, dark = false }: { subtitle?: string; dark?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <BrandMark />
      <div className="leading-tight">
        <p className={`text-lg font-extrabold tracking-tight ${dark ? 'text-white' : 'text-ink'}`}>UrbanNexaAI</p>
        {subtitle && <p className={`text-xs font-medium ${dark ? 'text-white' : 'text-muted'}`}>{subtitle}</p>}
      </div>
    </div>
  )
}
