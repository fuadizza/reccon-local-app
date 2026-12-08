import { useEffect, useState } from 'react'
import Papa from 'papaparse'
import * as XLSX from 'xlsx'

export type Delimiter = 'auto' | ',' | ';' | '|' | '\t' | 'custom'
export type FileInfo = { file: File; headers: string[]; delimiter: string; delimiterMode: Delimiter }
const sanitize = (items: unknown[]) => {
  const seen = new Map<string, number>()
  return items.map((item, index) => {
    const base = String(item ?? '').replace(/\uFEFF/g, '').trim() || `Column_${index + 1}`
    const count = (seen.get(base) ?? 0) + 1; seen.set(base, count)
    return count === 1 ? base : `${base}_${count}`
  })
}
export default function FileUploader({ label, value, onChange, presetDelimiter }: { label: string; value: FileInfo | null; onChange: (info: FileInfo | null) => void; presetDelimiter?: string }) {
  const [mode, setMode] = useState<Delimiter>('auto')
  const [custom, setCustom] = useState(':')
  const [error, setError] = useState('')
  const delimiter = mode === 'auto' ? 'auto' : mode === 'custom' ? custom : mode
  useEffect(() => {
    if (presetDelimiter === undefined) return
    if (presetDelimiter === 'auto') setMode('auto')
    else if (presetDelimiter === '\t') setMode('\t')
    else if ([',', ';', '|'].includes(presetDelimiter)) setMode(presetDelimiter as Delimiter)
    else { setMode('custom'); setCustom(presetDelimiter.slice(0, 1) || ':') }
  }, [presetDelimiter])
  useEffect(() => {
    if (!value) return
    const file = value.file
    if (/\.(xlsx?|xls)$/i.test(file.name)) {
      file.arrayBuffer().then(buffer => {
        const workbook = XLSX.read(buffer, { type: 'array', sheetRows: 5 })
        const sheet = workbook.Sheets[workbook.SheetNames[0]]
        const first = XLSX.utils.sheet_to_json<unknown[]>(sheet, { header: 1, blankrows: false, defval: '' })[0] ?? []
        onChange({ ...value, headers: sanitize(first), delimiter, delimiterMode: mode })
      }).catch(() => setError('File Excel tidak dapat dibaca.'))
      return
    }
    file.slice(0, 256 * 1024).text().then(text => {
      const result = Papa.parse<string[]>(text, { delimiter: delimiter === 'auto' ? '' : delimiter, preview: 5, skipEmptyLines: true })
      const first = result.data[0] ?? []
      onChange({ ...value, headers: sanitize(first), delimiter, delimiterMode: mode })
    })
  }, [value?.file, delimiter, mode])
  const choose = (file?: File) => {
    setError('')
    if (!file) { onChange(null); return }
    if (!/\.(csv|txt|xls|xlsx)$/i.test(file.name)) { setError('Gunakan berkas CSV, TXT, XLS, atau XLSX.'); return }
    onChange({ file, headers: [], delimiter, delimiterMode: mode })
  }
  return <section className="upload-card"><div className="section-heading"><span className="step">{label.startsWith('Internal') ? '01' : '02'}</span><div><h3>{label}</h3><p>Baris pertama digunakan sebagai header</p></div></div>
    <label className="dropzone"><input type="file" accept=".csv,.txt,.xls,.xlsx" onChange={e => choose(e.target.files?.[0])}/><span className="upload-icon">↥</span><b>{value?.file.name ?? 'Pilih atau jatuhkan berkas'}</b><small>{value ? `${(value.file.size / 1024 / 1024).toFixed(2)} MB` : 'CSV · TXT · XLS · XLSX'}</small></label>
    {!/\.(xlsx?|xls)$/i.test(value?.file.name ?? '') && <div className="delimiter-row"><label>Delimiter</label><select value={mode} onChange={e => setMode(e.target.value as Delimiter)}><option value="auto">Auto-Detect</option><option value=",">Comma (,)</option><option value=";">Semicolon (;)</option><option value="|">Pipe (|)</option><option value="\t">Tab (↹)</option><option value="custom">Custom</option></select>{mode === 'custom' && <input maxLength={1} value={custom} onChange={e => setCustom(e.target.value || ':')} aria-label="Delimiter kustom"/>}</div>}
    {error && <p className="error">{error}</p>}{value && <div className="headers"><small>HEADER TERDETEKSI · {value.headers.length} KOLOM</small><div>{value.headers.map((h, i) => <span className="chip" key={`${h}-${i}`}>{h}</span>)}</div></div>}
  </section>
}
