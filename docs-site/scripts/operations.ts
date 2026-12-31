import snapshot from '../../docs/openapi.json' with { type: 'json' }

type Schema = {
  $ref?: string
  type?: string
  items?: Schema
  anyOf?: Schema[]
}
type Payload = { content?: Record<string, { schema?: Schema }> }
type Operation = {
  tags?: string[]
  summary?: string
  parameters?: Array<{ in: string; name: string; required?: boolean }>
  requestBody?: Payload
  responses: Record<string, Payload>
}

function name(schema?: Schema): string {
  if (schema?.$ref) return schema.$ref.split('/').at(-1)!
  if (schema?.items) return name(schema.items) + '[]'
  if (schema?.anyOf) return schema.anyOf.map(name).join(' | ')
  return schema?.type ?? ''
}

function content(payload: Payload) {
  return Object.entries(payload.content ?? {})
    .map(([mime, { schema }]) => mime === 'text/event-stream' ? mime : name(schema) || mime)
    .join(' | ')
}

// Only publish signatures, without example values or server configuration.
export function operations() {
  const paths = snapshot.paths as unknown as Record<string, Record<string, Operation>>
  return Object.entries(paths).flatMap(([path, methods]) =>
    Object.entries(methods)
      .filter(([verb]) => ['get', 'post', 'put', 'patch', 'delete'].includes(verb))
      .map(([method, op]) => {
        const parts = (op.parameters ?? [])
          .filter((param) => ['path', 'query'].includes(param.in))
          .map((param) => param.in + ' · ' + param.name + (param.required ? '' : '?'))
        if (op.requestBody) parts.push('Body · ' + content(op.requestBody))
        for (const [code, response] of Object.entries(op.responses)) {
          parts.push([code, content(response)].filter(Boolean).join(' · '))
        }
        return [method.toUpperCase(), path, op.summary || path, op.tags?.[0] ?? 'health', parts]
      }),
  )
}
