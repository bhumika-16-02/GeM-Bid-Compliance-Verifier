
import { useState } from 'react'
import { uploadBidderDocs } from '../api'
import FieldEditor from '../components/FieldEditor'

export default function BidderPage({ tender, onBidderReady }) {
  const [files, setFiles] = useState({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [bidder, setBidder] = useState(null)

  if (!tender) {
    return <div className="card">Upload a tender first (Tender tab).</div>
  }

  // Generate unique upload fields from the selected tender.
  const requiredDocs = []
  const seen = new Set()

  for (const requirement of tender.requirements || []) {
    let key = String(
      requirement.type || requirement.field || `DOCUMENT_${requirement.id}`
    ).trim().toUpperCase()

    if (key === 'OTHER' && requirement.field) {
      key = String(requirement.field).trim().toUpperCase()
    }

    if (!key || seen.has(key)) continue

    seen.add(key)

    requiredDocs.push({
      key,
      label:
        requirement.evidence_required ||
        requirement.text ||
        key.replaceAll('_', ' '),
      mandatory: requirement.mandatory !== false,
    })
  }

  async function handleUpload() {
    const selectedFiles = Object.fromEntries(
      Object.entries(files).filter(([, file]) => file)
    )

    if (Object.keys(selectedFiles).length === 0) {
      setError('Please upload at least one document.')
      return
    }

    setLoading(true)
    setError('')
    setBidder(null)

    try {
      const result = await uploadBidderDocs(
        selectedFiles,
        tender.tender_id
      )
      setBidder(result)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  function updateDoc(index, newDoc) {
    const documents = bidder.documents.map((d, i) =>
      i === index ? newDoc : d
    )
    setBidder({ ...bidder, documents })
  }

  return (
    <div>
      <div className="card">
        <h2>2. Upload Bidder Documents</h2>

        <p className="muted">
          Documents required for: {tender.title}
        </p>

        {requiredDocs.length === 0 ? (
          <p className="error">
            No document requirements were identified in this tender.
          </p>
        ) : (
          requiredDocs.map(({ key, label, mandatory }) => (
            <label key={key} className="field">
              <span>
                {label}
                {mandatory ? ' *' : ' (Optional)'}
              </span>

              <input
                type="file"
                accept=".pdf"
                onChange={(e) =>
                  setFiles((previous) => ({
                    ...previous,
                    [key]: e.target.files?.[0] || null,
                  }))
                }
              />
            </label>
          ))
        )}

        <button
          onClick={handleUpload}
          disabled={
            loading ||
            requiredDocs.length === 0 ||
            !Object.values(files).some(Boolean)
          }
        >
          {loading ? 'Extracting fields…' : 'Upload & Extract'}
        </button>

        {error && <p className="error">{error}</p>}
      </div>

      {bidder && (
        <>
          <h2>Review extracted fields: {bidder.company_name}</h2>

          {bidder.documents.map((doc, i) => (
            <FieldEditor
              key={`${doc.doc_type}-${doc.source_file}`}
              doc={doc}
              onChange={(d) => updateDoc(i, d)}
            />
          ))}

          <button
            className="primary"
            onClick={() => onBidderReady(bidder)}
          >
            Confirm fields &amp; run compliance check
          </button>
        </>
      )}
    </div>
  )
}
