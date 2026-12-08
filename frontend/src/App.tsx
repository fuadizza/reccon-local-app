import { useEffect, useMemo, useState } from 'react'
import FileUploader, { FileInfo } from './components/FileUploader'
import ColumnMapper, { JoinOperator, JoinRule } from './components/ColumnMapper'
import TemplateManager from './components/TemplateManager'
import AnalysisDashboard from './components/AnalysisDashboard'

export default function App() {
  const [internal, setInternal] = useState<FileInfo | null>(null); const [external, setExternal] = useState<FileInfo | null>(null)
  const [selectedI, setSelectedI] = useState<string[]>([]); const [selectedE, setSelectedE] = useState<string[]>([]); const [joins, setJoins] = useState<JoinRule[]>([]); const [joinOperator, setJoinOperator] = useState<JoinOperator>('AND')
  const [presetIDelimiter, setPresetIDelimiter] = useState<string | undefined>(); const [presetEDelimiter, setPresetEDelimiter] = useState<string | undefined>()
  const [job, setJob] = useState<any>(null); const [running, setRunning] = useState(false); const [message, setMessage] = useState(''); const [history, setHistory] = useState<any[]>([])
  const valid = !!internal && !!external && !!selectedI.length && !!selectedE.length && !!joins.length && !running
  const config = useMemo(() => ({ internal_delimiter: internal?.delimiter ?? 'auto', external_delimiter: external?.delimiter ?? 'auto', internal_columns: selectedI, external_columns: selectedE, joins, join_operator: joinOperator }), [internal, external, selectedI, selectedE, joins, joinOperator])
  useEffect(() => { fetch('/api/jobs').then(r => r.json()).then(setHistory).catch(() => {}) }, [job])
  const loadConfig = (c: any) => {
    if (c.join_operator !== undefined && c.join_operator !== 'AND' && c.join_operator !== 'OR') { setMessage('Logika JOIN pada template tidak valid.'); return }
    setJoinOperator(c.join_operator ?? 'AND')
    setSelectedI(c.internal_columns ?? []); setSelectedE(c.external_columns ?? []); setJoins(c.joins ?? [])
    setPresetIDelimiter(c.internal_delimiter ?? 'auto'); setPresetEDelimiter(c.external_delimiter ?? 'auto')
    setMessage('Konfigurasi template dimuat. Pilih ulang file jika sesi ini baru dibuka.')
  }
  const run = async () => {
    if (!valid || !internal || !external) return
    setRunning(true); setMessage('Mengirim file dan memulai rekonsiliasi…')
    try {
      const form = new FormData(); form.append('internal_file', internal.file); form.append('external_file', external.file); form.append('config', JSON.stringify(config))
      const response = await fetch('/api/jobs', { method: 'POST', body: form }); const result = await response.json()
      if (!response.ok) throw new Error(result.detail ?? 'Gagal memulai job.')
      setJob(result); setMessage('Pemrosesan berjalan di latar belakang.');
      const poll = async () => { try { const r = await fetch(`/api/jobs/${result.id}`); const current = await r.json(); setJob(current); if (current.status === 'completed') { setMessage('Rekonsiliasi selesai.'); setRunning(false) } else if (current.status === 'failed') { setMessage(`Pemrosesan gagal: ${current.error}`); setRunning(false) } else setTimeout(poll, 1500) } catch { setTimeout(poll, 2500) } }
      setTimeout(poll, 1000)
    } catch (e) { setMessage(e instanceof Error ? e.message : 'Terjadi kesalahan.'); setRunning(false) }
  }
  const resumeJob = async (id: string) => { const r = await fetch(`/api/jobs/${id}`); const j = await r.json(); setJob(j); if (j.status === 'processing' || j.status === 'queued') { setRunning(true); const poll = async () => { const next = await (await fetch(`/api/jobs/${id}`)).json(); setJob(next); if (next.status === 'completed') setRunning(false); else if (next.status === 'failed') { setMessage(next.error); setRunning(false) } else setTimeout(poll, 1500) }; setTimeout(poll, 1000) } }
  return <main className="app-shell"><header className="topbar"><a className="brand" href="#"><span className="brand-mark">R</span><span>reccon<span className="brand-light">.local</span></span></a><div className="local-badge"><span/> BERJALAN LOKAL</div></header>
    <div className="content"><section className="hero"><div className="hero-copy"><span className="eyebrow">REKONSILIASI DATA KEUANGAN</span><h1>Temukan selisih.<br/><em>Pastikan setiap angka.</em></h1><p>Bandingkan data pembayaran berukuran besar secara lokal, aman, dan terstruktur.</p><div className="hero-points"><span>◉ &nbsp;Data tetap di perangkat</span><span>↯ &nbsp;Pemrosesan hemat memori</span></div></div><div className="hero-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="art-card card-a"><small>TRANSAKSI</small><b>Rp 12.450.000</b><span className="good">● Cocok</span></div><div className="art-card card-b"><small>REFERENSI</small><b>Rp 12.450.000</b><span className="good">● Cocok</span></div><div className="art-center">⇄</div></div></section>
      <div className="workspace-grid"><div className="main-column"><div className="panel section-panel"><div className="panel-title"><div><span className="eyebrow">LANGKAH 1</span><h2>Tambahkan sumber data</h2><p className="muted">Pilih file untuk melihat header sebelum diproses.</p></div><span className="privacy-pill">⌑ &nbsp;LOCAL-FIRST</span></div><div className="upload-grid"><FileUploader label="Internal · sumber utama" value={internal} presetDelimiter={presetIDelimiter} onChange={v => { setInternal(v); setSelectedI(v?.headers ?? []); setJoins(v && external ? [{ internal: v.headers[0] ?? '', external: external.headers[0] ?? '', mode: 'exact' }] : []) }}/><FileUploader label="Eksternal · sumber pembanding" value={external} presetDelimiter={presetEDelimiter} onChange={v => { setExternal(v); setSelectedE(v?.headers ?? []); setJoins(internal && v ? [{ internal: internal.headers[0] ?? '', external: v.headers[0] ?? '', mode: 'exact' }] : []) }}/></div></div>
        <ColumnMapper internal={internal?.headers ?? []} external={external?.headers ?? []} selectedI={selectedI} selectedE={selectedE} setSelectedI={setSelectedI} setSelectedE={setSelectedE} joins={joins} setJoins={setJoins} joinOperator={joinOperator} setJoinOperator={setJoinOperator}/>
        <div className="run-bar"><div><b>Siap memproses data?</b><p>{message || 'File diproses di komputer ini dan tidak dikirim ke layanan eksternal.'}</p></div><button className="button primary run-button" disabled={!valid} onClick={run}>{running ? <><span className="spinner"/> Memproses…</> : 'Jalankan rekonsiliasi →'}</button></div>
        {job?.status === 'completed' && <div className="success-banner"><span>✓</span><div><b>Rekonsiliasi selesai</b><p>{job.stats?.total_matched?.toLocaleString('id-ID')} baris cocok · match rate {job.stats?.match_rate}%</p></div><button className="button secondary" onClick={() => setJob(job)}>Lihat analisa</button></div>}
      </div><aside className="side-column"><TemplateManager config={config} onLoad={loadConfig}/><section className="panel history-panel"><div className="history-title"><div><span className="eyebrow">AKTIVITAS</span><h2>Riwayat rekonsiliasi</h2></div><span className="history-count">{history.length}</span></div>{history.slice(0, 6).map((item: any) => <button className="history-item" key={item.id} onClick={() => resumeJob(item.id)}><span className={`status-dot ${item.status}`}/><span className="history-info"><b>{item.config?.internal_file_name ?? `Job ${item.id.slice(0, 8)}`}</b><small>{new Date(item.created_at).toLocaleString('id-ID')} · {item.status}</small></span><span>›</span></button>)}{!history.length && <p className="muted">Belum ada aktivitas.</p>}</section><div className="tip-card"><span>✳</span><div><b>Format angka</b><p>Gunakan mode Numeric / Amount untuk nilai nominal agar perbedaan format teks tidak menghalangi pencocokan.</p></div></div></aside></div>
    </div><footer><span>RECCON LOCAL · VERSI 1.0</span><span>PEMROSESAN LOKAL · TANPA CLOUD</span></footer>
    {job?.status === 'completed' && <AnalysisDashboard job={job} onClose={() => setJob(null)}/>}
  </main>
}
