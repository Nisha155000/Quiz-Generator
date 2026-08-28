import os
import sys
import json

from document_processor import DocumentProcessor
from quiz_engine import QuizEngine
from app import app

def run_tests():
    print("=== STARTING QUIZ GENERATOR INTEGRATION TESTS ===", flush=True)

    # 1. Test Document Processor
    doc_proc = DocumentProcessor(upload_dir="uploads", vector_db_dir="vector_db")
    sample_file = "sample_doc.txt"
    
    if not os.path.exists(sample_file):
        print("FAIL: sample_doc.txt not found", flush=True)
        sys.exit(1)

    print("\n[TEST 1] Processing document...", flush=True)
    doc_data = doc_proc.process_file(sample_file, original_filename="sample_doc.txt")
    print(f"-> File ID: {doc_data['file_id']}", flush=True)
    print(f"-> Chunk Count: {doc_data['chunk_count']}", flush=True)
    print(f"-> Character Count: {doc_data['char_count']}", flush=True)
    assert doc_data['chunk_count'] > 0, "Document should have at least 1 chunk"

    # 2. Test Quiz Engine
    print("\n[TEST 2] Generating Quiz via QuizEngine...", flush=True)
    engine = QuizEngine(document_processor=doc_proc)
    quiz = engine.generate_quiz(
        file_id=doc_data['file_id'],
        num_questions=5,
        difficulty="Medium",
        topic="RAG and Neural Networks"
    )

    print(f"-> Quiz ID: {quiz['quiz_id']}", flush=True)
    print(f"-> Total Questions: {quiz['total_questions']}", flush=True)
    print(f"-> Source: {quiz['generation_source']}", flush=True)
    assert len(quiz['questions']) == 5, f"Expected 5 questions, got {len(quiz['questions'])}"

    for q in quiz['questions']:
        print(f"\n  Q{q['id']}: {q['question']}", flush=True)
        print(f"     A: {q['options']['A']}", flush=True)
        print(f"     B: {q['options']['B']}", flush=True)
        print(f"     C: {q['options']['C']}", flush=True)
        print(f"     D: {q['options']['D']}", flush=True)
        print(f"     Answer: {q['answer']} | Difficulty: {q['difficulty']}", flush=True)
        print(f"     Explanation: {q['explanation']}", flush=True)
        assert q['answer'] in ['A', 'B', 'C', 'D'], "Answer must be valid key"
        assert len(q['options']) == 4, "Must have 4 options"

    # 3. Test Flask Test Client
    print("\n[TEST 3] Testing Flask API Endpoints...", flush=True)
    client = app.test_client()

    # Health check
    res = client.get('/api/health')
    assert res.status_code == 200, f"Health check failed with {res.status_code}"
    print(f"-> Health check response: {res.json}", flush=True)

    # File upload endpoint
    with open(sample_file, 'rb') as f:
        res = client.post('/api/upload', data={'file': (f, 'sample_doc.txt')})
    assert res.status_code == 200, f"Upload API failed with {res.status_code}"
    upload_res = res.json
    print(f"-> Upload API response: {upload_res}", flush=True)

    # Generate quiz endpoint
    res = client.post('/api/generate-quiz', json={
        'file_id': upload_res['file_id'],
        'num_questions': 3,
        'difficulty': 'Hard',
        'topic': 'Deep Learning'
    })
    assert res.status_code == 200, f"Generate quiz API failed with {res.status_code}"
    gen_res = res.json
    print(f"-> Generate Quiz API generated {len(gen_res['questions'])} questions successfully!", flush=True)

    print("\n=== ALL TESTS PASSED SUCCESSFULLY! ===", flush=True)

if __name__ == '__main__':
    run_tests()
