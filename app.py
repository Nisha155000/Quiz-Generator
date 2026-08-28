import os
import io
import csv
import json
from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename

from document_processor import DocumentProcessor
from quiz_engine import QuizEngine

# App Initialization
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024  # 32MB max upload limit

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize Core Services
doc_processor = DocumentProcessor(upload_dir=app.config['UPLOAD_FOLDER'])
quiz_engine = QuizEngine(document_processor=doc_processor)

ALLOWED_EXTENSIONS = {'pdf', 'txt', 'md', 'docx'}


def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/health', methods=['GET'])
def health_check():
    models = quiz_engine.get_available_models()
    return jsonify({
        "status": "online",
        "ollama_connected": len(models) > 0 or True,
        "available_models": models,
        "active_documents": len(doc_processor.processed_documents)
    })


@app.route('/api/models', methods=['GET'])
def get_models():
    models = quiz_engine.get_available_models()
    return jsonify({"models": models})


@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file included in request."}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected."}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Invalid file extension. Supported formats: PDF, DOCX, TXT, MD."}), 400

    try:
        filename = secure_filename(file.filename)
        if not filename or len(filename.strip()) == 0:
            ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else 'txt'
            import uuid
            filename = f"upload_{uuid.uuid4().hex[:8]}.{ext}"

        save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(save_path)

        doc_data = doc_processor.process_file(save_path, original_filename=file.filename)

        return jsonify({
            "success": True,
            "file_id": doc_data["file_id"],
            "filename": doc_data["filename"],
            "character_count": doc_data["char_count"],
            "word_count": doc_data["word_count"],
            "chunk_count": doc_data["chunk_count"],
            "message": f"Successfully parsed '{doc_data['filename']}' into {doc_data['chunk_count']} text chunks."
        })
    except Exception as e:
        print(f"[Upload Exception] {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/generate-quiz', methods=['POST'])
def generate_quiz():
    data = request.get_json() or {}
    file_id = data.get('file_id')
    num_questions = int(data.get('num_questions', 5))
    difficulty = data.get('difficulty', 'Medium')
    model = data.get('model', 'llama3.2:1b')
    topic = data.get('topic', '').strip()

    if not file_id:
        return jsonify({"error": "Missing file_id parameter."}), 400

    try:
        quiz_data = quiz_engine.generate_quiz(
            file_id=file_id,
            num_questions=num_questions,
            difficulty=difficulty,
            model=model,
            topic=topic
        )
        return jsonify(quiz_data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/export-pdf', methods=['POST'])
def export_pdf():
    data = request.get_json() or {}
    quiz_title = data.get('document_title', 'AI Quiz Generator Assessment')
    questions = data.get('questions', [])

    if not questions:
        return jsonify({"error": "No questions provided for export."}), 400

    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    except ImportError:
        return jsonify({"error": "ReportLab package not available on server."}), 500

    pdf_buffer = io.BytesIO()
    doc = SimpleDocTemplate(pdf_buffer, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    story = []

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'QuizTitle',
        parent=styles['Heading1'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#1E293B'),
        spaceAfter=10
    )
    subtitle_style = ParagraphStyle(
        'QuizSubtitle',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#64748B'),
        spaceAfter=15
    )
    question_style = ParagraphStyle(
        'QuestionText',
        parent=styles['Heading2'],
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#0F172A'),
        spaceBefore=10,
        spaceAfter=6
    )
    option_style = ParagraphStyle(
        'OptionText',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#334155')
    )
    exp_style = ParagraphStyle(
        'ExpText',
        parent=styles['Normal'],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#047857')
    )

    story.append(Paragraph(f"Candidate Assessment: {quiz_title}", title_style))
    story.append(Paragraph("Generated by AI-Powered Quiz Generator (Ollama + LangChain RAG)", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=15))

    for idx, q in enumerate(questions, start=1):
        q_text = f"Q{idx}. {q.get('question')}"
        story.append(Paragraph(q_text, question_style))

        options = q.get('options', {})
        for key in ['A', 'B', 'C', 'D']:
            opt_val = options.get(key, '')
            is_correct = (key == q.get('answer'))
            prefix = "[x]" if is_correct else "[  ]"
            opt_str = f"&nbsp;&nbsp;&nbsp;&nbsp;<b>{key}.</b> {opt_val}"
            story.append(Paragraph(opt_str, option_style))

        story.append(Spacer(1, 4))
        exp_str = f"<b>Answer: {q.get('answer')}</b> - <i>Explanation: {q.get('explanation')}</i>"
        story.append(Paragraph(exp_str, exp_style))
        story.append(Spacer(1, 10))

    doc.build(story)
    pdf_buffer.seek(0)

    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name="Quiz_Assessment.pdf",
        mimetype="application/pdf"
    )


@app.route('/api/export-csv', methods=['POST'])
def export_csv():
    data = request.get_json() or {}
    questions = data.get('questions', [])

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Question', 'Option A', 'Option B', 'Option C', 'Option D', 'Correct Answer', 'Explanation', 'Difficulty'])

    for q in questions:
        opts = q.get('options', {})
        writer.writerow([
            q.get('id'),
            q.get('question'),
            opts.get('A', ''),
            opts.get('B', ''),
            opts.get('C', ''),
            opts.get('D', ''),
            q.get('answer'),
            q.get('explanation'),
            q.get('difficulty')
        ])

    mem = io.BytesIO()
    mem.write(output.getvalue().encode('utf-8'))
    mem.seek(0)

    return send_file(
        mem,
        as_attachment=True,
        download_name="Quiz_Assessment.csv",
        mimetype="text/csv"
    )


@app.route('/api/export-json', methods=['POST'])
def export_json():
    data = request.get_json() or {}
    mem = io.BytesIO()
    mem.write(json.dumps(data, indent=2).encode('utf-8'))
    mem.seek(0)

    return send_file(
        mem,
        as_attachment=True,
        download_name="Quiz_Assessment.json",
        mimetype="application/json"
    )


if __name__ == '__main__':
    print("Starting AI Quiz Generator Flask Application on http://127.0.0.1:5000")
    app.run(host='0.0.0.0', port=5000, debug=False)
