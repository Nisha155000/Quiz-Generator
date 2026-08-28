import os
import io
import docx
from app import app

def test_all_uploads():
    client = app.test_client()

    print("Testing TXT upload...", flush=True)
    res = client.post('/api/upload', data={
        'file': (io.BytesIO(b"Artificial Intelligence and RAG evaluation context document."), 'sample.txt')
    })
    print("TXT Upload Status:", res.status_code, res.json, flush=True)
    assert res.status_code == 200

    print("\nTesting DOCX upload...", flush=True)
    doc = docx.Document()
    doc.add_heading("Candidate Evaluation Framework", level=1)
    doc.add_paragraph("This document outlines core principles of multiple choice candidate testing and AI question generation.")
    docx_bytes = io.BytesIO()
    doc.save(docx_bytes)
    docx_bytes.seek(0)

    res = client.post('/api/upload', data={
        'file': (docx_bytes, 'candidate_assessment.docx')
    })
    print("DOCX Upload Status:", res.status_code, res.json, flush=True)
    assert res.status_code == 200

    print("\n=== ALL FILE UPLOAD TESTS PASSED SUCCESSFULLY! ===", flush=True)

if __name__ == '__main__':
    test_all_uploads()
