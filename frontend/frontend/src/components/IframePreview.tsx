/** Shows HTML email content safely: sandboxed (no scripts, no same-origin access). */
export function IframePreview({ html, height = 320 }: { html: string; height?: number }) {
  return (
    <iframe
      title="Email preview"
      sandbox=""
      srcDoc={`<base target="_blank"><style>body{font-family:system-ui,sans-serif;font-size:14px;color:#0f172a;padding:12px;margin:0}</style>${html}`}
      className="w-full rounded-lg border border-slate-200 bg-white"
      style={{ height }}
    />
  )
}

export function BodyPreview({ body, format }: { body: string; format: 'text' | 'html' }) {
  if (format === 'html') return <IframePreview html={body} />
  return <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-white p-3 font-sans text-sm text-slate-800">{body}</pre>
}
